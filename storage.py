"""Открытие реестра и транзакционное сохранение изменений."""

from copy import deepcopy
from pathlib import Path

from backups import backup, prune
from database import people, archived, DATABASE, check_schema, connection, read_records, update_drives, update_employees
from migration import DRIVES, EMPLOYEES, create_database, validate, assign_numbers, upgrade, link_names
from inventory import prepare_inventory


class Storage:
    def __init__(self, directory, require_existing=False):
        self.folder = Path(directory).resolve(strict=True)
        self.photos = self.folder / 'photos'
        self.backups = self.folder / 'backups'
        self.path = self.folder / DATABASE
        self.migrated = False
        if not self.path.exists():
            if require_existing:
                raise ValueError(f'База {DATABASE} отсутствует. Восстановите её из резервной копии.')
            self.migrated = create_database(self.path)
        with connection(self.path) as db:
            version = db.execute('PRAGMA user_version').fetchone()[0]
        if version in (1, 2):
            with connection(self.path, write=True) as db:
                version = db.execute('PRAGMA user_version').fetchone()[0]
                if version in (1, 2):
                    upgrade(db, version, lambda rows: backup(self.path, self.backups, self.photos, rows))
            prune(self.backups)
        with connection(self.path) as db:
            check_schema(db)
            drives, employees = read_records(db)
            self.drives = validate(DRIVES, drives)
            if any(not d.get('inventory_number') for d in drives):
                raise ValueError('Отсутствует инвентарный номер')
            prepare_inventory(drives, 1)
            self.people = people(db)
            self.employees = validate(EMPLOYEES, employees)
            self.original_photos = {r[0] for r in db.execute('SELECT filename FROM original_photos')}
        self.photos.mkdir(exist_ok=True)

    @property
    def config(self):
        return dict(data_directory=str(self.folder), photos_directory=str(self.photos),
                    database_file=str(self.path))

    def archived_history(self):
        with connection(self.path) as db:
            return archived(db)

    def save(self, name, records):
        if name not in (DRIVES, EMPLOYEES):
            raise ValueError(name)
        records = deepcopy(records)
        if name == DRIVES:
            validate(name, records)
            old = {d['id'] for d in self.drives}
            link_names([d for d in records if d['id'] not in old and not d.get('employee_id')], self.people)
            for drive in records:
                key = drive.get('employee_id')
                if key is not None and (key not in self.people or self.people[key] != drive.get('issued_to')):
                    raise ValueError('Получатель не соответствует ID сотрудника')
        with connection(self.path, write=True) as db:
            if people(db) != self.people or read_records(db) != (self.drives, self.employees):
                raise ValueError('База изменена другим пользователем. Откройте её заново.')
            backup(self.path, self.backups, self.photos, self.drives)
            if name == DRIVES:
                assign_numbers(db, records)
                update_drives(db, self.drives, records)
                expected = (records, self.employees)
            else:
                update_employees(db, self.people, records)
                directory = people(db)
                drives = deepcopy(self.drives)
                for drive in drives:
                    if drive.get('employee_id'):
                        drive['issued_to'] = directory[drive['employee_id']]
                expected = (drives, list(directory.values()))
            if read_records(db) != expected:
                raise ValueError('Не удалось проверить сохранённые данные')
        if name == EMPLOYEES:
            self.people = directory
        self.drives, self.employees = expected
        prune(self.backups)
