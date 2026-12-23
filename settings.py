"""Атомарная запись пользовательских настроек."""

import json
import os
import tempfile
from pathlib import Path


def encode(data):
    return json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8')


def atomic_write(path, content):
    path = Path(path)
    f = tempfile.NamedTemporaryFile(dir=path.parent, suffix='.tmp', delete=False)
    tmp = Path(f.name)
    try:
        with f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except OSError:
        tmp.unlink()
        raise
