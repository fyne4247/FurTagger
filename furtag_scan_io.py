"""Coordinate recoverable local writes across a folder scan's workers."""

from __future__ import annotations

import errno
import os
import threading
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, TypeVar

T = TypeVar("T")


class DiskScanStopped(OSError):
    """The run ended with local output still unsaved."""


@dataclass
class DiskSpaceRequest:
    path: Path
    result: str
    drive: str
    _reply: threading.Event = field(default_factory=threading.Event)
    _retry: bool = False

    def answer(self, retry: bool) -> None:
        self._retry = retry
        self._reply.set()

    def wait(self, cancelled: threading.Event) -> bool:
        while not cancelled.is_set():
            if self._reply.wait(0.1):
                return self._retry and not cancelled.is_set()
        return False


def _drive_name(path: Path) -> str:
    try:
        folder = path.resolve().parent
    except OSError:
        folder = path.absolute().parent
    for ancestor in (folder, *folder.parents):
        if os.path.ismount(ancestor):
            return str(ancestor)
    return folder.anchor or str(folder)


class ScanWrites:
    def __init__(self, cancelled: threading.Event,
                 ask: Callable[[DiskSpaceRequest], None],
                 resolved: Callable[[], None]) -> None:
        self.cancelled = cancelled
        self.ask = ask
        self.resolved = resolved
        self.stopped = False
        self.unsaved: set[str] = set()
        self._write_lock = threading.Lock()
        self._condition = threading.Condition()
        self._paused = False

    def allow_lookup(self) -> bool:
        # Requests admitted before a pause may finish and keep their results.
        with self._condition:
            while self._paused and not self.cancelled.is_set():
                self._condition.wait(0.1)
            return not self.cancelled.is_set()

    def mark_unsaved(self, path: Path, result: str) -> None:
        with self._condition:
            self.unsaved.add(f"{result} — {path}")

    def _reject(self, path: Path, result: str) -> None:
        self.mark_unsaved(path, result)
        raise DiskScanStopped(errno.ENOSPC, "Run ended with unsaved output", path)

    def write(self, path: Path, result: str, operation: Callable[[], T]) -> T:
        # Serialize attempted local writes. A second writer can keep its
        # completed lookup in memory while the first retries its failed write.
        with self._write_lock:
            if self.stopped:
                self._reject(path, result)
            try:
                return operation()
            except OSError as error:
                if error.errno not in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
                    raise

            with self._condition:
                self._paused = True
            try:
                while not self.cancelled.is_set():
                    request = DiskSpaceRequest(path, result, _drive_name(path))
                    self.ask(request)
                    if not request.wait(self.cancelled):
                        break
                    try:
                        return operation()
                    except OSError as error:
                        if error.errno not in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
                            raise
                self.stopped = True
                self.cancelled.set()
                self._reject(path, result)
            finally:
                with self._condition:
                    self._paused = False
                    self._condition.notify_all()
                self.resolved()


scan_writes: ContextVar[ScanWrites | None] = ContextVar("scan_writes", default=None)


def write_scan_output(path: Path, result: str, operation: Callable[[], T]) -> T:
    writes = scan_writes.get()
    if writes is None:
        return operation()
    return writes.write(path, result, operation)
