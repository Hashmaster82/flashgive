"""Обмен реестром XLSX и сводные отчёты по выбранным карточкам."""

from collections import Counter, defaultdict
from datetime import date, datetime
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from inventory import (DATE_FORMAT, ISSUED, OVERDUE, STATES, STOCK, display_status,
                       due_date, state)
from settings import atomic_write
from operations import holder, history_rows


COLUMNS = {
    'inventory_number': 'Инв. номер', 'name': 'Название', 'status': 'Статус',
    'issued_to': 'Кому выдана', 'issued_date': 'Дата выдачи', 'due_date': 'Вернуть до',
    'arrival_date': 'Поступление', 'price': 'Цена', 'seller': 'Продавец', 'comment': 'Комментарий'
}


def report_rows(drives):
    totals = Counter(state(d) for d in drives)
    people = defaultdict(lambda: [0, 0])
    late = []
    today = date.today()
    for d in drives:
        number = d['inventory_number']
        if d.get('issued_to'):
            counts = people[holder(d)]
            counts[0] += 1
            if display_status(d, today) == OVERDUE:
                counts[1] += 1
                days = (today - datetime.strptime(d['due_date'], DATE_FORMAT).date()).days
                late.append([number, d['name'], holder(d), d['due_date'], days])
    return {
        'Сводка': [['Показатель', 'Количество'], ['Всего', len(drives)],
                   *[[key, totals[key]] for key in STATES], ['Из выданных просрочено', len(late)]],
        'По сотрудникам': [['Получатель', 'Выдано', 'Просрочено'],
                           *[[key, *people[key]] for key in sorted(people, key=str.casefold)]],
        'Просрочки': [['Инв. номер', 'Название', 'Получатель', 'Вернуть до', 'Дней просрочки'],
                      *sorted(late, key=lambda row: -row[-1])],
        'Операции': [['Дата и время', 'Инв. номер', 'Название', 'Операция', 'Сотрудник', 'Изменение', 'Вернуть до'],
                     *history_rows(drives)]
    }


