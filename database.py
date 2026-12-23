"""Схема и операции с записями SQLite. Транзакциями управляет вызывающий код."""

import json
import sqlite3
from contextlib import contextmanager

DATABASE = 'flashgive.db'
VERSION = 3
BASE_FIELDS = ('id', 'name', 'arrival_date', 'price', 'seller', 'comment', 'photo',
          'issued_to', 'issued_date')

INVENTORY_FIELDS = BASE_FIELDS + ('inventory_number', 'status', 'due_date')
FIELDS = INVENTORY_FIELDS + ('employee_id',)

SCHEMA = """
CREATE TABLE flash_drives (
    id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    arrival_date TEXT, price, seller TEXT, comment TEXT, photo TEXT,
    issued_to TEXT, issued_date TEXT,
    position INTEGER NOT NULL,
    has_history INTEGER NOT NULL,
    extra TEXT NOT NULL
);
CREATE TABLE employees (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE history (
    drive_id TEXT NOT NULL REFERENCES flash_drives(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    action TEXT NOT NULL,
    date TEXT NOT NULL,
    recipient TEXT, sender TEXT,
    extra TEXT NOT NULL,
    PRIMARY KEY (drive_id, position)
);
CREATE TABLE original_photos (filename TEXT PRIMARY KEY NOT NULL);
"""


def sqlite_uri(path, mode):
    uri = path.as_uri()
    # Для UNC сервер должен быть частью пути, а не authority URI SQLite.
    if uri.startswith('file://') and not uri.startswith('file:///'):
        uri = 'file://' + uri[len('file:'):]
    return f'{uri}?mode={mode}'


@contextmanager
def connection(path, write=False):
    # mode=rw не позволяет создать пустой файл вместо исчезнувшей базы.
    db = sqlite3.connect(sqlite_uri(path, 'rw'), uri=True, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        with db:
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield db
    finally:
        db.close()


def add_inventory_columns(db):
    db.execute('ALTER TABLE flash_drives ADD COLUMN inventory_number TEXT COLLATE NOCASE')
    db.execute('ALTER TABLE flash_drives ADD COLUMN status TEXT')
    db.execute('ALTER TABLE flash_drives ADD COLUMN due_date TEXT')
    db.execute('CREATE UNIQUE INDEX inventory_unique ON flash_drives(inventory_number)')
    db.execute('CREATE TABLE numbering (next_number INTEGER NOT NULL)')
    db.execute('INSERT INTO numbering VALUES (1)')
    db.execute('PRAGMA user_version=2')


def add_employee_links(db):
    db.execute('ALTER TABLE employees ADD COLUMN active INTEGER NOT NULL DEFAULT 1')
    db.execute('ALTER TABLE flash_drives ADD COLUMN employee_id INTEGER REFERENCES employees(id)')
    db.execute('ALTER TABLE history ADD COLUMN employee_id INTEGER REFERENCES employees(id)')
    db.execute('CREATE TABLE archived_history (snapshot TEXT NOT NULL)')
    db.execute(f'PRAGMA user_version={VERSION}')


def people(db):
    return dict(db.execute('SELECT id, name FROM employees WHERE active=1 ORDER BY id'))


def archived(db):
    return [json.loads(row[0]) for row in db.execute('SELECT snapshot FROM archived_history')]



def check_schema(db, version=VERSION):
    if db.execute('PRAGMA user_version').fetchone()[0] != version:
        raise ValueError('Неизвестная версия базы FlashGive')
    if db.execute('PRAGMA quick_check').fetchone()[0] != 'ok' or db.execute(
            'PRAGMA foreign_key_check').fetchone():
        raise ValueError('Нарушена целостность базы FlashGive')


def extras(record, keys):
    return json.dumps({k: v for k, v in record.items() if k not in keys}, ensure_ascii=False)


def put_drive(db, position, drive):
    values = [drive.get(field) for field in FIELDS]
    values.extend((position, int('history' in drive), extras(drive, (*FIELDS, 'history'))))
    # Замена одной карточки каскадно удаляет только её прежние события.
    db.execute('DELETE FROM flash_drives WHERE id=?', (drive['id'],))
    db.execute("""INSERT INTO flash_drives
        (id,name,arrival_date,price,seller,comment,photo,issued_to,issued_date,inventory_number,status,due_date,employee_id,position,has_history,extra)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", values)
    for i, event in enumerate(drive.get('history', [])):
        db.execute("""INSERT INTO history
            (drive_id,position,action,date,recipient,sender,employee_id,extra) VALUES (?,?,?,?,?,?,?,?)""",
                   (drive['id'], i, event['action'], event['date'], event.get('to'),
                    event.get('from'), event.get('employee_id'),
                    extras(event, ('action', 'date', 'to', 'from', 'employee_id'))))


def update_drives(db, before, after):
    old = {d['id']: (i, d) for i, d in enumerate(before)}
    for i, drive in enumerate(after):
        previous = old.pop(drive['id'], None)
        if previous is None or previous[1] != drive:
            put_drive(db, i, drive)
        elif previous[0] != i:
            db.execute('UPDATE flash_drives SET position=? WHERE id=?', (i, drive['id']))
    for _, drive in old.values():
        if drive.get('history'):
            snapshot = {k: drive[k] for k in ('inventory_number', 'name', 'history')}
            db.execute('INSERT INTO archived_history VALUES (?)', (json.dumps(snapshot, ensure_ascii=False),))
    db.executemany('DELETE FROM flash_drives WHERE id=?', ((key,) for key in old))


def update_employees(db, before, entries):
    """Исчезнувшие из справочника ID остаются в истории и не выдаются повторно."""
    keep = set()
    for entry in entries:
        if isinstance(entry, str):
            name = entry
            key = next((i for i, n in before.items() if i not in keep and n == name), None)
        else:
            key, name = entry
        if not isinstance(name, str) or not name.strip():
            raise ValueError('Введите ФИО сотрудника')
        if key is None:
            key = db.execute('INSERT INTO employees(name) VALUES (?)', (name,)).lastrowid
        elif key not in before or key in keep:
            raise ValueError('Неизвестный или повторный ID сотрудника')
        elif name != before[key]:
            db.execute('UPDATE employees SET name=? WHERE id=?', (name, key))
            db.execute('UPDATE flash_drives SET issued_to=? WHERE employee_id=?', (name, key))
        keep.add(key)
    for key in before.keys() - keep:
        if db.execute('SELECT 1 FROM flash_drives WHERE employee_id=?', (key,)).fetchone():
            raise ValueError(f'У сотрудника {before[key]} есть выданные флешки')
        db.execute('UPDATE employees SET active=0 WHERE id=?', (key,))


def read_records(db, fields=FIELDS):
    drives = {}
    for row in db.execute('SELECT * FROM flash_drives ORDER BY position'):
        drive = json.loads(row['extra'])
        drive.update({field: row[field] for field in fields if row[field] is not None})
        if row['has_history']:
            drive['history'] = []
        drives[row['id']] = drive
    for row in db.execute('SELECT * FROM history ORDER BY drive_id,position'):
        event = json.loads(row['extra'])
        event.update(action=row['action'], date=row['date'])
        if 'employee_id' in row.keys() and row['employee_id'] is not None:
            event['employee_id'] = row['employee_id']
        if row['recipient'] is not None:
            event['to'] = row['recipient']
        if row['sender'] is not None:
            event['from'] = row['sender']
        drives[row['drive_id']].setdefault('history', []).append(event)
    employees = (list(people(db).values()) if fields == FIELDS else
                 [row[0] for row in db.execute('SELECT name FROM employees ORDER BY id')])
    return list(drives.values()), employees
