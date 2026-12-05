"""Atomic same-directory replacement for legacy single-process storage."""
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

@contextmanager
def atomic_open(path, mode='w', encoding='utf-8'):
    if mode != 'w':
        raise ValueError('Only replacement writes supported')
    path = Path(path)
    fd, temp = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding=encoding) as stream:
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
