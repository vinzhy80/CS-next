"""Monkey-patch _multiprocessing.SemLock for Android (no /dev/shm POSIX semaphore).

Android's Bionic libc lacks /dev/shm, so sem_open() fails with ENOENT.
This replaces _multiprocessing.SemLock with a file-based implementation using
fcntl.flock for mutual exclusion and a count file for the semaphore value.

Also patches multiprocessing.context.get_context to return 'fork' even when
'spawn' is requested, so child processes inherit the patched SemLock.

Usage:
    PYTHONPATH=. python3 -c "import semfix_patch; import unittest; unittest.main()"
"""

import os
import sys
import fcntl
import tempfile
import time
import uuid
import multiprocessing
import _multiprocessing

# --- Patch get_context so 'spawn' requests return 'fork' instead ---
_orig_get_context = multiprocessing.get_context


def _patched_get_context(method=None):
    if method is None or method == "spawn":
        method = "fork"
    return _orig_get_context(method)


multiprocessing.get_context = _patched_get_context

# Force fork as default start method
try:
    multiprocessing.set_start_method("fork")
except RuntimeError:
    pass  # already set

_SEM_DIR = os.path.join(tempfile.gettempdir(), "csnext_sem")
os.makedirs(_SEM_DIR, exist_ok=True)


class FileSemLock:
    """File-based counting semaphore using fcntl.flock + count file."""

    _counter = 0
    SEM_VALUE_MAX = 0x7fffffff
    SEM_FAILED = None

    def __init__(self, *args, **kwargs):
        # _multiprocessing.SemLock(kind, value, maxvalue, name, ...)
        if len(args) >= 3:
            self._kind = args[0]
            self._value = args[1]
            self._maxvalue = args[2]
        else:
            self._kind = kwargs.get("kind", 0)
            self._value = kwargs.get("value", 1)
            self._maxvalue = kwargs.get("maxvalue", 1)

        # Attributes needed by multiprocessing.synchronize.SemLock
        self.handle = f"file-semlock-{uuid.uuid4().hex[:8]}"
        self.name = None
        self.kind = self._kind
        self.maxvalue = self._maxvalue

        FileSemLock._counter += 1
        uid = f"{os.getpid()}_{FileSemLock._counter}_{uuid.uuid4().hex[:8]}"
        self._lockfile = os.path.join(_SEM_DIR, f"lock_{uid}")
        self._countfile = os.path.join(_SEM_DIR, f"cnt_{uid}")

        # Initialize count file
        fd = os.open(self._countfile, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o644)
        try:
            os.write(fd, str(self._value).encode())
        finally:
            os.close(fd)

    def _is_mine(self):
        """Return True if this semaphore is 'locked' (value == 0).

        Matches CPython's _SemLock_ismine() which checks sem_value == 0.
        Used by Condition.wait() to verify the caller holds the lock.
        """
        return self._read_value() == 0

    def _count(self):
        """Return the current semaphore value."""
        return self._read_value()

    @classmethod
    def _rebuild(cls, kind, value, maxvalue, name):
        """Rebuild semlock from pickled state (for __setstate__)."""
        obj = cls.__new__(cls)
        obj._kind = kind
        obj._value = value
        obj._maxvalue = maxvalue
        obj.name = name
        obj.handle = f"file-semlock-rebuilt-{uuid.uuid4().hex[:8]}"
        obj.kind = kind
        obj.maxvalue = maxvalue

        cls._counter += 1
        uid = f"{os.getpid()}_{cls._counter}_{uuid.uuid4().hex[:8]}"
        obj._lockfile = os.path.join(_SEM_DIR, f"lock_{uid}")
        obj._countfile = os.path.join(_SEM_DIR, f"cnt_{uid}")

        fd = os.open(obj._countfile, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o644)
        try:
            os.write(fd, str(value).encode())
        finally:
            os.close(fd)

        return obj

    def _read_value(self):
        fd = os.open(self._countfile, os.O_RDONLY)
        try:
            content = b""
            while True:
                chunk = os.read(fd, 64)
                if not chunk:
                    break
                content += chunk
        finally:
            os.close(fd)
        text = content.strip()
        return int(text) if text else 0

    def _write_value(self, val):
        fd = os.open(self._countfile, os.O_WRONLY | os.O_TRUNC, 0o644)
        try:
            os.write(fd, str(val).encode())
        finally:
            os.close(fd)

    def acquire(self, block=True, timeout=None):
        while True:
            fd = os.open(self._lockfile, os.O_CREAT | os.O_RDWR, 0o644)
            try:
                flags = fcntl.LOCK_EX if block else (fcntl.LOCK_EX | fcntl.LOCK_NB)
                try:
                    fcntl.flock(fd, flags)
                except (OSError, BlockingIOError):
                    os.close(fd)
                    if not block:
                        return False
                    time.sleep(0.001)
                    continue

                val = self._read_value()
                if val > 0:
                    val -= 1
                    self._write_value(val)
                    fcntl.flock(fd, fcntl.LOCK_UN)
                    os.close(fd)
                    return True
                else:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                    os.close(fd)
                    if not block:
                        return False
                    time.sleep(0.001)
            except Exception:
                try:
                    os.close(fd)
                except OSError:
                    pass
                raise

    def release(self):
        fd = os.open(self._lockfile, os.O_CREAT | os.O_RDWR, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            val = self._read_value()
            if self._maxvalue is not None and val >= self._maxvalue:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
                raise ValueError("semaphore released too many times")
            val += 1
            self._write_value(val)
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *args):
        self.release()


# Replace _multiprocessing.SemLock so multiprocessing.synchronize.SemLock
# (and Lock, Semaphore, RLock, Event, Condition, Queue) use our implementation.
_multiprocessing.SemLock = FileSemLock

# Patch SemLock.__getstate__ to return (kind, value, maxvalue, name) instead of
# (handle, kind, maxvalue, name) so _rebuild receives the right argument order.
import multiprocessing.synchronize

_orig_getstate = multiprocessing.synchronize.SemLock.__getstate__


def _patched_getstate(self):
    sl = self._semlock
    return (sl.kind, sl._value, sl._maxvalue, sl.name)


multiprocessing.synchronize.SemLock.__getstate__ = _patched_getstate
