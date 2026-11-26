"""Bounded, ordered main-thread updates with latest-snapshot coalescing."""
from collections import deque
from dataclasses import dataclass
from time import monotonic, time
import traceback
import bpy

from .i18n import rpt

MAX_BYTES = 256 * 1024 * 1024
MAX_JOBS = 512
is_applying = False


@dataclass
class Job:
    key: object
    callback: object
    size: int
    cancelled: bool = False


class Updates:
    def __init__(self):
        self.jobs = deque()
        self.latest = {}
        self.bytes = 0
        self.applied = 0
        self.coalesced = 0
        self.last_success = 0.0
        self.error = ''
        self.timer = self.drain

    @property
    def pending(self):
        return sum(not job.cancelled for job in self.jobs)

    def enqueue(self, callback, key=None, size=0):
        previous = self.latest.get(key) if key is not None else None
        total = self.bytes - (previous.size if previous else 0) + size
        if total > MAX_BYTES or (not previous and self.pending >= MAX_JOBS):
            raise ValueError(rpt('The sync queue is full. Finish the current busy operation, then press "Full Sync"'))
        if previous:
            previous.cancelled = True
            previous.callback = None
            self.bytes -= previous.size
            self.coalesced += 1
        elif key is None:
            self.latest.clear()  # Control messages are ordering barriers.
        job = Job(key, callback, size)
        self.jobs.append(job)
        self.bytes += size
        if key is not None:
            self.latest[key] = job
        if len(self.jobs) > 2 * MAX_JOBS:
            self.jobs = deque(j for j in self.jobs if not j.cancelled)
        if not bpy.app.timers.is_registered(self.timer):
            bpy.app.timers.register(self.timer, first_interval=0.01)

    def drain(self):
        global is_applying
        wm = bpy.context.window_manager
        if wm and wm.is_interface_locked:
            return 0.05
        deadline = monotonic() + 0.008
        while self.jobs:
            job = self.jobs.popleft()
            if job.cancelled:
                continue
            self.bytes -= job.size
            if self.latest.get(job.key) is job:
                del self.latest[job.key]
            try:
                is_applying = True
                job.callback()
                self.applied += 1
                self.last_success = time()
            except Exception as exc:
                self.error = str(exc)
                traceback.print_exc()
            finally:
                is_applying = False
            if monotonic() >= deadline:
                break
        return 0.01 if self.jobs else None

    def clear(self):
        if bpy.app.timers.is_registered(self.timer):
            bpy.app.timers.unregister(self.timer)
        self.jobs.clear()
        self.latest.clear()
        self.bytes = 0


updates = Updates()
