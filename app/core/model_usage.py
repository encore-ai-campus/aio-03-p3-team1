from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic


class ModelUsage:
    def __init__(self):
        self.rows = defaultdict(lambda: {
            "calls": 0, "input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0,
            "cache_hits": 0, "failures": 0, "elapsed_ms": 0,
        })

    def snapshot(self) -> list[dict]:
        return [{"role": role, "model": model, **row} for (role, model), row in sorted(self.rows.items())]


current_usage: ContextVar[ModelUsage | None] = ContextVar("model_usage", default=None)


@contextmanager
def usage_scope():
    existing = current_usage.get()
    if existing is not None:
        yield existing
        return
    usage = ModelUsage()
    token = current_usage.set(usage)
    try:
        yield usage
    finally:
        current_usage.reset(token)


def cache_hit(role: str, model: str) -> None:
    usage = current_usage.get()
    if usage is not None:
        usage.rows[role, model]["cache_hits"] += 1


@contextmanager
def model_call(role: str, model: str):
    usage = current_usage.get()
    row = usage.rows[role, model] if usage is not None else None
    started = monotonic()
    responses = []
    if row is not None:
        row["calls"] += 1
    try:
        yield responses
    except Exception:
        if row is not None:
            row["failures"] += 1
        raise
    finally:
        if row is not None:
            row["elapsed_ms"] += round((monotonic() - started) * 1000)
            for response in responses:
                stats = getattr(response, "usage", None)
                incoming = getattr(stats, "input_tokens", getattr(stats, "prompt_tokens", 0))
                outgoing = getattr(stats, "output_tokens", 0)
                row["input_tokens"] += incoming if type(incoming) is int else 0
                row["output_tokens"] += outgoing if type(outgoing) is int else 0
                details = getattr(stats, "input_tokens_details", None)
                cached = getattr(details, "cached_tokens", 0)
                row["cached_input_tokens"] += cached if type(cached) is int else 0
