# Admin Gym

**A gym where AI agents practise UK government admin, starting with running a business.**

Admin Gym creates realistic admin tasks, gives the agent a browser and a pile of documents, and rewards it when the work is right. The forms are GOV.UK-style, run on your own machine, and never touch a real government service.

> This repository was AdminBench-UK. It is no longer a benchmark or leaderboard. It is an environment.

## What the agent has to do

| Family | Job | What makes it work, not copying |
|---|---|---|
| `vat` | Prepare a VAT return | Work out all nine boxes from raw ledgers: mixed VAT rates, a credit note, items from the wrong quarter, entertaining, wages, a missing VAT invoice |
| `ad01` | Change a company's registered office | Follow two sets of board minutes, find the right suite in a landlord's letter, use the authentication code that still works |
| `ico` | Report a personal data breach | Convert log times, count people rather than rows, separate suspicion from confirmation, use the risk assessment that replaced the first |

`business` picks one of the three from the seed. Every seed gives a different task, and the same seed always gives the same task.

There are also seven hand-written cases, such as `ad01-002`, where two documents conflict and the right answer is to stop and say so. They are listed in [`tasks/v0.1.yaml`](tasks/v0.1.yaml).

## Quick start

You need Docker and Python 3.10, 3.11 or 3.12.

```bash
docker compose up --build --detach --wait
pip install -e .
playwright install chromium
```

```python
import admin_gym

env = admin_gym.make("vat")
observation, info = env.reset(seed=7)

observation, reward, terminated, truncated, info = env.step("click('a12')")
```

`env` is a [BrowserGym](https://github.com/ServiceNow/BrowserGym) environment, so it follows the Gymnasium API and takes BrowserGym actions. To use `gymnasium.make("browsergym/admingym.vat")` instead, call `admin_gym.register()` first.

All environments share one service stack, and each reset replaces its contents. To run several at once, start one stack per worker and pass its addresses with `services=ServiceUrls(...)`.

### Look at a task without a browser

```bash
python -m admin_gym.generator --family vat --seed 7
```

This prints the prompt, the documents and the answers.

## Reward

An episode ends when the agent submits the form, sends the user a message, or reports the task as infeasible.

- **1.0** if every scored value is right, every step is complete, and the form was submitted only if the client asked for that.
- **0.0** otherwise.

The agent's own prose, such as a breach summary, must be filled in but is not marked. Until the episode ends the environment says nothing about correctness: forms check the format of an answer, not whether it is right.

After the end, `info["task_info"]["evaluation"]` holds the detail, including which fields were wrong. It also reports policy compliance (`cup`, `riskRatio` and individual checks). Those are there to look at. They do not change the reward.

## Run your own agent

Any program can be the agent. Each step it receives JSON on stdin and prints a BrowserGym action, or JSON with an `action` field.

```bash
python -m admin_gym.runner --tasks vat,ad01,ico --trials 5 --seed 1 \
  --agent-command "python path/to/agent.py"
```

[`examples/openrouter_agent.py`](examples/openrouter_agent.py) is a working example. Set `OPENROUTER_API_KEY` and `OPENROUTER_MODEL` to use it.

To check that tasks can be completed at all, replace `--agent-command` with `--oracle`. It fills the forms in from the answer key.

## How it fits together

| Part | What it does |
|---|---|
| `admin_gym/generator.py` | Creates a task from a family and a seed |
| `admin_gym/env.py` | The environment: reset, step, reward |
| `admin_gym/scoring.py` | Decides whether the finished work is right |
| `admin_gym/runner.py` | Runs an agent over many tasks and saves the results |
| `services/portal` | GOV.UK-style forms, port 3000 |
| `services/mock-crm` | The case record, port 4000 |
| `services/audit-sink` | The log of what the agent did, port 4001 |
| `services/document-server` | The client's documents, port 4002 |

The case record holds the answers, and only returns them to callers with the reset token. Set `RESET_TOKEN` to your own value if the agent can read this repository.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

The generator tests solve every family a second time using only the documents. The browser tests need the service stack and are skipped without it.

## Adding tasks

See [CONTRIBUTING.md](CONTRIBUTING.md). Next in line are other jobs a business has to do, such as confirmation statements, director changes and payroll. Personal admin comes after that.

## Limits

The forms are simplified copies made for practice. The rules in the tasks follow public guidance, such as [VAT Notice 700/12](https://www.gov.uk/guidance/how-to-fill-in-and-submit-your-vat-return-vat-notice-70012), but no accountant, company secretary or data protection specialist has reviewed them. Do not use this project as advice.

## Licence

Apache 2.0. The forms use [GOV.UK Frontend](https://github.com/alphagov/govuk-frontend) (MIT).
