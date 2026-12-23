import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from database import DATABASE, SCHEMA, VERSION, add_inventory_columns, connection
from dashboard import summary, visible_rows, FILTERS
from excel_io import report_rows
from inventory import LOST, edit_state
from operations import UNLINKED, history_rows, holder, link_holder, transfer
from storage import Storage, DRIVES, EMPLOYEES


class OperationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.db = Storage(self.folder)
        self.db.save(EMPLOYEES, ['Анна', 'Анна', 'Максим'])
        self.db.save(DRIVES, [dict(id=k, name=k) for k in 'abc'])

    def move(self, keys, employee=None):
        self.db.save(DRIVES, transfer(self.db.drives, keys, employee))

    def test_group_one_backup(self):
        before = len(list(self.db.backups.glob('*.zip')))
        self.move('ab', (2, 'Анна'))
        self.assertEqual(len(list(self.db.backups.glob('*.zip'))), before + 1)
        self.move('c', (1, 'Анна'))
        self.assertEqual(summary(self.db.drives), (3, 0, 3, 2, 0))
        self.assertEqual(len(report_rows(self.db.drives)['По сотрудникам']), 3)
        selected = visible_rows(self.db.drives, filters=(FILTERS[0], 'Анна · ID 2', FILTERS[2]))
        self.assertEqual(len(selected), 2)
        self.move('abc')
        drives = Storage(self.folder).drives
        self.assertEqual([d['history'][-1]['employee_id'] for d in drives], [2, 2, 1])
        self.assertTrue(all('employee_id' not in d for d in drives))

    def test_second_failure_rolls_back_all(self):
        with connection(self.db.path, write=True) as db:
            db.execute("""CREATE TRIGGER fail_second BEFORE INSERT ON history WHEN NEW.drive_id='b'
                          BEGIN SELECT RAISE(ABORT, 'second'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.move('ab', (1, 'Анна'))
        self.assertFalse(history_rows(Storage(self.folder).drives))
        self.assertEqual(summary(self.db.drives), (3, 3, 0, 0, 0))

    def test_reject_mixed_and_stale_selection(self):
        self.move('a', (1, 'Анна'))
        for who in [None, (1, 'Анна')]:
            with self.assertRaises(ValueError):
                self.move('abc', who)
        with self.assertRaises(ValueError):
            self.move('ax')
        self.assertEqual(len(history_rows(self.db.drives)), 1)

    def test_rename_and_retire(self):
        self.move('a', (2, 'Анна'))
        self.db.save(EMPLOYEES, [(2, 'Анна С.'), (3, 'Максим'), (None, 'Катя')])
        db = Storage(self.folder)
        self.assertEqual(db.people, {2: 'Анна С.', 3: 'Максим', 4: 'Катя'})
        self.assertEqual(holder(db.drives[0]), 'Анна С. · ID 2')
        self.assertEqual(db.drives[0]['history'][0]['to'], 'Анна')
        with self.assertRaises(ValueError):
            db.save(EMPLOYEES, [(3, 'Максим')])
        self.move('a')
        self.db.save(EMPLOYEES, [])
        self.db.save(EMPLOYEES, [(None, 'Иван')])
        self.assertEqual(self.db.people, {5: 'Иван'})
        self.assertEqual(self.db.drives[0]['history'][1]['employee_id'], 2)

    def test_archive_and_full_history(self):
        for _ in range(4):
            self.move('a', (3, 'Максим'))
            self.move('a')
        self.assertEqual(len(history_rows(self.db.drives)), 8)
        self.db.save(DRIVES, self.db.drives[1:])
        self.assertEqual(len(history_rows(Storage(self.folder).archived_history())), 8)

    def test_lost_ends_assignment(self):
        self.move('a', (3, 'Максим'))
        drive = dict(self.db.drives[0])
        edit_state(drive, LOST, '')
        self.db.save(DRIVES, [drive, *self.db.drives[1:]])
        self.assertNotIn('employee_id', drive)
        self.assertEqual(drive['history'][-1]['employee_id'], 3)

    def test_upgrade_22_and_manual_resolution(self):
        folder = self.folder / 'old'
        folder.mkdir()
        path = folder / DATABASE
        path.touch()
        with connection(path, write=True) as sql:
            sql.executescript(SCHEMA)
            add_inventory_columns(sql)
            sql.executemany('INSERT INTO employees VALUES (?,?)', [(4,'Ян'), (6,'Ян'), (9,'Лев')])
            sql.execute("""INSERT INTO flash_drives (id,name,position,has_history,extra,inventory_number,issued_to)
                           VALUES ('a','A',0,1,'{}','X','Ян'), ('b','B',1,0,'{}','Y','Лев')""")
            sql.execute("""INSERT INTO history (drive_id,position,action,date,recipient,extra)
                           VALUES ('a',0,'issued','2024-01-01','Ян','{}')""")
        with patch('storage.backup', side_effect=OSError):
            with self.assertRaises(OSError):
                Storage(folder)
        with connection(path) as sql:
            self.assertEqual(sql.execute('PRAGMA user_version').fetchone()[0], 2)
        db = Storage(folder)
        self.assertNotIn('employee_id', db.drives[0])
        self.assertNotIn('employee_id', db.drives[0]['history'][0])
        self.assertEqual(db.drives[1]['employee_id'], 9)
        selected = visible_rows(db.drives, filters=(FILTERS[0], UNLINKED, FILTERS[2]))
        self.assertEqual([d['id'] for d, _ in selected], ['a'])
        db.save(DRIVES, [link_holder(db.drives[0], (6, 'Ян')), db.drives[1]])
        self.assertEqual(Storage(folder).drives[0]['employee_id'], 6)
        with connection(path) as sql:
            self.assertIsNone(sql.execute('PRAGMA foreign_key_check').fetchone())
            self.assertEqual(sql.execute('PRAGMA user_version').fetchone()[0], VERSION)
