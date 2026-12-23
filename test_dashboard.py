import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import flashgive as ui
import dialogs
from dashboard import FILTERS, STOCK, ISSUED, summary, visible_rows
from storage import DRIVES, Storage


DRIVES_DATA = [
    dict(id='a', name='USB A', seller='DNS', price='1 000', arrival_date='31.12.2024'),
    dict(id='b', name='USB B', seller='Мир', issued_to='Иванов', arrival_date='01.01.2025'),
    dict(id='c', name='USB C', seller='DNS', issued_to='Иванов', price='99,50'),
]


class DashboardTests(unittest.TestCase):
    def test_totals(self):
        self.assertEqual(summary([]), (0, 0, 0, 0, 0))
        self.assertEqual(summary(DRIVES_DATA), (3, 1, 2, 1, 0))

    def test_filters(self):
        rows = visible_rows(DRIVES_DATA, ' usb ', (ISSUED, 'Иванов', 'DNS'))
        self.assertEqual([d['id'] for d, row in rows], ['c'])
        self.assertFalse(visible_rows(DRIVES_DATA, '', (STOCK, 'Иванов', FILTERS[2])))
        self.assertEqual(len(visible_rows(DRIVES_DATA)), 3)

    def test_search(self):
        for query in ('МИР', 'иванов', 'на СКЛАДЕ', '99,50', '2025'):
            with self.subTest(query=query):
                self.assertTrue(visible_rows(DRIVES_DATA, query))
        self.assertFalse(visible_rows(DRIVES_DATA, 'нет такой записи'))

    def test_sorting(self):
        for column, expected in [('arrival_date', 'cab'), ('price', 'bca'),
                                 ('status', 'bca'), ('id', 'abc')]:
            rows = visible_rows(DRIVES_DATA, column=column)
            self.assertEqual(''.join(d['id'] for d, _ in rows), expected)
        self.assertEqual([d['id'] for d in DRIVES_DATA], list('abc'))


