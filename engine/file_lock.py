"""Advisory cross-process locks for read-modify-write metadata operations.

The embedded runtime is Linux/Debian. flock coordinates cooperating CS-next
processes that use this helper; it is not a security boundary against other
processes with the same Android application UID.
"""
from __future__ import annotations

import fcntl
import os
import stat
from functools import wraps
from typing import Callable


def serialized_update(lock_path_for: Callable) -> Callable:
    """Serialize a complete metadata mutation across threads and processes."""
    def decorate(function: Callable) -> Callable:
        @wraps(function)
        def wrapped(*args, **kwargs):
            lock_path = lock_path_for(args, kwargs)
            flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(lock_path, flags, 0o600)
            try:
                metadata = os.fstat(fd)
                if not stat.S_ISREG(metadata.st_mode):
                    raise RuntimeError("Metadata lock must be a regular file")
                fcntl.flock(fd, fcntl.LOCK_EX)
                try:
                    return function(*args, **kwargs)
                finally:
                    fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)
        return wrapped
    return decorate
