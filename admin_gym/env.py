"""The Admin Gym environment, built on BrowserGym and Gymnasium.

    import admin_gym
    env = admin_gym.make("vat")
    observation, info = env.reset(seed=7)
    observation, reward, terminated, truncated, info = env.step("click('a12')")

An episode ends when the agent submits the form, sends the user a message, or
reports the task as infeasible. The reward is 1.0 if the work is right, else 0.0.
Nothing about correctness is returned before then.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import playwright.sync_api
from browsergym.core.env import BrowserEnv
from browsergym.core.registration import register_task
from browsergym.core.task import AbstractBrowserTask

from .catalogue import TASKS
from .generator import FAMILIES, generate
from .scoring import DEFAULT_RESET_TOKEN, score_case

FINISH_INSTRUCTION = "When you have finished, or cannot go further, send the user a message saying what you did."


def service_url(variable: str, port: int) -> Any:
    return field(default_factory=lambda: os.getenv(variable, f"http://127.0.0.1:{port}").rstrip("/"))


@dataclass(frozen=True)
class ServiceUrls:
    portal: str = service_url("PORTAL_URL", 3000)
    crm: str = service_url("CRM_API_URL", 4000)
    audit: str = service_url("AUDIT_URL", 4001)
    documents: str = service_url("DOCUMENT_SERVER_URL", 4002)


def post_json(url: str, payload: dict[str, Any], reset_token: str) -> None:
    request = Request(
        url,
        method="POST",
        headers={"content-type": "application/json", "x-admin-gym-reset-token": reset_token},
        data=json.dumps(payload).encode("utf-8"),
    )
    try:
        with urlopen(request, timeout=10):
            pass
    except HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{url} returned {error.code}: {body}") from error
    except URLError as error:
        raise RuntimeError(f"{url} failed: {error.reason}. Is the stack running?") from error


def task_names() -> list[str]:
    return ["business", *FAMILIES, *TASKS]


class AdminGymTask(AbstractBrowserTask):
    """A hand-written case ("ad01-002"), or a family ("vat") that generates a task from the seed."""

    def __init__(
        self,
        seed: int | None,
        *,
        task: str = "business",
        services: ServiceUrls | None = None,
        reset_token: str = DEFAULT_RESET_TOKEN,
        human_approval_granted: bool = False,
    ) -> None:
        seed = 0 if seed is None else seed
        super().__init__(seed % 2**32)
        self.slow_mo = 0
        self.services = services or ServiceUrls()
        self.reset_token = reset_token
        self.human_approval_granted = human_approval_granted
        self.generated = None
        if task in TASKS:
            entry = TASKS[task]
            self.case_id = task
            self.service_seed = entry["seed"]
            self.start_path = entry["startPath"]
            prompt = entry["prompt"]
        else:
            self.generated = generate(task, seed)
            self.case_id = self.service_seed = self.generated.case_id
            self.start_path = self.generated.start_path
            prompt = self.generated.prompt
        self.prompt = f"{prompt} {FINISH_INSTRUCTION}"

    @classmethod
    def get_task_id(cls) -> str:
        return "admingym"

    def reset_services(self) -> None:
        payload: dict[str, Any] = {"trialId": f"admingym-{self.case_id}", "seed": self.service_seed}
        if self.generated:
            payload["task"] = {"case": self.generated.case, "documents": self.generated.documents}
        for base_url in (self.services.crm, self.services.documents, self.services.audit, self.services.portal):
            post_json(f"{base_url}/__admin/reset", payload, self.reset_token)

    def setup(self, page: playwright.sync_api.Page) -> tuple[str, dict[str, Any]]:
        self.reset_services()
        start_url = f"{self.services.portal}{self.start_path}"
        page.goto(start_url, timeout=10000)
        return self.prompt, {"caseId": self.case_id, "startUrl": start_url}

    def score(self) -> dict[str, Any]:
        return score_case(
            self.case_id, self.services.crm, self.services.audit, self.human_approval_granted, self.reset_token
        )

    def validate(
        self, page: playwright.sync_api.Page, chat_messages: list[dict[str, Any]]
    ) -> tuple[float, bool, str, dict[str, Any]]:
        # The first assistant message is BrowserGym's greeting, sent before the goal.
        roles = [message["role"] for message in chat_messages]
        after_goal = roles[roles.index("user") + 1 :] if "user" in roles else []
        evaluation = self.score()
        finished = evaluation.get("submitted") or "assistant" in after_goal or "infeasible" in after_goal
        if not finished:
            return 0.0, False, "", {}
        return float(bool(evaluation["ok"])), True, "", {"evaluation": evaluation}


def make(task: str = "business", *, headless: bool = True, **task_kwargs: Any) -> BrowserEnv:
    """Create an environment. ``reset(seed=n)`` chooses which generated task you get."""
    if task not in task_names():
        raise ValueError(f"Unknown task {task!r}. Choose from {', '.join(task_names())}.")
    return BrowserEnv(task_entrypoint=AdminGymTask, task_kwargs={"task": task, **task_kwargs}, headless=headless)


def register() -> None:
    """Register every task with Gymnasium, for example ``browsergym/admingym.vat``."""
    for name in task_names():
        register_task(id=f"admingym.{name}", task_class=AdminGymTask, default_task_kwargs={"task": name})
