"""Проверки без окон и без обращения к пользовательской базе."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from PIL import Image

import flashgive as ui
import reports
from storage import DRIVES, EMPLOYEES, Storage
from settings import encode
from database import DATABASE, connection


class FlashGiveTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.config = self.base / 'settings.json'
        self.dialogs = self.mock('flashgive.messagebox')
        self.mock('dialogs.messagebox', self.dialogs)
        self.mock('flashgive.APP_CONFIG_PATH', self.config)
        self.mock('flashgive.filedialog.askdirectory', Mock(return_value=str(self.base)))
        self.mock('flashgive.FlashGiveApp.setup_ui')
        self.mock('flashgive.FlashGiveApp.refresh_table')
        self.drive = dict(id='a', name='USB', photo='a.jpg', history=[], inventory_number='USB-0001')
        (self.base / DRIVES).write_bytes(encode([self.drive]))
        (self.base / EMPLOYEES).write_bytes(encode(['Иванов']))
        self.photo = self.base / 'photos' / 'a.jpg'
        self.photo.parent.mkdir()
        Image.new('RGB', (20, 10)).save(self.photo)
        self.app = ui.FlashGiveApp(Mock())
        self.app.status_label = Mock()
        self.app.search_var = Mock()
        self.app.filters = [Mock() for _ in range(3)]
        self.app.tree = Mock()
        self.app.tree.selection.return_value = ['a']

    def mock(self, target, *args):
        handle = patch(target, *args)
        self.addCleanup(handle.stop)
        return handle.start()

    def test_first_run_preserves_existing_files(self):
        self.assertEqual(self.app.flash_drives, [self.drive])
        self.assertEqual(self.app.employees, ['Иванов'])
        self.assertEqual((self.base / DRIVES).read_bytes(), encode([self.drive]))
        self.assertEqual((self.base / EMPLOYEES).read_bytes(), encode(['Иванов']))

    def test_upgrade_uses_configured_directory_and_theme(self):
        folder = self.base / 'version1'
        folder.mkdir()
        (folder / DRIVES).write_bytes(encode([self.drive]))
        self.config.write_bytes(encode(dict(data_directory=str(folder), theme='dark')))
        self.dialogs.reset_mock()
        app = ui.FlashGiveApp(Mock())
        self.assertEqual(app.theme, 'dark')
        self.assertTrue(app.storage.migrated)
        self.assertEqual(Path(json.loads(self.config.read_bytes())['database_file']), folder / DATABASE)
        self.assertFalse(ui.FlashGiveApp(Mock()).storage.migrated)
        self.dialogs.showinfo.assert_called_once()
        (folder / DATABASE).unlink()
        root = Mock()
        ui.FlashGiveApp(root)
        root.destroy.assert_called_once()
        self.assertFalse((folder / DATABASE).exists())

    def test_exports_after_migration(self):
        csv_file, pdf_file = self.base / 'out.csv', self.base / 'out.pdf'
        with patch('reports.filedialog.asksaveasfilename', side_effect=[csv_file, pdf_file]), \
                patch('reports.messagebox') as alerts:
            reports.export_csv(self.app.flash_drives, Mock())
            reports.export_pdf(self.app.flash_drives, Mock())
        alerts.showerror.assert_not_called()
        self.assertIn('USB', csv_file.read_text(encoding='utf-8-sig'))
        self.assertTrue(pdf_file.read_bytes().startswith(b'%PDF'))

    def test_new_photo_removed_after_delete(self):
        new = self.photo.with_name('after-upgrade.jpg')
        new.write_bytes(self.photo.read_bytes())
        self.app.change_drive(0, dict(self.drive, photo=new.name), 'saved')
        self.app.delete_flash_drive()
        self.assertFalse(new.exists())
        self.assertTrue(self.photo.exists())

    def test_cancel_setup(self):
        self.config.unlink()
        ui.filedialog.askdirectory.return_value = ''
        root = Mock()
        ui.FlashGiveApp(root)
        root.destroy.assert_called_once()
        self.assertFalse(self.config.exists())

    def test_broken_files_block_startup(self):
        (self.base / DATABASE).unlink()
        self.config.unlink()
        for name, bad in [(DRIVES, b'{'), (EMPLOYEES, b'{}'), (EMPLOYEES, b'[1]'),
                          (DRIVES, encode([self.drive, self.drive])),
                          (DRIVES, encode([dict(self.drive, photo='../x.jpg')]))]:
            with self.subTest(name=name, bad=bad):
                path = self.base / name
                original = path.read_bytes()
                path.write_bytes(bad)
                ui.filedialog.askdirectory.return_value = str(self.base)
                root = Mock()
                ui.FlashGiveApp(root)
                root.destroy.assert_called_once()
                self.assertEqual(path.read_bytes(), bad)
                path.write_bytes(original)

    def test_switch_then_save(self):
        other = self.base / 'other'
        other.mkdir()
        (other / DRIVES).write_bytes(encode([{'name': 'Legacy'}]))
        self.mock('flashgive.SettingsDialog').return_value.result = str(other)
        self.app.open_settings()
        for combo in self.app.filters:
            combo.current.assert_called_once_with(0)
        self.app.search_var.set.assert_called_once_with('')
        self.assertEqual(self.app.flash_drives[0]['name'], 'Legacy')
        self.assertIn('id', self.app.flash_drives[0])
        self.assertEqual(self.app.employees, [])
        self.assertTrue(self.app.save_records(EMPLOYEES, ['Петров']))
        self.assertEqual(Storage(self.base).employees, ['Иванов'])
        self.assertEqual(ui.FlashGiveApp(Mock()).employees, ['Петров'])

    def test_settings_failure_keeps_original_database(self):
        original = self.config.read_bytes()
        other = self.base / 'other'
        other.mkdir()
        with patch('flashgive.atomic_write', side_effect=PermissionError):
            self.assertFalse(self.app.open_database(other))
        self.assertEqual(self.config.read_bytes(), original)
        self.assertEqual(self.app.flash_drives, [self.drive])

    def test_restore_after_deletion(self):
        photo = self.photo.read_bytes()
        self.app.delete_flash_drive()
        self.assertTrue(self.photo.exists())  # Оригинал для версии 1.x
        self.assertEqual(Storage(self.base).drives, [])
        restored = self.base / 'restored'
        with ZipFile(next((self.base / 'backups').glob('*.zip'))) as archive:
            self.assertIsNone(archive.testzip())
            archive.extractall(restored)
        db = Storage(restored)
        self.assertEqual(db.drives, [self.drive])
        self.assertEqual(db.employees, ['Иванов'])
        self.assertEqual((db.photos / 'a.jpg').read_bytes(), photo)

    def test_retention(self):
        db = self.app.storage
        db.backups.mkdir()
        manual = db.backups / 'manual.zip'
        manual.touch()
        for number in range(12):
            db.save(EMPLOYEES, [str(number)])
        archives = sorted(db.backups.glob('flashgive-*.zip'))
        self.assertTrue(manual.exists())
        self.assertEqual(len(archives), 10)
        with ZipFile(archives[-1]) as z:
            z.extractall(self.base / 'snapshot')
        self.assertEqual(Storage(self.base / 'snapshot').employees, ['10'])

    def test_backup_failure_blocks_employee_change(self):
        self.mock('flashgive.EmployeesDialog').return_value.result = ['Петров']
        with patch('backups.ZipFile.write', side_effect=OSError):
            self.app.manage_employees()
        self.dialogs.showerror.assert_called_once()
        self.assertEqual(self.app.employees, ['Иванов'])
        self.assertEqual(Storage(self.base).employees, ['Иванов'])
        self.assertFalse(list(self.app.storage.backups.iterdir()))

    def test_failed_replace_rolls_back_issue_and_history(self):
        self.mock('flashgive.IssueDialog').return_value.result = ((1, 'Иванов'), '31.12.2099')
        with connection(self.base / DATABASE, write=True) as db:
            db.execute("""CREATE TRIGGER fail_event BEFORE INSERT ON history
                       BEGIN SELECT RAISE(ABORT, 'test failure'); END""")
        self.app.issue_flash_drive()
        self.dialogs.showerror.assert_called_once()
        self.app.status_label.config.assert_not_called()
        self.assertEqual(self.app.flash_drives, [self.drive])
        self.assertEqual(Storage(self.base).drives, [self.drive])
        self.assertFalse(list(self.base.glob('*.tmp')))

    def test_issue_and_return(self):
        self.mock('flashgive.IssueDialog').return_value.result = ((1, 'Иванов'), '31.12.2099')
        self.app.issue_flash_drive()
        self.assertEqual(Storage(self.base).drives[0]['issued_to'], 'Иванов')
        self.assertEqual(Storage(self.base).drives[0]['due_date'], '31.12.2099')
        self.app.return_flash_drive()
        drive = Storage(self.base).drives[0]
        self.assertEqual(drive['issued_to'], '')
        self.assertEqual(drive['due_date'], '')
        self.assertEqual(drive['history'][0]['due_date'], '31.12.2099')
        self.assertEqual([e['action'] for e in drive['history']], ['issued', 'returned'])

    def test_external_change_blocks_delete(self):
        Storage(self.base).save(EMPLOYEES, ['Другой'])
        self.app.delete_flash_drive()
        self.assertEqual(Storage(self.base).employees, ['Другой'])
        self.assertTrue(self.photo.exists())
        self.assertEqual(self.app.flash_drives, [self.drive])

    def test_failed_photo_conversion(self):
        dialog = ui.FlashDriveDialog.__new__(ui.FlashDriveDialog)
        dialog.data = self.drive
        dialog.taken = set()
        dialog.number = Mock()
        dialog.number.get.return_value = 'USB-0001'
        dialog.status = Mock()
        dialog.status.get.return_value = 'На складе'
        dialog.deadline = Mock()
        dialog.deadline.get.return_value = ''
        dialog.result = None
        dialog.dialog = Mock()
        dialog.config = self.app.config
        dialog.name_entry = dialog.price_entry = dialog.seller_entry = dialog.comment_text = Mock()
        dialog.date_entry = Mock()
        dialog.date_entry.get.return_value = '01.01.2025'
        dialog.photo_file = str(self.base / DRIVES)
        dialog.save()
        self.assertIsNone(dialog.result)
        dialog.dialog.destroy.assert_not_called()
        self.assertTrue(self.photo.exists())

    def test_failed_photo_commit(self):
        new = self.photo.with_name('new.jpg')
        new.write_bytes(self.photo.read_bytes())
        with patch('storage.update_drives', side_effect=OSError):
            self.app.change_drive(0, dict(self.drive, photo=new.name), 'saved')
        self.assertTrue(self.photo.exists())
        self.assertFalse(new.exists())
        self.assertEqual(self.app.flash_drives, [self.drive])

    def test_replace_photo_then_restore_previous_version(self):
        dialog = ui.FlashDriveDialog.__new__(ui.FlashDriveDialog)
        dialog.config = self.app.config
        old = self.photo.read_bytes()
        new = dialog.process_photo(self.photo)
        self.assertTrue(new)
        self.app.change_drive(0, dict(self.drive, photo=new), 'saved')
        self.assertTrue(self.photo.exists())  # Оригинал для версии 1.x
        self.assertTrue(self.photo.with_name(new).exists())
        with ZipFile(next(self.app.storage.backups.glob('*.zip'))) as archive:
            self.assertEqual(archive.read('photos/a.jpg'), old)
            self.assertNotIn('photos/' + new, archive.namelist())

    def test_shared_photo_survives_delete(self):
        self.app.change_drive(None, dict(self.drive, id='b', inventory_number=''), 'added')
        self.app.delete_flash_drive()
        self.assertTrue(self.photo.exists())
        self.assertEqual(Storage(self.base).drives[0]['id'], 'b')

    def test_invalid_switch_keeps_previous_config(self):
        other = self.base / 'broken'
        other.mkdir()
        (other / EMPLOYEES).write_bytes(b'{')
        original = self.config.read_bytes()
        self.assertFalse(self.app.open_database(other))
        self.assertEqual(self.config.read_bytes(), original)
        self.assertFalse((other / DRIVES).exists())
        self.assertEqual(self.app.flash_drives, [self.drive])


if __name__ == '__main__':
    unittest.main()
