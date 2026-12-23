from datetime import date
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from openpyxl import Workbook, load_workbook
from PIL import Image

from excel_io import read_excel, report_rows, write_excel
from inventory import ISSUED, OVERDUE, STOCK
from output_menu import OutputMenu
from printing import act_pdf, labels_pdf, qr_data, report_pdf, transfer_info
from storage import Storage


class OutputTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder / 'реестр.xlsx'
        self.drive = dict(name='USB & Co', inventory_number='0012', issued_to='Анна',
                          issued_date='01.01.2020', due_date='02.01.2020', comment='=1+2',
                          history=[dict(action='issued', to='Анна', date='2020-01-01')])
        self.menu = OutputMenu.__new__(OutputMenu)
        self.menu.app = Mock()
        self.menu.app.flash_drives = []

    def workbook(self, rows):
        book = Workbook()
        for row in rows:
            book.active.append(row)
        book.save(self.path)

    def test_round_trip(self):
        write_excel(self.path, [dict(self.drive, employee_id=12)])
        book = load_workbook(self.path)
        self.assertEqual(book.active['K2'].value, 12)
        self.assertEqual(book.sheetnames, ['Реестр', 'Сводка', 'По сотрудникам', 'Просрочки', 'Операции'])
        self.assertEqual(book.active['J2'].data_type, 's')
        self.assertEqual(book.active['C2'].value, OVERDUE)
        book.close()
        additions, skipped = read_excel(self.path, [])
        self.assertEqual(skipped, 0)
        self.assertNotIn('employee_id', additions[0])
        self.assertEqual(additions[0]['comment'], '=1+2')
        self.assertEqual(additions[0]['inventory_number'], '0012')
        self.assertEqual(additions[0]['status'], ISSUED)
        self.assertEqual(additions[0]['due_date'], '02.01.2020')
        self.assertEqual(read_excel(self.path, [self.drive]), ([], 1))

    def test_template(self):
        write_excel(self.path, [], template=True)
        self.assertEqual(read_excel(self.path, []), ([], 0))

    def test_import_once_and_backup(self):
        self.workbook([['Название', 'Инвентарный номер', 'Дата поступления'],
                       ['Первый', 'АБ-1', date(2024, 2, 29)], ['Повтор', 'аб-1'], ['Без номера']])
        db = Storage(self.folder)
        self.menu.app.save_records.side_effect = lambda key, rows: db.save(key, rows) or True
        with patch('output_menu.filedialog.askopenfilename', return_value=self.path), \
                patch('output_menu.messagebox') as messages:
            self.menu.import_excel()
            messages.askyesno.assert_called_once()
        self.menu.app.save_records.assert_called_once()
        self.assertEqual([d['inventory_number'] for d in db.drives], ['АБ-1', 'USB-0001'])
        self.assertEqual(db.drives[0]['arrival_date'], '29.02.2024')
        self.assertEqual(len(list(db.backups.glob('*.zip'))), 1)

    def test_invalid_row_blocks_whole_file(self):
        for row in [['Поломка', '31.02.2024'], ['=1+2'], ['Флешка', None, ISSUED]]:
            with self.subTest(row=row):
                self.workbook([['Название', 'Поступление', 'Статус'], ['Valid'], row])
                with self.assertRaisesRegex(ValueError, 'Строка 3'):
                    read_excel(self.path, [])

    def test_cancel(self):
        write_excel(self.path, [self.drive])
        with patch('output_menu.filedialog.askopenfilename', return_value=self.path), \
                patch('output_menu.messagebox') as messages:
            messages.askyesno.return_value = False
            self.menu.import_excel()
            messages.askyesno.assert_called_once()
        self.menu.app.save_records.assert_not_called()

    def test_report_contents(self):
        tables = report_rows([self.drive, dict(name='B', inventory_number='B')])
        self.assertEqual(tables['По сотрудникам'][1], ['Анна', 1, 1])
        self.assertEqual(tables['Операции'][1][5], ISSUED)
        self.assertGreater(tables['Просрочки'][1][-1], 0)
        self.assertEqual(dict(tables['Сводка'][1:])[STOCK], 1)

    def test_act_direction(self):
        self.assertEqual(transfer_info(self.drive)[:2], ('Выдача', 'Анна'))
        returned = dict(self.drive, issued_to='', history=[{'action': 'returned', 'from': 'Олег',
                        'inventory_number': 'Старый', 'date': '2021-01-01T10:01'}])
        data = transfer_info(returned)
        self.assertEqual(data[:3], ('Возврат', 'Олег', '01.01.2021'))
        self.assertEqual(data[4], 'Старый')
        with self.assertRaises(ValueError):
            transfer_info(dict(issued_to=''))

    def test_pdf_and_png(self):
        png = Image.open(BytesIO(qr_data('ИНВ-123')))
        self.assertEqual(png.format, 'PNG')
        self.assertEqual(png.width, png.height)
        act_pdf(self.folder / 'act.pdf', self.drive, 'Компания', 'Иван')
        labels_pdf(self.folder / 'labels.pdf', [self.drive] * 25)
        for key in report_rows([self.drive]):
            report_pdf(self.folder / (key + '.pdf'), [self.drive], key, 'USB & Co')
        files = list(self.folder.glob('*.pdf'))
        self.assertEqual(len(files), 6)
        for path in files:
            self.assertTrue(path.read_bytes().startswith(b'%PDF'))

    def test_filtered_export(self):
        app = self.menu.app
        app.flash_drives = [self.drive, dict(name='Не выбрана', inventory_number='Z')]
        app._sort_column, app._sort_reverse = None, False
        app.filters = [Mock(), Mock(), Mock()]
        for combo, value in zip(app.filters, [OVERDUE, 'Все сотрудники', 'Все продавцы']):
            combo.get.return_value = value
        app.search_var.get.return_value = 'usb'
        with patch('output_menu.filedialog.asksaveasfilename', return_value=str(self.path)):
            self.menu.excel()
        rows, _ = read_excel(self.path, [])
        self.assertEqual([r['inventory_number'] for r in rows], ['0012'])

    def test_send_to_printer_only_after_confirmation(self):
        path = str(self.folder / 'act.pdf')
        with patch('output_menu.filedialog.asksaveasfilename', return_value=path), \
                patch('output_menu.messagebox.askyesnocancel', side_effect=[None, True]), \
                patch('output_menu.os.startfile', create=True) as start:
            self.menu.app._get_selected_drive.return_value = (0, self.drive)
            with patch('output_menu.simpledialog.askstring', return_value=''):
                self.menu.act()
                start.assert_not_called()
                self.menu.act()
                start.assert_called_once_with(path, 'print')
