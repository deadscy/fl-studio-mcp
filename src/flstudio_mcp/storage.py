"""Atomic, flushed local metadata writes. Callers must hold their resource lock.

An interrupted write never promotes a temporary file on the next read. fsync
flushes file contents; Windows directory durability/power-loss is not guaranteed.
"""

import os
from pathlib import Path


def atomic_write(path, content, temporary=None):
    path = Path(path)
    temporary = Path(temporary) if temporary else path.with_name(path.name + ".tmp")
    for candidate in (path, temporary):
        if candidate.resolve() != candidate or candidate.is_symlink():
            raise ValueError("Atomic write path redirected")
    options = {} if isinstance(content, bytes) else {"encoding": "utf-8", "newline": ""}
    with temporary.open("wb" if isinstance(content, bytes) else "w", **options) as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
