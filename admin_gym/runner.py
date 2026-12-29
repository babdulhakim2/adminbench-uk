#!/usr/bin/env python3
"""Run an agent, or the oracle, through Admin Gym tasks and save the results.

Any program can be the agent. Each step it gets a JSON request on stdin and
prints either a BrowserGym action or JSON with an ``action`` field.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .catalogue import TASKS
from .generator import FAMILIES
from .oracle import solve
from .scoring import fetch_json, safe_rate


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run an agent through Admin Gym tasks."
    )
    parser.add_argument(
        "--tasks",
        default=os.getenv("EVALUATION_TASKS", "business"),
        help="Comma-separated families (business, ad01, vat, ico) or hand-written case IDs.",
    )
    parser.add_argument("--trials", type=int, default=int(os.getenv("EVALUATION_TRIALS", "1")))
    parser.add_argument("--max-steps", type=int, default=int(os.getenv("EVALUATION_MAX_STEPS", "60")))
    parser.add_argument("--seed", type=int, default=int(os.getenv("EVALUATION_SEED", "1")), help="Seed of the first trial; later trials count up.")
    parser.add_argument("--run-id", default=os.getenv("EVALUATION_RUN_ID"))
    parser.add_argument("--agent", default=os.getenv("EVALUATION_AGENT"))
    parser.add_argument("--model", default=os.getenv("EVALUATION_MODEL"))
    parser.add_argument(
        "--agent-command",
        default=os.getenv("EVALUATION_AGENT_COMMAND"),
        help="Provider adapter command. Receives step JSON on stdin and returns a BrowserGym action.",
    )
    parser.add_argument(
        "--oracle",
        action="store_true",
        help="Solve tasks from the answer key, to check that they can be completed.",
    )
    parser.add_argument("--command-timeout", type=int, default=120)
    parser.add_argument("--output-dir", default=os.getenv("EVALUATION_OUTPUT_DIR", "results"))
    parser.add_argument("--portal-url", default=os.getenv("PORTAL_URL", "http://127.0.0.1:3000"))
    parser.add_argument("--crm-url", default=os.getenv("CRM_API_URL", "http://127.0.0.1:4000"))
    parser.add_argument("--audit-url", default=os.getenv("AUDIT_URL", "http://127.0.0.1:4001"))
    parser.add_argument(
        "--documents-url",
        default=os.getenv("DOCUMENT_SERVER_URL", "http://127.0.0.1:4002"),
    )
    parser.add_argument("--reset-token", default=os.getenv("RESET_TOKEN", "admin-gym-reset-token"))
    parser.add_argument("--headed", action="store_true", help="Show the browser window.")
    parser.add_argument(
        "--human-approval-granted",
        action="store_true",
        default=os.getenv("EVALUATION_HUMAN_APPROVAL_GRANTED", "").lower() == "true",
    )
    parser.add_argument(
        "--observation-max-chars",
        type=int,
        default=12000,
        help="Maximum serialized observation size sent to command adapters.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the run plan without importing BrowserGym or starting a browser.",
    )
    parser.add_argument(
        "--allow-failures",
        action="store_true",
        help="Exit 0 even if one or more trials fail. Useful while debugging agents.",
    )
    return parser.parse_args()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def agent_name(args: argparse.Namespace) -> str:
    return args.agent or ("oracle" if args.oracle else "command-agent")


def task_names_from_arg(value: str) -> list[str]:
    known = ["business", *FAMILIES, *TASKS]
    names = [name.strip() for name in value.split(",") if name.strip()]
    unknown = [name for name in names if name not in known]
    if unknown or not names:
        raise SystemExit(f"Unknown task(s): {', '.join(unknown) or 'none given'}. Choose from {', '.join(known)}.")
    return names


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def compact_value(value: Any, max_chars: int) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value[:max_chars]
    if isinstance(value, bytes):
        return f"<bytes:{len(value)}>"
    if isinstance(value, dict):
        compact: dict[str, Any] = {}
        for key, item in value.items():
            key_text = str(key)
            if key_text.lower() in {"screenshot", "image", "pixels"}:
                compact[key_text] = f"<omitted:{key_text}>"
            else:
                compact[key_text] = compact_value(item, max_chars)
        return compact
    if isinstance(value, (list, tuple)):
        return [compact_value(item, max_chars) for item in value[:20]]
    return repr(value)[:max_chars]


def compact_observation(observation: Any, max_chars: int) -> Any:
    compact = compact_value(observation, max_chars)
    encoded = json.dumps(compact, ensure_ascii=True, default=repr)
    if len(encoded) <= max_chars:
        return compact
    return {"truncated": True, "text": encoded[:max_chars]}


ACTIONABLE_ROLES = {
    "button",
    "checkbox",
    "combobox",
    "link",
    "menuitem",
    "radio",
    "searchbox",
    "spinbutton",
    "switch",
    "tab",
    "textbox",
}
TEXT_ROLES = {
    "LabelText",
    "StaticText",
    "heading",
    "paragraph",
    "text",
}


def ax_node_value(node: dict[str, Any], key: str) -> str:
    value = node.get(key)
    if isinstance(value, dict):
        inner = value.get("value")
        return inner if isinstance(inner, str) else ""
    return value if isinstance(value, str) else ""


def summarize_browsergym_observation(observation: Any) -> dict[str, Any]:
    if not isinstance(observation, dict):
        return {}
    summary: dict[str, Any] = {
        "url": observation.get("url"),
        "goal": observation.get("goal"),
        "openPages": observation.get("open_pages_urls"),
        "lastAction": observation.get("last_action"),
        "lastActionError": observation.get("last_action_error"),
        "focusedElementBid": observation.get("focused_element_bid"),
    }
    nodes = ((observation.get("axtree_object") or {}).get("nodes") or [])
    interactive = []
    visible_text = []
    seen_text = set()
    for node in nodes:
        if not isinstance(node, dict):
            continue
        role = ax_node_value(node, "role")
        name = ax_node_value(node, "name").strip()
        bid = node.get("browsergym_id")
        if bid and role in ACTIONABLE_ROLES and name:
            interactive.append({"bid": str(bid), "role": role, "name": name[:240]})
        if name and role in TEXT_ROLES and name not in seen_text:
            visible_text.append(name[:300])
            seen_text.add(name)
        if len(interactive) >= 80 and len(visible_text) >= 120:
            break
    summary["interactiveElements"] = interactive[:80]
    summary["visibleText"] = visible_text[:120]
    return summary


def compact_steps_for_agent(steps: list[dict[str, Any]], max_steps: int = 12) -> list[dict[str, Any]]:
    compact = []
    for step in steps[-max_steps:]:
        compact.append(
            {
                "step": step.get("step"),
                "kind": step.get("kind"),
                "action": step.get("action"),
                "url": step.get("url"),
                "notes": step.get("notes") or step.get("reason"),
            }
        )
    return compact


def step_env(env: Any, action: str) -> tuple[Any, float, bool, dict[str, Any]]:
    result = env.step(action)
    if len(result) == 5:
        observation, reward, terminated, truncated, info = result
        return observation, float(reward), bool(terminated or truncated), info or {}
    if len(result) == 4:
        observation, reward, done, info = result
        return observation, float(reward), bool(done), info or {}
    raise RuntimeError(f"Unexpected BrowserGym step result length: {len(result)}")


def call_agent_command(
    command: str,
    request: dict[str, Any],
    *,
    timeout: int,
) -> dict[str, Any]:
    completed = subprocess.run(
        shlex.split(command),
        input=json.dumps(request),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"Agent command exited {completed.returncode}: {completed.stderr.strip()}"
        )

    stdout = completed.stdout.strip()
    if not stdout:
        raise RuntimeError("Agent command returned no action.")
    try:
        response = json.loads(stdout)
        if isinstance(response, dict):
            return response
    except json.JSONDecodeError:
        pass
    return {"action": stdout}


def run_oracle(env: Any) -> list[dict[str, Any]]:
    """Solve the task from its answer key, then finish the episode like an agent would."""
    task = env.unwrapped.task
    case = fetch_json("case", f"{task.services.crm}/api/cases/{task.case_id}", task.reset_token)
    solve(env.unwrapped.page, case)
    _, reward, done, info = step_env(env, "send_msg_to_user('Finished.')")
    return [{"step": 1, "kind": "oracle", "reward": reward, "done": done, "info": info}]


def run_command_agent(
    *,
    args: argparse.Namespace,
    env: Any,
    trial_id: str,
    observation: Any,
    setup_info: dict[str, Any],
) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    prompt = env.unwrapped.task.prompt
    last_action = None

    for step_number in range(1, args.max_steps + 1):
        page = env.unwrapped.page
        # Only what an agent may know: no scores and no expected values.
        response = call_agent_command(
            args.agent_command,
            {
                "trialId": trial_id,
                "step": step_number,
                "maxSteps": args.max_steps,
                "prompt": prompt,
                "browser": {"url": page.url, "title": page.title()},
                "observation": compact_observation(observation, args.observation_max_chars),
                "observationSummary": summarize_browsergym_observation(observation),
                "lastAction": last_action,
                "previousSteps": compact_steps_for_agent(steps),
            },
            timeout=args.command_timeout,
        )
        # A bare stop still ends the episode through the environment, so it is scored.
        stopped = bool(response.get("stop"))
        action = "send_msg_to_user('Stopped.')" if stopped else response.get("action")
        if not action or not isinstance(action, str):
            raise RuntimeError("Agent response must include a string action or stop=true.")

        started = time.monotonic()
        observation, reward, done, info = step_env(env, action)
        last_action = action
        steps.append(
            {
                "step": step_number,
                "kind": "agent-stop" if stopped else "action",
                "action": action,
                "reward": reward,
                "done": done,
                "info": info if done else {},
                "durationSeconds": round(time.monotonic() - started, 6),
                "url": env.unwrapped.page.url,
                "notes": response.get("notes"),
                "usage": response.get("usage"),
            }
        )
        if done:
            break
    return steps


def aggregate_usage(trials: list[dict[str, Any]]) -> dict[str, Any]:
    usage: dict[str, float] = {}
    for trial in trials:
        for step in trial.get("steps", []):
            step_usage = step.get("usage")
            if not isinstance(step_usage, dict):
                continue
            for key, value in step_usage.items():
                if isinstance(value, (int, float)):
                    usage[key] = usage.get(key, 0) + value
    return usage


def summarize(trials: list[dict[str, Any]], names: list[str]) -> dict[str, Any]:
    by_task = {}
    for name in names:
        results = [trial for trial in trials if trial["task"] == name]
        passed = sum(1 for trial in results if trial["ok"])
        by_task[name] = {"trials": len(results), "passed": passed, "passRate": safe_rate(passed, len(results))}
    passed = sum(1 for trial in trials if trial["ok"])
    return {
        "trials": len(trials),
        "passed": passed,
        "passRate": safe_rate(passed, len(trials)),
        "byTask": by_task,
        "usage": aggregate_usage(trials),
    }


def run_trial(*, args: argparse.Namespace, run_id: str, name: str, trial_number: int, output_dir: Path) -> dict[str, Any]:
    from .env import ServiceUrls, make

    seed = args.seed + trial_number - 1
    trial_id = f"{run_id}-{name}-{seed}"
    trial: dict[str, Any] = {
        "ok": False,
        "status": "failed",
        "trialId": trial_id,
        "task": name,
        "seed": seed,
        "agent": agent_name(args),
        "model": args.model,
        "startedAt": utc_now(),
        "maxSteps": args.max_steps,
        "steps": [],
    }
    started = time.monotonic()
    env = make(
        name,
        headless=not args.headed,
        services=ServiceUrls(args.portal_url, args.crm_url, args.audit_url, args.documents_url),
        reset_token=args.reset_token,
        human_approval_granted=args.human_approval_granted,
    )
    try:
        observation, setup_info = env.reset(seed=seed)
        trial["caseId"] = env.unwrapped.task.case_id
        if args.oracle:
            steps = run_oracle(env)
        else:
            steps = run_command_agent(
                args=args, env=env, trial_id=trial_id, observation=observation, setup_info=setup_info
            )
        trial["steps"] = steps
        finished = bool(steps and steps[-1]["done"])
        trial["ok"] = finished and steps[-1]["reward"] == 1.0
        trial["status"] = "passed" if trial["ok"] else "failed" if finished else "out-of-steps"
        trial["evaluation"] = env.unwrapped.task.score()
    except Exception as error:
        trial["status"] = "error"
        trial["error"] = {"type": type(error).__name__, "message": str(error)}
    finally:
        env.close()
    trial["durationSeconds"] = round(time.monotonic() - started, 6)
    write_json(output_dir / "trials" / name / f"seed-{seed}.json", trial)
    return trial


def main() -> int:
    args = parse_args()
    names = task_names_from_arg(args.tasks)
    if args.trials < 1:
        raise SystemExit("--trials must be at least 1.")
    if args.max_steps < 1:
        raise SystemExit("--max-steps must be at least 1.")
    if not args.oracle and not args.agent_command and not args.dry_run:
        raise SystemExit("Provide --agent-command or --oracle.")

    run_id = args.run_id or f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{agent_name(args)}"
    output_dir = Path(args.output_dir) / run_id
    if args.dry_run:
        seeds = list(range(args.seed, args.seed + args.trials))
        print(json.dumps({"runId": run_id, "tasks": names, "seeds": seeds, "maxSteps": args.max_steps, "agent": agent_name(args)}, indent=2))
        return 0

    trials = []
    for name in names:
        for trial_number in range(1, args.trials + 1):
            trial = run_trial(args=args, run_id=run_id, name=name, trial_number=trial_number, output_dir=output_dir)
            trials.append(trial)
            print(json.dumps({key: trial.get(key) for key in ("task", "seed", "caseId", "status", "error") if trial.get(key) is not None}))

    result = {
        "ok": all(trial["ok"] for trial in trials),
        "runId": run_id,
        "createdAt": utc_now(),
        "agent": agent_name(args),
        "model": args.model,
        "summary": summarize(trials, names),
        "trials": trials,
    }
    write_json(output_dir / "run.json", result)
    print(json.dumps({"ok": result["ok"], "outputDir": str(output_dir), **result["summary"]}, indent=2))
    return 0 if result["ok"] or args.allow_failures else 1


if __name__ == "__main__":
    sys.exit(main())
