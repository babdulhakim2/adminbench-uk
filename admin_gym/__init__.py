"""Admin Gym: UK government admin tasks for AI agents, starting with running a business."""

from .generator import FAMILIES, Task, generate

__all__ = ["FAMILIES", "Task", "generate", "make", "register"]


def __getattr__(name: str):
    # BrowserGym is only needed to run an environment, not to generate tasks.
    if name in {"make", "register"}:
        from . import env

        return getattr(env, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
