from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from database import DATABASE, SCHEMA, VERSION, connection
from dashboard import FILTERS, summary, visible_rows
from inventory import (FAULTY, ISSUED, LOST, OVERDUE, RETIRED, STOCK,
                       display_status, due_date, edit_state, state)
from storage import DRIVES, Storage


class InventoryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder / DATABASE

    def version_20(self):
        self.path.touch()
        with connection(self.path, write=True) as db:
            db.executescript(SCHEMA)
            db.execute('PRAGMA user_version=1')
            db.execute("""INSERT INTO flash_drives (id,name,position,has_history,extra,issued_to)
                       VALUES ('a','USB',0,1,'{}','Анна'), ('b','USB',1,0,'{}',NULL)""")
            db.execute("""INSERT INTO history (drive_id,position,action,date,recipient,extra)
                       VALUES ('a',0,'issued','2024-02-10','Анна','{}')""")

    def test_upgrade_and_snapshot(self):
        self.version_20()
        db = Storage(self.folder)
        self.assertEqual([d['inventory_number'] for d in db.drives], ['USB-0001', 'USB-0002'])
        self.assertEqual([state(d) for d in db.drives], [ISSUED, STOCK])
        self.assertEqual(db.drives[0]['history'][0]['to'], 'Анна')
        self.assertEqual(Storage(self.folder).drives, db.drives)
        self.assertEqual(len(list(db.backups.glob('*.zip'))), 1)
        with ZipFile(next(db.backups.glob('*.zip'))) as z:
            z.extractall(self.folder / 'before')
        with connection(self.folder / 'before' / DATABASE) as sql:
            self.assertEqual(sql.execute('PRAGMA user_version').fetchone()[0], 1)
        with connection(self.path) as sql:
            self.assertEqual(sql.execute('PRAGMA user_version').fetchone()[0], VERSION)

    def test_upgrade_rollback(self):
        self.version_20()
        with patch('migration.assign_numbers', side_effect=ValueError):
            with self.assertRaises(ValueError):
                Storage(self.folder)
        with connection(self.path) as sql:
            self.assertEqual(sql.execute('PRAGMA user_version').fetchone()[0], 1)
            self.assertNotIn('inventory_number', [r[1] for r in sql.execute('PRAGMA table_info(flash_drives)')])
        self.assertEqual(len(Storage(self.folder).drives), 2)

    def test_numbers_stable_after_delete(self):
        db = Storage(self.folder)
        db.save(DRIVES, [dict(name='A'), dict(name='B', inventory_number='usb-0001')])
        self.assertEqual(db.drives[0]['inventory_number'], 'USB-0002')
        db.save(DRIVES, db.drives[1:])
        db.save(DRIVES, [*db.drives, dict(name='C')])
        self.assertEqual([d['inventory_number'] for d in db.drives], ['usb-0001', 'USB-0003'])

    def test_duplicate_rejected(self):
        db = Storage(self.folder)
        db.save(DRIVES, [dict(name='A', inventory_number='Учёт-1')])
        with self.assertRaises(ValueError):
            db.save(DRIVES, [*db.drives, dict(name='B', inventory_number=' учёт-1 ')])
        self.assertEqual(Storage(self.folder).drives, db.drives)

    def test_deadline_boundaries(self):
        drive = dict(issued_to='Анна', due_date='29.02.2024')
        self.assertEqual(display_status(drive, date(2024, 2, 28)), ISSUED)
        self.assertEqual(display_status(drive, date(2024, 2, 29)), ISSUED)
        self.assertEqual(display_status(drive, date(2024, 3, 1)), OVERDUE)
        self.assertEqual(display_status(dict(issued_to='Анна')), ISSUED)
        for text in ('31.02.2024', '28.02.2024', '25'):
            with self.assertRaises(ValueError):
                due_date(text, '29.02.2024')

    def test_status_change_and_deadline(self):
        db = Storage(self.folder)
        drive = dict(name='USB', issued_to='Анна', issued_date='01.01.2020')
        edit_state(drive, ISSUED, '02.01.2020')
        self.assertEqual(display_status(drive), OVERDUE)
        edit_state(drive, LOST, '')
        self.assertFalse(drive['issued_to'])
        self.assertFalse(drive['due_date'])
        self.assertEqual(drive['history'][-1]['from'], 'Анна')
        db.save(DRIVES, [drive, dict(name='B', status=FAULTY), dict(name='C', status=RETIRED)])
        self.assertEqual(summary(Storage(self.folder).drives), (3, 0, 0, 0, 0))
        edit_state(drive, STOCK, '')
        self.assertEqual(state(drive), STOCK)

    def test_overdue_filters(self):
        drives = [dict(name='A', issued_to='Анна', due_date='01.01.2000', inventory_number='ABC'),
                  dict(name='B', issued_to='Анна'), dict(name='C', status=LOST)]
        for choice, count in [(ISSUED, 2), (OVERDUE, 1), (LOST, 1), (STOCK, 0)]:
            self.assertEqual(len(visible_rows(drives, filters=(choice, *FILTERS[1:]))), count)
        self.assertEqual(summary(drives), (3, 0, 2, 1, 1))
        self.assertEqual(visible_rows(drives, query='abc')[0][1]['status'], OVERDUE)
