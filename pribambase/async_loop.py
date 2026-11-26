# Modern private event loop; derived from the original GPL-3.0 Pribambase loop.
"""Cooperative IO without changing another add-on's event loop."""
import asyncio
import logging
import bpy

log = logging.getLogger(__name__)
_loop = None
_tasks = set()


def setup_asyncio_executor():
    global _loop
    if _loop is None or _loop.is_closed():
        _loop = asyncio.new_event_loop()
    return _loop


def run_blocking(coro, timeout=3.0):
    loop = setup_asyncio_executor()
    if loop.is_running():
        return spawn(coro)
    return loop.run_until_complete(asyncio.wait_for(coro, timeout))


def spawn(coro):
    task = setup_asyncio_executor().create_task(coro)
    _tasks.add(task)
    def completed(t):
        _tasks.discard(t)
        if not t.cancelled() and t.exception():
            log.error('Pribambase task failed: %s', t.exception())
    task.add_done_callback(completed)
    ensure_async_loop()
    return task


def kick_async_loop():
    if _loop is None or _loop.is_closed():
        return None
    _loop.call_soon(_loop.stop)
    _loop.run_forever()
    from .addon import addon
    return 1 / 60 if addon.connected else 0.05


def ensure_async_loop():
    setup_asyncio_executor()
    if not bpy.app.timers.is_registered(kick_async_loop):
        bpy.app.timers.register(kick_async_loop, persistent=True)


def erase_async_loop():
    global _loop
    if bpy.app.timers.is_registered(kick_async_loop):
        bpy.app.timers.unregister(kick_async_loop)
    if _loop is not None and not _loop.is_closed():
        tasks = asyncio.all_tasks(_loop)
        for task in tasks:
            task.cancel()
        if tasks and not _loop.is_running():
            _loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))
        if not _loop.is_running():
            _loop.close()
            _loop = None
    _tasks.clear()
