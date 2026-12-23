"""Команды обмена и печати для главного окна."""

import os
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

from dashboard import FILTERS, visible_rows
from excel_io import read_excel, write_excel
from printing import act_pdf, labels_pdf, qr_data, report_pdf, transfer_info
from settings import atomic_write
from storage import DRIVES


class OutputMenu:
    def __init__(self, app, bar, files):
        self.app = app
        files.add_command(label='Импорт из Excel…', command=self.import_excel)
        files.add_command(label='Сохранить шаблон Excel…', command=lambda: self.excel(template=True))
        files.add_command(label='Весь реестр и отчёты в Excel…', command=lambda: self.excel(all_rows=True))
        files.add_separator()
        docs = tk.Menu(bar, tearoff=False)
        bar.add_cascade(label='Документы и QR', menu=docs)
        docs.add_command(label='Акт приёма-передачи…', command=self.act)
        docs.add_command(label='QR выбранной флешки в PNG…', command=self.qr)
        docs.add_command(label='Лист QR-этикеток по фильтрам…', command=self.labels)
        reports = tk.Menu(bar, tearoff=False)
        bar.add_cascade(label='Отчёты', menu=reports)
        reports.add_command(label='Выборка и отчёты в Excel…', command=self.excel)
        reports.add_separator()
        for title in ('Сводка', 'По сотрудникам', 'Просрочки', 'Операции'):
            reports.add_command(label=title + ' по фильтрам (PDF)…', command=lambda key=title: self.report(key))

    def selection(self):
        _, drive = self.app._get_selected_drive()
        if not drive:
            messagebox.showwarning('FlashGive', 'Выберите флешку в таблице')
        return drive

    def scope(self):
        app = self.app
        filters = [combo.get() for combo in app.filters]
        query = app.search_var.get().strip()
        rows = visible_rows(app.flash_drives, query, filters, app._sort_column, app._sort_reverse)
        parts = [v for v, default in zip(filters, FILTERS) if v != default]
        if query:
            parts.append(f'Поиск «{query}»')
        return [drive for drive, row in rows], ', '.join(parts) or 'Весь реестр'

    def save(self, title, extension, writer, printable=False):
        path = filedialog.asksaveasfilename(title=title, initialfile=title + extension,
                                            defaultextension=extension, filetypes=[(extension[1:].upper(), '*'+extension)])
        if not path:
            return
        try:
            if Path(path).suffix.lower() != extension:
                raise ValueError(f'Укажите расширение {extension}')
            writer(path)
        except Exception as exc:
            messagebox.showerror(title, f'Не удалось сохранить файл.\n{exc}')
            return
        self.app.status_label.configure(text=f'Сохранено — {path}')
        if printable:
            choice = messagebox.askyesnocancel(title, f'PDF сохранён в {path}\n\n'
                'Да — печать на принтере по умолчанию.\nНет — открыть PDF для просмотра.\n'
                'Отмена — оставить файл без открытия.')
            if choice is not None:
                try:
                    os.startfile(os.path.normpath(path), 'print' if choice else 'open')
                except (AttributeError, OSError) as exc:
                    messagebox.showwarning(title, f'Откройте PDF вручную и нажмите Ctrl+P.\n{path}\n{exc}')

    def act(self):
        drive = self.selection()
        if not drive:
            return
        try:
            kind, employee, when, *_ = transfer_info(drive)
        except ValueError as exc:
            messagebox.showwarning('Акт', str(exc))
            return
        org = simpledialog.askstring('Акт приёма-передачи',
            f"{kind} • {employee or '—'} • {when or 'без даты'}\nОрганизация (можно оставить пустым)",
            parent=self.app.root)
        if org is None:
            return
        officer = simpledialog.askstring('Акт приёма-передачи', 'ФИО ответственного за склад (необязательно)',
                                         parent=self.app.root)
        if officer is not None:
            self.save('Акт — ' + kind, '.pdf', lambda path: act_pdf(path, drive, org, officer), True)

    def qr(self):
        drive = self.selection()
        if drive:
            self.save('QR FlashGive', '.png', lambda p: atomic_write(p, qr_data(drive['inventory_number'])))

    def labels(self):
        drives, _ = self.scope()
        if not drives:
            messagebox.showwarning('Этикетки', 'Нет флешек для печати')
            return
        self.save('QR-этикетки', '.pdf', lambda p: labels_pdf(p, drives), True)

    def report(self, title):
        drives, scope = self.scope()
        self.save(title, '.pdf', lambda p: report_pdf(p, drives, title, scope), True)

    def excel(self, template=False, all_rows=False):
        drives = [] if template else self.app.flash_drives if all_rows else self.scope()[0]
        self.save('Шаблон FlashGive' if template else 'Реестр FlashGive', '.xlsx',
                  lambda p: write_excel(p, drives, template))

    def import_excel(self):
        path = filedialog.askopenfilename(title='Импорт Excel', filetypes=[('Excel', '*.xlsx')])
        if not path:
            return
        app = self.app
        try:
            additions, skipped = read_excel(path, app.flash_drives)
        except Exception as exc:
            messagebox.showerror('Импорт Excel', f'Ничего не добавлено.\n{exc}')
            return
        if not additions:
            messagebox.showinfo('Импорт Excel', f'Новых записей нет. Пропущено совпадений — {skipped}.')
            return
        auto = sum(not d['inventory_number'] for d in additions)
        if not messagebox.askyesno('Импорт Excel',
                f'Добавить флешек — {len(additions)}?\nИз них без номера — {auto}. Им назначатся новые номера.\n'
                f'Пропущено совпадений — {skipped}.\nСуществующие карточки и справочник сотрудников сохранятся.'):
            return
        if app.save_records(DRIVES, [*app.flash_drives, *additions]):
            app.reset_filters()
            app.status_label.configure(text=f'Добавлено из Excel — {len(additions)}. Пропущено — {skipped}.')
