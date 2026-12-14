"""Request-local coalescing, never a cross-session authorization/data cache."""
from contextlib import contextmanager
from contextvars import ContextVar
import copy
from functools import wraps
import logging
import os
import time

_render = ContextVar("vnjob_render", default=None)
_fresh = ContextVar("vnjob_fresh_reads", default=False)
logger = logging.getLogger("vnjob.performance")
if os.environ.get("VNJOB_PROFILE") == "1" and not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[vnjob.performance] %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def begin_render():
    _render.set({"reads": {}, "metrics": {}})


def end_render():
    _render.set(None)


def record(operation, elapsed, error=None):
    context = _render.get()
    if context is not None:
        item = context["metrics"].setdefault(operation, {"calls": 0, "seconds": 0.0, "errors": 0})
        item["calls"] += 1
        item["seconds"] += elapsed
        item["errors"] += error is not None
    if os.environ.get("VNJOB_PROFILE") == "1":
        # Fixed operation name + numbers/type only. No function args or AWS payloads.
        logger.info("operation=%s duration_ms=%.3f error_type=%s", operation, elapsed * 1000,
                    type(error).__name__ if error else "none")


def profiled(operation):
    def decorate(function):
        @wraps(function)
        def call(*args, **kwargs):
            started, error = time.perf_counter(), None
            try:
                return function(*args, **kwargs)
            except Exception as exc:
                error = exc
                raise
            finally:
                record(operation, time.perf_counter() - started, error)
        return call
    return decorate


def memo_read(key, loader, cache_if=lambda value: True):
    context = _render.get()
    if context is None:
        return loader()
    if _fresh.get():
        context["reads"].pop(key, None)
        value = loader()
        if cache_if(value):
            context["reads"][key] = copy.deepcopy(value)
        return value
    if key not in context["reads"]:
        # Exceptions never enter the memo; reads return decoded values, never streams.
        value = loader()
        if not cache_if(value):
            return value
        context["reads"][key] = copy.deepcopy(value)
    return copy.deepcopy(context["reads"][key])


def invalidate_read(key=None):
    context = _render.get()
    if context is not None:
        if key is None:
            context["reads"].clear()
        else:
            context["reads"].pop(key, None)


def invalidate_s3_object(bucket, key):
    context = _render.get()
    if context is not None:
        for identity in list(context["reads"]):
            if (isinstance(identity, tuple) and len(identity) == 4 and identity[0] == "s3"
                    and identity[2:] == (bucket, key)):
                context["reads"].pop(identity, None)


@contextmanager
def fresh_reads():
    token = _fresh.set(True)
    try:
        yield
    finally:
        _fresh.reset(token)


def fresh_operation(function):
    @wraps(function)
    def call(*args, **kwargs):
        with fresh_reads():
            return function(*args, **kwargs)
    return call


def metrics():
    return copy.deepcopy((_render.get() or {}).get("metrics", {}))