def parse_date(value):
    if isinstance(value, date):
        return value.strftime(DATE_FORMAT)
    if value is None or value == '':
        return ''
    for fmt in (DATE_FORMAT, '%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(str(value).strip(), fmt).strftime(DATE_FORMAT)
        except ValueError:
            continue
    raise ValueError(f'Некорректная дата «{value}»')


def write_excel(path, drives, template=False):
    book = Workbook()
    book.remove(book.active)
    # ID локален для реестра. При импорте из другой базы его нельзя считать доверенным.
    registry = [list(COLUMNS.values()) + ([] if template else ['ID сотрудника'])]
    for drive in drives:
        record = dict(drive, status=display_status(drive))
        for key in ('issued_date', 'arrival_date', 'due_date'):
            if record.get(key):
                try:
                    record[key] = datetime.strptime(parse_date(record[key]), DATE_FORMAT).date()
                except ValueError:
                    pass
        registry.append([record.get(key, '') for key in COLUMNS] + [drive.get('employee_id', '')])
    sheets = {'Реестр': registry}
    if not template:
        sheets.update(report_rows(drives))
    for title, rows in sheets.items():
        sheet = book.create_sheet(title)
        sheet.freeze_panes = 'A2'
        if title == 'Реестр':
            sheet.column_dimensions['A'].number_format = '@'
            choices = ','.join((*STATES, OVERDUE))
            status_list = DataValidation(type='list', formula1=f'"{choices}"', allow_blank=True)
            status_list.showErrorMessage = True
            status_list.error = 'Выберите статус из списка'
            sheet.add_data_validation(status_list)
            status_list.add('C2:C1048576')
            for col in 'EFG':
                sheet.column_dimensions[col].number_format = 'dd.mm.yyyy'
        sheet.sheet_view.showGridLines = False
        sheet.row_dimensions[1].height = 26
        for i, row in enumerate(rows, 1):
            warning = i > 1 and (title == 'Просрочки' or (title == 'Реестр' and row[2] == OVERDUE))
            color = '19375D' if i == 1 else 'FFE1E3' if warning else ('EDF4FC' if i % 2 == 0 else 'FFFFFF')
            for j, value in enumerate(row, 1):
                cell = sheet.cell(i, j, value)
                if isinstance(value, str):
                    cell.data_type = 's'
                elif isinstance(value, date):
                    cell.number_format = 'dd.mm.yyyy hh:mm' if isinstance(value, datetime) else 'dd.mm.yyyy'
                cell.fill = PatternFill('solid', fgColor=color)
                cell.font = Font(name='Calibri', size=11, bold=i == 1,
                                 color='FFFFFF' if i == 1 else 'A31E32' if warning else '172A43')
                cell.alignment = Alignment(vertical='center', wrap_text=True)
        for j, values in enumerate(zip(*rows), 1):
            sheet.column_dimensions[get_column_letter(j)].width = min(52, max(20, max(len(str(v)) for v in values) + 5))
        sheet.auto_filter.ref = sheet.dimensions
        sheet.print_title_rows = '1:1'
        sheet.page_setup.orientation = 'landscape'
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.fitToHeight = 0
        sheet.page_setup.fitToWidth = 1
    data = BytesIO()
    book.save(data)
    atomic_write(path, data.getvalue())


def read_excel(path, existing):
    book = load_workbook(path, read_only=True, keep_links=False)
    try:
        sheet = book['Реестр'] if 'Реестр' in book.sheetnames else book.worksheets[0]
        rows = sheet.iter_rows()
        aliases = {label.casefold(): key for key, label in COLUMNS.items()}
        aliases.update({key: key for key in COLUMNS})
        aliases.update({'инвентарный номер': 'inventory_number', 'дата поступления': 'arrival_date',
                        'срок возврата': 'due_date', 'сотрудник': 'issued_to'})
        keys = [aliases.get(str(c.value).strip().casefold()) for c in next(rows, ())]
        known = [k for k in keys if k]
        if 'name' not in known or len(set(known)) != len(known):
            raise ValueError('Нужна колонка «Название». Заголовки не должны повторяться.')
        seen = {d['inventory_number'].casefold() for d in existing}
        additions, skipped = [], 0
        for line, cells in enumerate(rows, 2):
            record = {}
            for key, cell in zip(keys, cells):
                if key is None or cell.value is None:
                    continue
                if cell.data_type in ('e', 'f'):
                    raise ValueError(f'Строка {line} — замените формулы и ошибки значениями')
                value = cell.value
                record[key] = value.strip() if isinstance(value, str) else value
            if not any(v != '' for v in record.values()):
                continue
            try:
                number = str(record.get('inventory_number', ''))
                if 'price' in record and not isinstance(record['price'], (str, int, float)):
                    raise ValueError('Проверьте цену')
                if number and number.casefold() in seen:
                    skipped += 1
                    continue
                record['inventory_number'] = number
                if not record.get('name'):
                    raise ValueError('Нет названия')
                for key in ('name', 'seller', 'issued_to', 'comment'):
                    record[key] = str(record.get(key, ''))
                for key in ('arrival_date', 'issued_date', 'due_date'):
                    record[key] = parse_date(record.get(key))
                status = record.get('status') or (ISSUED if record['issued_to'] else STOCK)
                if status == OVERDUE:
                    if not record['due_date']:
                        raise ValueError('Для просрочки нужна дата возврата')
                    status = ISSUED
                if status not in STATES or (status == ISSUED) != bool(record['issued_to']):
                    raise ValueError('Проверьте статус и получателя')
                if status != ISSUED and (record['issued_date'] or record['due_date']):
                    raise ValueError('Даты выдачи и возврата допустимы только для выданных флешек')
                record['status'] = status
                due_date(record['due_date'], record['issued_date'])
                additions.append(record)
                seen.add(number.casefold())
            except ValueError as exc:
                raise ValueError(f'Строка {line} — {exc}') from exc
        return additions, skipped
    finally:
        book.close()
