"""Per-investigation tracing: graph steps, LLM calls, tool calls, fallbacks.

A Trace is attached to the current asyncio context with ``start_trace()``. LangGraph
runs parallel nodes as tasks that inherit the context, so every node, LLM call and
tool call made during one investigation lands in the same Trace object. When no trace
is active every hook is a cheap no-op, so production code paths pay nothing.

The eval runner (backend/eval/runner.py) reads these traces to score tool-call
correctness, fallback rate, token use, cost and latency per investigation.
"""
from __future__ import annotations

import functools
import inspect
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Callable

_current_trace: ContextVar["Trace | None"] = ContextVar("tracewell_trace", default=None)
_current_step: ContextVar[str | None] = ContextVar("tracewell_step", default=None)

_MAX_STR = 240
_MAX_ITEMS = 8


def summarize(value: Any, depth: int = 0) -> Any:
    """Make a value small and JSON-safe for a trace (truncate strings, cap lists)."""
    if depth > 3:
        return "..."
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value if len(value) <= _MAX_STR else value[:_MAX_STR] + "..."
    if isinstance(value, dict):
        items = list(value.items())[:_MAX_ITEMS * 2]
        return {str(k): summarize(v, depth + 1) for k, v in items}
    if isinstance(value, (list, tuple, set)):
        seq = list(value)
        out = [summarize(v, depth + 1) for v in seq[:_MAX_ITEMS]]
        if len(seq) > _MAX_ITEMS:
            out.append(f"... {len(seq) - _MAX_ITEMS} more")
        return out
    return summarize(str(value), depth + 1)


@dataclass
class Step:
    name: str
    started_ms: float
    ended_ms: float | None = None
    error: str | None = None
    fallback: bool = False
    fallback_reasons: list[str] = field(default_factory=list)
    llm_calls: list[dict] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "started_ms": round(self.started_ms, 2),
            "ended_ms": round(self.ended_ms, 2) if self.ended_ms is not None else None,
            "latency_ms": round(self.ended_ms - self.started_ms, 2) if self.ended_ms is not None else None,
            "error": self.error,
            "fallback": self.fallback,
            "fallback_reasons": self.fallback_reasons,
            "llm_calls": self.llm_calls,
            "tool_calls": self.tool_calls,
        }


class Trace:
    """Everything that happened during one investigation run."""

    def __init__(self, run_id: str | None = None):
        self.run_id = run_id or str(uuid.uuid4())
        self._t0 = time.perf_counter()
        self.steps: list[Step] = []
        self._by_name: dict[str, Step] = {}
        self.ended_ms: float | None = None

    def now_ms(self) -> float:
        return (time.perf_counter() - self._t0) * 1000

    def _step(self, name: str | None) -> Step:
        key = name or "unattributed"
        step = self._by_name.get(key)
        if step is None:
            step = Step(name=key, started_ms=self.now_ms())
            self.steps.append(step)
            self._by_name[key] = step
        return step

    def begin_step(self, name: str) -> Step:
        step = Step(name=name, started_ms=self.now_ms())
        self.steps.append(step)
        self._by_name[name] = step
        return step

    def end_step(self, step: Step, error: str | None = None) -> None:
        step.ended_ms = self.now_ms()
        step.error = error

    def record_llm_call(self, record: dict) -> None:
        self._step(_current_step.get()).llm_calls.append(record)

    def record_tool_call(self, record: dict) -> None:
        self._step(_current_step.get()).tool_calls.append(record)

    def mark_fallback(self, reason: str) -> None:
        step = self._step(_current_step.get())
        step.fallback = True
        if reason not in step.fallback_reasons:
            step.fallback_reasons.append(reason)

    def finish(self) -> None:
        self.ended_ms = self.now_ms()

    # --- aggregates used by the eval runner ---
    def all_llm_calls(self) -> list[dict]:
        return [c for s in self.steps for c in s.llm_calls]

    def all_tool_calls(self) -> list[dict]:
        return [c for s in self.steps for c in s.tool_calls]

    def to_dict(self) -> dict:
        ordered = sorted(self.steps, key=lambda s: s.started_ms)
        return {
            "run_id": self.run_id,
            "total_ms": round(self.ended_ms, 2) if self.ended_ms is not None else None,
            "steps": [s.to_dict() for s in ordered],
        }