@unittest.skipUnless(os.getenv('FLASHGIVE_TEST_UI') == '1', 'Требуется Tk')
class WidgetTests(unittest.TestCase):
    def test_bulk_workflow(self):
        with TemporaryDirectory() as folder, patch.object(ui, 'APP_CONFIG_PATH', str(Path(folder) / 'config.json')), \
                patch.object(ui.filedialog, 'askdirectory', return_value=folder), \
                patch.object(ui.FlashGiveApp, '_maximize_window'), patch.object(ui, 'messagebox') as alerts, \
                patch.object(dialogs, 'messagebox', alerts), \
                patch.object(dialogs, 'show_dialog', lambda window: window.withdraw()):
            root = ui.tk.Tk()
            root.withdraw()
            try:
                app = ui.FlashGiveApp(root)
                app.save_records(ui.EMPLOYEES, ['Анна', 'Анна'])
                app.save_records(DRIVES, [dict(name=name) for name in ('Group A', 'Group B', 'Other')])
                app.search_var.set('Group')
                app.refresh_table()
                app.select_visible()
                app._sort_by('name')
                self.assertEqual(len(app.tree.selection()), 2)
                self.assertTrue(app.actions[0].instate(['disabled']))
                self.assertTrue(app.actions[1].instate(['!disabled']))
                issue = dialogs.IssueDialog(root, app.storage.people, count=2)
                issue.employee_combo.current(1)
                issue.save()
                with patch.object(ui, 'IssueDialog', return_value=issue):
                    app.issue_flash_drive()
                self.assertEqual([d.get('employee_id') for d in app.flash_drives], [2, 2, None])
                app.reset_filters()
                app.select_visible()
                app.update_actions()
                self.assertTrue(app.actions[1].instate(['disabled']))
                self.assertTrue(app.actions[2].instate(['disabled']))
                app.filters[0].set(ISSUED)
                app.refresh_table()
                self.assertEqual(len(app.tree.selection()), 2)
                app.return_flash_drive()
                self.assertFalse(app.tree.get_children())
                app.reset_filters()
                journal = dialogs.HistoryDialog(root, app.flash_drives)
                self.assertEqual(len(journal.table.get_children()), 4)
                journal.query.set('ID 1')
                self.assertFalse(journal.table.get_children())
                journal.query.set('возврат')
                self.assertEqual(len(journal.table.get_children()), 2)
                journal.dialog.destroy()
                alerts.showerror.assert_not_called()
            finally:
                root.update_idletasks()
                root.destroy()

    def test_inventory_workflow(self):
        with TemporaryDirectory() as folder, patch.object(ui, 'APP_CONFIG_PATH', str(Path(folder) / 'config.json')), \
                patch.object(ui.filedialog, 'askdirectory', return_value=folder), \
                patch.object(ui.FlashGiveApp, '_maximize_window'), patch.object(ui, 'messagebox') as alerts, \
                patch.object(dialogs, 'messagebox', alerts), \
                patch.object(dialogs, 'show_dialog', lambda window: window.withdraw()):
            root = ui.tk.Tk()
            root.withdraw()
            try:
                app = ui.FlashGiveApp(root)
                form = dialogs.FlashDriveDialog(root, 'USB', app.config, [])
                form.name_entry.insert(0, 'Test')
                form.number.set('ИНВ-42')
                form.save()
                app.change_drive(None, form.result, 'ok')
                key = app.flash_drives[0]['id']
                app.tree.selection_set(key)
                self.assertEqual(app.tree.set(key, 'inventory_number'), 'ИНВ-42')
                app.save_records(ui.EMPLOYEES, ['Анна'])
                issue = dialogs.IssueDialog(root, app.storage.people)
                issue.deadline.set('31.12.2099')
                issue.save()
                with patch.object(ui, 'IssueDialog', return_value=issue):
                    app.issue_flash_drive()
                self.assertEqual(app.tree.set(key, 'due_date'), '31.12.2099')
                edit = dialogs.FlashDriveDialog(root, 'USB', app.config, [], app.flash_drives[0])
                edit.deadline.set('30.12.2099')
                edit.save()
                app.change_drive(0, edit.result, 'ok')
                self.assertEqual(app.tree.set(key, 'due_date'), '30.12.2099')
                app.return_flash_drive()
                drive = Storage(folder).drives[0]
                self.assertEqual(drive['status'], STOCK)
                self.assertFalse(drive['due_date'])
                self.assertEqual([e['action'] for e in drive['history']], ['issued', 'deadline', 'returned'])
                alerts.showerror.assert_not_called()
                alerts.showwarning.assert_not_called()
            finally:
                root.update_idletasks()
                root.destroy()

    def test_dashboard(self):
        with TemporaryDirectory() as folder, patch.object(ui, 'APP_CONFIG_PATH', str(Path(folder) / 'config.json')), \
                patch.object(ui.filedialog, 'askdirectory', return_value=folder), \
                patch.object(ui.FlashGiveApp, '_maximize_window'), patch.object(ui, 'messagebox') as alerts:
            db = Storage(folder)
            db.save(DRIVES, [*DRIVES_DATA[:2], dict(DRIVES_DATA[2], due_date='01.01.2001')])
            root = ui.tk.Tk()
            root.withdraw()
            try:
                app = ui.FlashGiveApp(root)
                root.update_idletasks()
                self.assertEqual(app.tree.get_children(), ('a', 'b', 'c'))
                app.filters[0].current(2)
                app.filters[2].set('DNS')
                app.refresh_table()
                self.assertEqual(app.tree.get_children(), ('c',))
                self.assertEqual([int(s.cget('text')) for s in app.stats], [3, 1, 2, 1, 1])
                self.assertTrue(app.tree.tag_has('overdue', 'c'))
                self.assertEqual(app.tree.set('c', 'status'), 'Просрочена')
                light_color = app.tree.tag_configure('overdue', 'background')
                app.tree.selection_set('c')
                app.update_actions()
                self.assertTrue(app.actions[1].instate(['disabled']))
                self.assertTrue(app.actions[2].instate(['!disabled']))
                app.toggle_theme()
                self.assertNotEqual(app.tree.tag_configure('overdue', 'background'), light_color)
                self.assertEqual(app.theme, 'dark')
                self.assertEqual(app.tree.selection(), ('c',))
                self.assertEqual(ui.tk.Text(root).cget('background'), '#192333')
                def check_dialog(window):
                    window.withdraw()
                    window.update_idletasks()
                    self.assertGreater(window.winfo_reqwidth(), 100)
                    self.assertEqual(ui.ttk.Style(window).lookup('TLabel', 'foreground'), '#edf3fc')
                    window.destroy()

                with patch.object(dialogs, 'show_dialog', check_dialog):
                    ui.FlashDriveDialog(root, 'USB', app.config, [], app.flash_drives[0])
                    ui.FlashDriveDialog(root, 'USB', app.config, [], app.flash_drives[2])
                    ui.DetailsDialog(root, app.flash_drives[0], app.config)
                    ui.EmployeesDialog(root, {1:'Иванов'})
                    ui.IssueDialog(root, {1:'Иванов'})
                    ui.SettingsDialog(root, app.config)
                app.search_var.set('missing')
                app.refresh_table()
                self.assertFalse(app.tree.get_children())
                app.reset_filters()
                app.filters[0].set('Просрочена')
                app.refresh_table()
                self.assertEqual(app.tree.get_children(), ('c',))
                app.reset_filters()
                self.assertEqual(len(app.tree.get_children()), 3)
                app._sort_by('arrival_date')
                self.assertEqual(app.tree.get_children(), ('c', 'a', 'b'))
                app.main_frame.destroy()
                restarted = ui.FlashGiveApp(root)
                self.assertEqual(restarted.theme, 'dark')
                restarted.toggle_theme()
                self.assertEqual(restarted.theme, 'light')
                alerts.showerror.assert_not_called()
            finally:
                root.update_idletasks()
                root.destroy()


if __name__ == '__main__':
    unittest.main()
