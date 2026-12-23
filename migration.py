"""Импорт реестров 1.x и обновление схемы SQLite до 2.3."""

import json
import os
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from inventory import prepare_inventory
from database import (BASE_FIELDS, INVENTORY_FIELDS, SCHEMA, add_employee_links,
                      add_inventory_columns, check_schema, connection, people,
                      read_records, update_drives, update_employees)


DRIVES = 'flash_drives.json'
EMPLOYEES = 'employees.json'


def validate(name, records):
    try:
        if not isinstance(records, list):
            raise ValueError('Ожидается список записей')
        if name == EMPLOYEES:
            if not all(isinstance(emp, str) and emp.strip() for emp in records):
                raise ValueError('Некорректный список сотрудников')
            return records

        ids = set()
        for index, drive in enumerate(records, 1):
            if not isinstance(drive, dict) or not isinstance(drive.get('name'), str):
                raise ValueError(f'Некорректная запись №{index}')
            if 'id' not in drive:
                drive['id'] = str(uuid.uuid4())
            key = drive['id']
            if not isinstance(key, str) or not key or key in ids:
                raise ValueError(f'Некорректный или повторный ID в записи №{index}')
            ids.add(key)
            photo = drive.get('photo', '')
            if not isinstance(photo, str) or (photo and (
                    Path(photo).name != photo or photo in ('.', '..') or ':' in photo)):
                raise ValueError(f'Некорректное имя фотографии в записи №{index}')
            if not isinstance(drive.get('comment', ''), str):
                raise ValueError(f'Некорректный комментарий в записи №{index}')
            for field in ('arrival_date', 'seller', 'issued_to', 'issued_date'):
                if field in drive and not isinstance(drive[field], str):
                    raise ValueError(f'Некорректное поле {field} в записи №{index}')
            history = drive.get('history', [])
            if not isinstance(history, list):
                raise ValueError(f'Некорректная история в записи №{index}')
            for event in history:
                if not isinstance(event, dict) or 'action' not in event:
                    raise ValueError(f'Некорректная операция в записи №{index}')
                datetime.fromisoformat(event.get('date', ''))
        return records
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{name} — {exc}') from exc


def legacy_files(folder):
    result = {}
    for name in (DRIVES, EMPLOYEES):
        try:
            result[name] = (folder / name).read_bytes()
        except FileNotFoundError:
            continue
    return result


def create_database(path):
    originals = legacy_files(path.parent)
    data = {}
    for name in (DRIVES, EMPLOYEES):
        try:
            records = json.loads(originals.get(name, b'[]').decode('utf-8-sig'))
        except ValueError as exc:
            raise ValueError(f'{name} — {exc}') from exc
        data[name] = validate(name, records)

    with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.tmp', delete=False) as f:
        temp = Path(f.name)
    try:
        with connection(temp, write=True) as db:
            for statement in SCHEMA.split(';'):
                if statement.strip():
                    db.execute(statement)
            add_inventory_columns(db)
            assign_numbers(db, data[DRIVES])
            add_employee_links(db)
            update_employees(db, {}, data[EMPLOYEES])
            link_names(data[DRIVES], people(db))
            update_drives(db, [], data[DRIVES])
            db.executemany('INSERT OR IGNORE INTO original_photos VALUES (?)',
                           ((os.path.normcase(d['photo']),) for d in data[DRIVES] if d.get('photo')))
        with connection(temp) as db:
            check_schema(db)
            if read_records(db) != (data[DRIVES], data[EMPLOYEES]):
                raise ValueError('Данные после переноса не совпадают с оригиналом')
        if originals != legacy_files(path.parent):
            raise ValueError('Исходные файлы изменились во время переноса. Повторите открытие.')
        # Публикация без перезаписи базы, созданной другим экземпляром.
        if os.name == 'nt':
            os.rename(temp, path)
        else:
            os.link(temp, path)
        return bool(originals)
    finally:
        if temp.exists():
            temp.unlink()


def assign_numbers(db, drives):
    counter = db.execute('SELECT next_number FROM numbering').fetchone()[0]
    next_number = prepare_inventory(drives, counter)
    db.execute('UPDATE numbering SET next_number=?', (next_number,))


def link_names(drives, directory):
    unique = {}
    for key, name in directory.items():
        unique[name] = None if name in unique else key
    for drive in drives:
        for item, name in [(drive, drive.get('issued_to'))] + [
                (e, e.get('to') or e.get('from')) for e in drive.get('history', [])]:
            item.pop('employee_id', None)
            if unique.get(name):
                item['employee_id'] = unique[name]


def upgrade(db, version, make_backup):
    check_schema(db, version=version)
    drives, employees = read_records(db, BASE_FIELDS if version == 1 else INVENTORY_FIELDS)
    validate(DRIVES, drives)
    validate(EMPLOYEES, employees)
    make_backup(drives)
    if version == 1:
        add_inventory_columns(db)
        assign_numbers(db, drives)
    add_employee_links(db)
    link_names(drives, people(db))
    for drive in drives:
        db.execute("""UPDATE flash_drives SET inventory_number=?, status=?, due_date=?,
                      employee_id=? WHERE id=?""",
                   (drive['inventory_number'], drive.get('status'), drive.get('due_date'),
                    drive.get('employee_id'), drive['id']))
        for pos, event in enumerate(drive.get('history', [])):
            db.execute('UPDATE history SET employee_id=? WHERE drive_id=? AND position=?',
                       (event.get('employee_id'), drive['id'], pos))
    check_schema(db)
    if read_records(db) != (drives, employees):
        raise ValueError('Не удалось проверить обновление базы до 2.3')