def get_trace() -> Trace | None:
    return _current_trace.get()


def current_step() -> str | None:
    return _current_step.get()


@contextmanager
def start_trace(run_id: str | None = None):
    """Attach a fresh Trace to the current context for the duration of the block."""
    trace = Trace(run_id)
    token = _current_trace.set(trace)
    try:
        yield trace
    finally:
        trace.finish()
        _current_trace.reset(token)


def mark_fallback(reason: str) -> None:
    trace = _current_trace.get()
    if trace is not None:
        trace.mark_fallback(reason)


def traced_node(name: str, fn: Callable) -> Callable:
    """Wrap a LangGraph node so its latency, errors and nested calls are attributed."""

    @functools.wraps(fn)
    async def wrapper(state):
        trace = _current_trace.get()
        token = _current_step.set(name)
        step = trace.begin_step(name) if trace is not None else None
        try:
            result = await fn(state)
        except Exception as e:  # noqa: BLE001 - re-raised after recording
            if step is not None:
                trace.end_step(step, error=f"{type(e).__name__}: {e}")
            raise
        finally:
            _current_step.reset(token)
        if step is not None:
            trace.end_step(step)
        return result

    return wrapper


def tool(
    name: str,
    args: Callable[..., dict] | None = None,
    result: Callable[[Any], Any] | None = None,
) -> Callable:
    """Decorator that records a deterministic tool call into the active trace.

    ``args`` maps the call's arguments (excluding self) to a readable dict;
    ``result`` maps the return value to a short summary. Both default to
    ``summarize``. Works on sync and async callables.
    """

    def decorator(fn: Callable) -> Callable:
        sig = inspect.signature(fn)
        params = list(sig.parameters)
        has_self = bool(params) and params[0] == "self"

        def _arg_view(call_args, call_kwargs):
            bound = sig.bind_partial(*call_args, **call_kwargs)
            values = dict(bound.arguments)
            if has_self:
                values.pop("self", None)
            if args is not None:
                try:
                    return summarize(args(**values))
                except Exception:  # noqa: BLE001 - a bad view must never break the tool
                    pass
            return summarize(values)

        def _record(trace: Trace, call_args, call_kwargs, started: float, value=None, error=None):
            record = {
                "tool": name,
                "args": _arg_view(call_args, call_kwargs),
                "latency_ms": round((time.perf_counter() - started) * 1000, 3),
                "ok": error is None,
            }
            if error is not None:
                record["error"] = f"{type(error).__name__}: {error}"
            else:
                try:
                    record["result"] = summarize(result(value) if result else value)
                except Exception:  # noqa: BLE001
                    record["result"] = summarize(value)
            trace.record_tool_call(record)

        if inspect.iscoroutinefunction(fn):
            @functools.wraps(fn)
            async def async_wrapper(*a, **kw):
                trace = _current_trace.get()
                if trace is None:
                    return await fn(*a, **kw)
                started = time.perf_counter()
                try:
                    value = await fn(*a, **kw)
                except Exception as e:
                    _record(trace, a, kw, started, error=e)
                    raise
                _record(trace, a, kw, started, value=value)
                return value
            return async_wrapper

        @functools.wraps(fn)
        def sync_wrapper(*a, **kw):
            trace = _current_trace.get()
            if trace is None:
                return fn(*a, **kw)
            started = time.perf_counter()
            try:
                value = fn(*a, **kw)
            except Exception as e:
                _record(trace, a, kw, started, error=e)
                raise
            _record(trace, a, kw, started, value=value)
            return value
        return sync_wrapper

    return decorator
