"""Архивы SQLite и связанных фотографий."""

import os
import re
import sqlite3
import tempfile
import uuid
from contextlib import closing
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from database import sqlite_uri

KEEP_BACKUPS = 10
ARCHIVE_NAME = re.compile(r'flashgive-\d{8}-\d{6}-\d{6}-[a-f0-9]{32}\.zip')


def backup(database, backups, photos, drives):
    backups.mkdir(exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    archive = backups / f'flashgive-{stamp}-{uuid.uuid4().hex}.zip'
    tmp = archive.with_suffix('.tmp')
    try:
        with ZipFile(tmp, 'x', compression=ZIP_DEFLATED) as z:
            # Отдельное соединение читает последнее зафиксированное состояние.
            with tempfile.TemporaryDirectory(dir=backups) as folder:
                snapshot = Path(folder) / database.name
                with closing(sqlite3.connect(sqlite_uri(database, 'ro'), uri=True)) as src:
                    with closing(sqlite3.connect(snapshot)) as dst:
                        src.backup(dst)
                z.write(snapshot, database.name)
            for photo in {d.get('photo') for d in drives} - {'', None}:
                path = photos / photo
                try:
                    path.stat()
                except FileNotFoundError:
                    # Старая запись может ссылаться на уже утраченное фото.
                    continue
                z.write(path, 'photos/' + photo)
        os.replace(tmp, archive)
    finally:
        if tmp.exists():
            tmp.unlink()


def prune(backups):
    # Ошибка очистки не должна отменять уже завершённую запись.
    try:
        archives = sorted(p for p in backups.iterdir() if ARCHIVE_NAME.fullmatch(p.name))
        for old in archives[:-KEEP_BACKUPS]:
            old.unlink()
    except OSError as exc:
        print(f'Не удалось удалить старую копию — {exc}')
