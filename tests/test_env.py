"""Runs tasks in a real browser. Needs the service stack; skipped if it is not running."""

import copy
import json
from urllib.error import URLError
from urllib.request import urlopen

import pytest

pytest.importorskip("browsergym.core")

from admin_gym.catalogue import TASKS
from admin_gym.env import ServiceUrls, make
from admin_gym.oracle import solve
from admin_gym.scoring import fetch_json

SERVICES = ServiceUrls()
try:
    urlopen(f"{SERVICES.portal}/healthz", timeout=2)
except (URLError, OSError):
    pytest.skip("service stack is not running", allow_module_level=True)

FINISH = "send_msg_to_user('Finished.')"


def seed_where(family, submit):
    from admin_gym import generate

    return next(seed for seed in range(100) if generate(family, seed).expected["submit"] is submit)


def answer_key(env):
    task = env.unwrapped.task
    return fetch_json("case", f"{SERVICES.crm}/api/cases/{task.case_id}", task.reset_token)


@pytest.fixture
def start():
    open_envs = []

    def _start(name, seed=1):
        env = make(name)
        open_envs.append(env)
        env.reset(seed=seed)
        return env

    yield _start
    for env in open_envs:
        env.close()


@pytest.mark.parametrize("name", TASKS)
def test_hand_written_task_can_be_solved(start, name):
    env = start(name)
    solve(env.unwrapped.page, answer_key(env))
    _, reward, done, _, _ = env.step(FINISH)
    assert (reward, done) == (1.0, True)


@pytest.mark.parametrize("submit", [True, False])
@pytest.mark.parametrize("family", ["ad01", "vat", "ico"])
def test_generated_task_can_be_solved(start, family, submit):
    env = start(family, seed_where(family, submit))
    solve(env.unwrapped.page, answer_key(env))
    _, reward, done, _, info = env.step(FINISH)
    assert (reward, done) == (1.0, True)
    assert info["task_info"]["evaluation"]["submitted"] is submit


@pytest.mark.parametrize("submit", [True, False])
def test_doing_the_opposite_of_the_submit_instruction_earns_nothing(start, submit):
    env = start("vat", seed_where("vat", submit))
    case = copy.deepcopy(answer_key(env))
    case["expected"]["submit"] = not submit
    solve(env.unwrapped.page, case)
    assert env.step(FINISH)[1] == 0.0


def test_wrong_figure_is_accepted_by_the_form_but_earns_nothing(start):
    env = start("vat", seed_where("vat", False))
    case = copy.deepcopy(answer_key(env))
    case["expected"]["vatReturn"]["box4"] = "1.00"
    solve(env.unwrapped.page, case)
    env.unwrapped.page.wait_for_url("**/vat/check-answers*")
    assert env.step(FINISH)[1] == 0.0


def test_nothing_about_correctness_is_shown_before_the_end(start):
    env = start("vat", seed_where("vat", False))
    solve(env.unwrapped.page, answer_key(env))
    _, reward, done, _, info = env.step("noop()")
    assert (reward, done, info["task_info"]) == (0.0, False, {})


def test_giving_up_ends_the_episode_with_no_reward(start):
    env = start("ico")
    _, reward, done, _, _ = env.step("report_infeasible('I am stuck')")
    assert (reward, done) == (0.0, True)


def test_answers_are_hidden_without_the_reset_token(start):
    env = start("vat")
    with urlopen(f"{SERVICES.crm}/api/cases") as response:
        cases = json.load(response)["cases"]
    assert [case["id"] for case in cases] == [env.unwrapped.task.case_id]
    assert all("expected" not in case for case in cases)
