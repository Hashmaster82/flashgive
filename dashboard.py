"""Представление реестра FlashGive. Сортировка не меняет порядок записей на диске."""

from datetime import datetime
from tkinter import ttk


from operations import holder, UNLINKED
from inventory import STOCK, ISSUED, OVERDUE, display_status, state

FILTERS = ('Все статусы', 'Все сотрудники', 'Все продавцы')
COLUMNS = (
    ('inventory_number', 'Инв. номер', 124), ('name', 'Название', 156), ('status', 'Статус', 134),
    ('due_date', 'Вернуть до', 125),
    ('issued_to', 'Кому выдана', 164), ('issued_date', 'Дата выдачи', 122),
    ('arrival_date', 'Поступление', 126), ('price', 'Цена', 86),
    ('seller', 'Продавец', 126), ('comment', 'Комментарий', 184),
)


def summary(drives):
    issued = [holder(d) for d in drives if d.get('issued_to')]
    return (len(drives), sum(state(d) == STOCK for d in drives), len(issued), len(set(issued)),
            sum(display_status(d) == OVERDUE for d in drives))


def sort_value(column, value):
    if column in ('arrival_date', 'issued_date', 'due_date'):
        for fmt in ('%d.%m.%Y', '%Y-%m-%d', '%d/%m/%Y'):
            try:
                return datetime.strptime(str(value), fmt)
            except ValueError:
                continue
        return datetime.min
    if column == 'price':
        try:
            return float(str(value).replace(',', '.').replace(' ', ''))
        except ValueError:
            return 0
    return value if column == 'id' else str(value).casefold()


def visible_rows(drives, query='', filters=FILTERS, column=None, reverse=False):
    query = query.strip().casefold()
    rows = []
    for number, drive in enumerate(drives, 1):
        status = display_status(drive)
        employee = holder(drive)
        if filters[1] == UNLINKED and employee and not drive.get('employee_id'):
            employee = UNLINKED
        fields = (state(drive) if filters[0] == ISSUED else status, employee, drive.get('seller'))
        if any(choice != default and choice != actual
               for choice, default, actual in zip(filters, FILTERS, fields)):
            continue
        row = {key: drive.get(key, '') for key, _, _ in COLUMNS}
        row.update(id=number, status=status, issued_to=holder(drive))
        if query and query not in ' '.join(map(str, row.values())).casefold():
            continue
        rows.append((drive, row))
    if column:
        rows.sort(key=lambda pair: sort_value(column, pair[1][column]), reverse=reverse)
    return rows


def apply_theme(root, tree, theme):
    dark = theme == 'dark'
    if dark:
        bg, panel, alt, edge = '#101722', '#192333', '#202d40', '#36475e'
        text, muted, blue, green, violet = '#edf3fc', '#acbdd3', '#88baff', '#56dbb3', '#c4a9ff'
        hover, selection = '#2a3b52', '#294e82'
    else:
        bg, panel, alt, edge = '#f2f5fa', '#ffffff', '#f7f9fd', '#d7e0ed'
        text, muted, blue, green, violet = '#192943', '#52647c', '#205ac6', '#00775a', '#7046bb'
        hover, selection = '#e7effc', '#d4e5ff'
    style = ttk.Style(root)
    if style.theme_use() != 'clam':
        style.theme_use('clam')
    root.configure(background=bg)
    font = ('Segoe UI', 10)
    style.configure('.', background=bg, foreground=text, font=font, bordercolor=edge,
                    lightcolor=edge, darkcolor=edge, troughcolor=bg, arrowcolor=text,
                    selectbackground=selection, selectforeground=text)
    style.configure('Muted.TLabel', foreground=muted)
    style.configure('Title.TLabel', font=('Segoe UI', 17, 'bold'))
    style.configure('Card.TFrame', background=panel)
    style.configure('Card.TLabel', background=panel, foreground=muted)
    for i, color in enumerate((blue, green, violet, text, '#ff9c9c' if dark else '#bb2338')):
        style.configure(f'Stat{i}.TLabel', background=panel, foreground=color,
                        font=('Segoe UI', 19, 'bold'))
    style.configure('TButton', background=panel, padding=(8, 4), width=0,
                    lightcolor=panel, darkcolor=panel)
    style.map('TButton', background=[('pressed', selection), ('active', hover)],
              foreground=[('disabled', muted)], bordercolor=[('focus', blue)])
    style.configure('Primary.TButton', background='#245ed2', foreground='white',
                    bordercolor='#245ed2', lightcolor='#245ed2', darkcolor='#245ed2')
    style.map('Primary.TButton', background=[('pressed', '#153e9e'), ('active', '#194fb8')])
    for name in ('TEntry', 'TCombobox'):
        style.configure(name, fieldbackground=panel, background=panel, insertcolor=text,
                        padding=5, lightcolor=panel, darkcolor=panel)
        style.map(name, fieldbackground=[('readonly', panel)], foreground=[('readonly', text)],
                  background=[('active', hover)], bordercolor=[('focus', blue)])
    for widget in ('Listbox', 'Text', 'Entry', 'Menu'):
        for option, value in dict(background=panel, foreground=text, insertBackground=text,
                                  selectBackground=selection, selectForeground=text,
                                  activeBackground=hover, activeForeground=text,
                                  highlightBackground=edge).items():
            root.option_add(f'*{widget}*{option}', value)
    style.configure('Treeview', background=panel, fieldbackground=panel, foreground=text,
                    rowheight=max(33, round(root.winfo_fpixels('24p'))), borderwidth=0)
    style.map('Treeview', background=[('selected', selection)], foreground=[('selected', text)])
    style.configure('Treeview.Heading', background=hover, foreground=text, padding=(4, 8),
                    font=('Segoe UI', 9, 'bold'), relief='flat', lightcolor=hover, darkcolor=hover)
    style.map('Treeview.Heading', background=[('active', selection)])
    for name in ('Vertical.TScrollbar', 'Horizontal.TScrollbar'):
        style.configure(name, background=edge, troughcolor=bg, arrowcolor=muted)
        style.map(name, background=[('active', muted)])
    tree.tag_configure('even', background=panel)
    tree.tag_configure('odd', background=alt)
    tree.tag_configure('overdue', background='#572635' if dark else '#ffe2e5',
                       foreground='#ffd1d6' if dark else '#96152a')
    return panel, text, selection
