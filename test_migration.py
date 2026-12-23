"""Перенос реестра 1.x и проверки границ транзакций SQLite."""

import json
import sqlite3
import unittest
from pathlib import Path, PureWindowsPath
from database import sqlite_uri
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from database import DATABASE, connection
from migration import DRIVES, EMPLOYEES
from storage import Storage


class MigrationTests(unittest.TestCase):
    def test_unc_uri(self):
        path = PureWindowsPath('//server/share/USB #1/flashgive.db')
        for mode in ('ro', 'rw'):
            self.assertEqual(sqlite_uri(path, mode),
                             f'file:////server/share/USB%20%231/flashgive.db?mode={mode}')

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / 'Учёт #1 %'
        self.folder.mkdir()
        self.path = self.folder / DATABASE
        self.drives = [
            dict(name='Без ID', price=50, serial='009', comment='тест'),
            dict(id='keep', name='USB', photo='usb.jpg', price='10,25', seller='ООО',
                 issued_to='Петров', issued_date='12.10.2025', arrival_date='01.09.2025',
                 history=[{'action': 'issued', 'date': '2025-10-10T09:15', 'to': 'Анна'},
                          {'action': 'returned', 'date': '2025-10-11T12:00', 'from': 'Анна'},
                          {'action': 'issued', 'date': '2025-10-12T07:00',
                           'to': 'Петров', 'note': 'перевод'}])]
        self.employees = ['Анна', 'Анна', 'Петров']
        self.originals = {name: json.dumps(records, ensure_ascii=False).encode('utf-8-sig')
                          for name, records in [(DRIVES, self.drives), (EMPLOYEES, self.employees)]}

    def populate(self):
        for name, content in self.originals.items():
            (self.folder / name).write_bytes(content)

    def test_empty_folder(self):
        db = Storage(self.folder)
        self.assertFalse(db.migrated)
        self.assertEqual(db.drives, [])
        self.assertEqual(db.employees, [])
        self.assertTrue(self.path.is_file())
        for name in self.originals:
            self.assertFalse((self.folder / name).exists())

    def test_legacy_roundtrip_and_single_import(self):
        self.populate()
        db = Storage(self.folder)
        self.assertTrue(db.migrated)
        self.drives[0]['id'] = db.drives[0]['id']
        self.drives[0]['inventory_number'] = 'USB-0001'
        self.drives[1]['inventory_number'] = 'USB-0002'
        self.drives[1]['employee_id'] = 3
        self.drives[1]['history'][-1]['employee_id'] = 3
        self.assertEqual(db.drives, self.drives)
        self.assertEqual(db.employees, self.employees)
        with connection(self.path) as sql:
            self.assertEqual(sql.execute('SELECT COUNT(*) FROM history').fetchone()[0], 3)
            self.assertIsNone(sql.execute('PRAGMA foreign_key_check').fetchone())
        db.save(DRIVES, db.drives[:1])
        db.save(EMPLOYEES, ['Тест'])
        for name, content in self.originals.items():
            self.assertEqual((self.folder / name).read_bytes(), content)
        reopened = Storage(self.folder)
        self.assertFalse(reopened.migrated)
        self.assertEqual(reopened.drives, self.drives[:1])
        self.assertEqual(reopened.employees, ['Тест'])
        with connection(self.path) as sql:
            self.assertEqual(sql.execute('SELECT COUNT(*) FROM history').fetchone()[0], 0)

    def test_legacy_zip(self):
        archive = self.folder / 'old.zip'
        with ZipFile(archive, 'w') as z:
            for name, content in self.originals.items():
                z.writestr(name, content)
            z.writestr('photos/usb.jpg', b'original')
        with ZipFile(archive) as z:
            z.extractall(self.folder)
        db = Storage(self.folder)
        self.drives[1]['history'][-1]['employee_id'] = 3
        self.assertEqual(db.drives[1], dict(self.drives[1], inventory_number='USB-0002', employee_id=3))
        self.assertEqual((db.photos / 'usb.jpg').read_bytes(), b'original')

    def test_failed_import_can_retry(self):
        self.populate()
        with patch('migration.update_employees', side_effect=sqlite3.OperationalError('disk full')):
            with self.assertRaises(sqlite3.Error):
                Storage(self.folder)
        self.assertFalse(self.path.exists())
        self.assertFalse(list(self.folder.glob('*.tmp')))
        for name, content in self.originals.items():
            self.assertEqual((self.folder / name).read_bytes(), content)
        self.assertTrue(Storage(self.folder).migrated)

    def test_verification_failure_does_not_publish(self):
        self.populate()
        with patch('migration.read_records', return_value=([], [])):
            with self.assertRaises(ValueError):
                Storage(self.folder)
        self.assertFalse(self.path.exists())

    def test_damaged_database_never_replaced_by_json(self):
        self.populate()
        self.path.write_bytes(b'broken SQLite')
        with self.assertRaises(sqlite3.DatabaseError):
            Storage(self.folder)
        self.assertEqual(self.path.read_bytes(), b'broken SQLite')

    def test_missing_configured_database_blocks_import(self):
        self.populate()
        with self.assertRaises(ValueError):
            Storage(self.folder, require_existing=True)
        self.assertFalse(self.path.exists())

    def test_stale_session(self):
        first = Storage(self.folder)
        second = Storage(self.folder)
        first.save(DRIVES, [dict(name='Первая')])
        with self.assertRaises(ValueError):
            second.save(DRIVES, [dict(name='Вторая')])
        self.assertEqual(Storage(self.folder).drives, first.drives)
