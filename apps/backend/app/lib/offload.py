"""Run an async route handler on a worker thread with its own event loop.

Many handlers are declared ``async`` but do blocking work underneath
(the sync supabase-py client). Awaiting them on the main loop stalls every
other in-flight request. ``offload_event_loop`` moves the whole handler to
the threadpool and drives it with a private loop, so the main loop stays
free. Only apply it to handlers whose dependencies don't share
loop-bound resources (module-level AsyncClient / asyncio.Lock).
"""
from __future__ import annotations

import asyncio
import functools
from typing import Any, Awaitable, Callable, TypeVar

from fastapi.concurrency import run_in_threadpool

T = TypeVar("T")


def offload_event_loop(fn: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> T:
        return await run_in_threadpool(lambda: asyncio.run(fn(*args, **kwargs)))

    return wrapper
