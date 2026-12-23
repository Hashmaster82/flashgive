#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FlashGive - Программа учёта USB флешек в организации
Автор: Matrix Agent
Версия 2.3 с локальной базой SQLite
"""

import json
import os
import platform
import sqlite3
import tkinter as tk
from datetime import date
from tkinter import ttk, filedialog, messagebox

import reports
from operations import UNLINKED, holder, person_label, transfer, link_holder
from output_menu import OutputMenu
from dialogs import FlashDriveDialog, EmployeesDialog, SettingsDialog, IssueDialog, DetailsDialog, HistoryDialog
from inventory import ISSUED, STOCK, STATES, OVERDUE, state
from dashboard import COLUMNS, FILTERS, apply_theme, summary, visible_rows
from settings import atomic_write, encode
from storage import Storage, DRIVES, EMPLOYEES


# Путь к файлу конфигурации приложения
APP_CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".flashgive_config.json")


class FlashGiveApp:
    """Главный класс приложения FlashGive"""

    def __init__(self, root):
        self.root = root
        self.root.title("FlashGive 2.3 - Учёт USB флешек")
        self._maximize_window()

        # Данные
        self.theme = "light"
        self.database_configured = False
        self.config = {}
        self.flash_drives = []
        self.employees = []
        self._search_after_id = None  # Для дебаунса поиска
        self._sort_reverse = False
        self._sort_column = None

        # Загрузка конфигурации или первичная настройка
        directory = self.load_app_config()
        first_run = not directory
        if first_run:
            directory = filedialog.askdirectory(title="Откройте папку базы FlashGive или выберите пустую папку")
        if not directory or not self.open_database(directory, remember=first_run):
            self.root.destroy()
            return

        # Создание интерфейса
        self.setup_ui()
        self.refresh_table()
        self._today = date.today()
        self.root.after(60000, self.check_day)

    def check_day(self):
        if self._today != date.today():
            self._today = date.today()
            self.refresh_table()
        self.root.after(60000, self.check_day)

    def _maximize_window(self):
        """Кроссплатформенная максимизация окна"""
        system = platform.system()
        try:
            if system == 'Windows':
                self.root.state('zoomed')
            elif system == 'Darwin':
                self.root.attributes('-zoomed', True)
            else:  # Linux
                self.root.attributes('-zoomed', True)
        except:
            self.root.geometry("1200x700")

    def load_app_config(self):
        try:
            with open(APP_CONFIG_PATH, encoding='utf-8') as f:
                settings = json.load(f)
                directory = settings['data_directory']
                if settings.get('theme') == 'dark':
                    self.theme = 'dark'
            if isinstance(directory, str) and os.path.isdir(directory):
                self.database_configured = bool(settings.get("database_file"))
                return directory
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showwarning("Настройки", f"Не удалось прочитать настройки — {exc}")

    def open_database(self, directory, remember=True):
        try:
            storage = Storage(directory, require_existing=not remember and self.database_configured)
            if remember or not self.database_configured:
                atomic_write(APP_CONFIG_PATH, encode(dict(storage.config, theme=self.theme)))
        except (OSError, ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Ошибка открытия базы",
                                 f"{directory}\n{exc}\nПроверьте файлы или восстановите копию из backups.")
            return False
        self.storage = storage
        self.config = storage.config
        self.flash_drives = storage.drives
        self.employees = storage.employees
        self.database_configured = True
        if storage.migrated:
            messagebox.showinfo("Переход на SQLite",
                                f"Флешек — {len(storage.drives)}, сотрудников — {len(storage.employees)}.\n"
                                f"База сохранена в {storage.path}\nИсходные JSON сохранены без изменений.")
        return True

    def save_records(self, name, records):
        try:
            self.storage.save(name, records)
        except Exception as exc:
            messagebox.showerror("Ошибка", f"Изменения не сохранены. Проверьте базу и папку backups.\n{exc}")
            return False
        self.flash_drives = self.storage.drives
        self.employees = self.storage.employees
        return True

    def remove_unused_photo(self, photo):
        if not photo or os.path.normcase(photo) in self.storage.original_photos:
            return
        if any(os.path.normcase(d.get('photo', '')) == os.path.normcase(photo)
               for d in self.flash_drives):
            return
        try:
            (self.storage.photos / photo).unlink()
        except FileNotFoundError:
            pass
        except OSError as exc:
            messagebox.showwarning("Фотография", f"Не удалось удалить файл — {exc}")

    def change_drive(self, index, replacement, message):
        records = self.flash_drives.copy()
        old = records[index] if index is not None else {}
        if index is None:
            records.append(replacement)
        elif replacement is None:
            del records[index]
        else:
            records[index] = replacement
        if not self.save_records(DRIVES, records):
            if replacement:
                self.remove_unused_photo(replacement.get('photo'))
            return
        self.remove_unused_photo(old.get('photo'))
        self.refresh_table()
        self.status_label.config(text=message)

    def setup_ui(self):
        """Создание интерфейса"""
        # Главное меню
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        # Меню "Файл"
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Файл", menu=file_menu)
        self.output_menu = OutputMenu(self, menubar, file_menu)
        file_menu.add_command(label="Экспорт всей базы в CSV", command=lambda: reports.export_csv(self.flash_drives, self.status_label))
        file_menu.add_command(label="Экспорт всей базы в PDF", command=lambda: reports.export_pdf(self.flash_drives, self.status_label))
        file_menu.add_separator()
        file_menu.add_command(label="Настройки", command=self.open_settings)
        file_menu.add_separator()
        file_menu.add_command(label="Выход", command=self.root.quit)

        # Меню "Справочники"
        ref_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Справочники", menu=ref_menu)
        ref_menu.add_command(label="Сотрудники", command=self.manage_employees)

        ref_menu.add_command(label="Привязать получателя по ID…", command=self.link_employee)
        bar_history = tk.Menu(menubar, tearoff=False)
        menubar.add_cascade(label="История", menu=bar_history)
        bar_history.add_command(label="Весь журнал…", command=self.all_history)
        bar_history.add_command(label="По выбранным флешкам…", command=self.selected_history)
        self.root.minsize(840, 510)
        self.main_frame = ttk.Frame(self.root, padding=(20, 14))
        self.main_frame.pack(fill=tk.BOTH, expand=True)
        header = ttk.Frame(self.main_frame)
        header.pack(fill=tk.X)
        ttk.Label(header, text="FlashGive", style="Title.TLabel").pack(side=tk.LEFT)
        ttk.Label(header, text="Реестр USB-флешек", style="Muted.TLabel").pack(side=tk.LEFT, padx=14)
        self.theme_button = ttk.Button(header, command=self.toggle_theme)
        self.theme_button.pack(side=tk.RIGHT)
        ttk.Button(header, text="Сотрудники", command=self.manage_employees).pack(side=tk.RIGHT, padx=8)

        cards = ttk.Frame(self.main_frame)
        cards.pack(fill=tk.X, pady=14)
        self.stats = []
        for i, title in enumerate(("Всего флешек", "На складе", "Выдано", "Получателей", "Просрочено")):
            cards.columnconfigure(i, weight=1, uniform="stats")
            card = ttk.Frame(cards, style="Card.TFrame", padding=(14, 8))
            card.grid(row=0, column=i, sticky="ew", padx=(0 if not i else 10, 0))
            ttk.Label(card, text=title, style="Card.TLabel").pack(anchor="w")
            value = ttk.Label(card, style=f"Stat{i}.TLabel")
            value.pack(anchor="w")
            self.stats.append(value)

        filters = ttk.Frame(self.main_frame)
        filters.pack(fill=tk.X)
        filters.columnconfigure(1, weight=3)
        ttk.Label(filters, text="Поиск").grid(row=0, column=0, padx=(0, 8))
        self.search_var = tk.StringVar()
        self.search_var.trace_add('write', self._on_search_change)
        search = ttk.Entry(filters, textvariable=self.search_var, width=10)
        search.grid(row=0, column=1, sticky="ew")
        self.root.bind("<Control-f>", lambda event: search.focus_set())
        self.filters = []
        for i, title in enumerate(FILTERS, 2):
            filters.columnconfigure(i, weight=1)
            combo = ttk.Combobox(filters, state="readonly", width=14, values=[title])
            combo.current(0)
            combo.grid(row=0, column=i, sticky="ew", padx=(8, 0))
            combo.bind("<<ComboboxSelected>>", self.refresh_table)
            self.filters.append(combo)
        ttk.Button(filters, text="Сбросить", command=self.reset_filters).grid(row=0, column=5, padx=(8, 0))

        actions = ttk.Frame(self.main_frame)
        actions.pack(fill=tk.X, pady=12)
        ttk.Button(actions, text="+ Добавить", style="Primary.TButton",
                   command=self.add_flash_drive).pack(side=tk.LEFT)
        self.actions = []
        for title, action in (("Изменить", self.edit_flash_drive), ("Выдать", self.issue_flash_drive),
                              ("Вернуть", self.return_flash_drive), ("Удалить", self.delete_flash_drive)):
            button = ttk.Button(actions, text=title, command=action, state="disabled")
            button.pack(side=tk.LEFT, padx=(8, 0))
            self.actions.append(button)
        self.count_label = ttk.Label(actions, style="Muted.TLabel")
        self.count_label.pack(side=tk.RIGHT)

        table_frame = ttk.Frame(self.main_frame)
        table_frame.pack(fill=tk.BOTH, expand=True)
        self.tree = ttk.Treeview(table_frame, columns=[key for key, _, _ in COLUMNS],
                                 show='headings', selectmode='extended', height=5)
        for key, title, width in COLUMNS:
            anchor = 'center' if key == 'id' else 'w'
            self.tree.heading(key, text=title, anchor=anchor, command=lambda k=key: self._sort_by(k))
            self.tree.column(key, width=width, minwidth=width, anchor=anchor,
                             stretch=key in ('name', 'issued_to', 'seller', 'comment'))
        self.tree.bind("<<TreeviewSelect>>", self.update_actions)
        self.tree.bind("<Control-a>", self.select_visible)
        self.tree.bind("<Control-A>", self.select_visible)
        self.empty = ttk.Label(self.tree, style="Card.TLabel")
        self.apply_colors()

        # Скроллбары
        vsb = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        hsb = ttk.Scrollbar(table_frame, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        # Размещение таблицы и скроллбаров
        self.tree.grid(row=0, column=0, sticky='nsew')
        vsb.grid(row=0, column=1, sticky='ns')
        hsb.grid(row=1, column=0, sticky='ew')

        table_frame.grid_columnconfigure(0, weight=1)
        table_frame.grid_rowconfigure(0, weight=1)

        # Двойной клик для просмотра деталей
        self.tree.bind('<Double-1>', self.view_flash_drive_details)

        # Статусная строка
        status_frame = ttk.Frame(self.main_frame)
        status_frame.pack(fill=tk.X, pady=(10, 0))

        self.status_label = ttk.Label(status_frame, text="Ctrl / Shift — выбор нескольких строк    •    Ctrl+A — все видимые    •    Ctrl+F — поиск", style="Muted.TLabel")
        self.status_label.pack(side=tk.LEFT)
        self.unlinked = ttk.Button(status_frame, command=self.link_employee)


    def apply_colors(self):
        panel, text, selection = apply_theme(self.root, self.tree, self.theme)
        self.theme_button.configure(text="Светлая тема" if self.theme == "dark" else "Тёмная тема")
        for combo in self.filters:
            # Tk сохраняет раскрывающийся список после первого открытия.
            popup = combo.tk.call("ttk::combobox::PopdownWindow", str(combo))
            if combo.tk.call("winfo", "exists", f"{popup}.f.l"):
                combo.tk.call(f"{popup}.f.l", "configure", "-background", panel,
                              "-foreground", text, "-selectbackground", selection, "-selectforeground", text)

    def toggle_theme(self):
        theme = "light" if self.theme == "dark" else "dark"
        try:
            atomic_write(APP_CONFIG_PATH, encode(dict(self.config, theme=theme)))
        except OSError as exc:
            messagebox.showerror("Настройки", f"Не удалось сохранить тему — {exc}")
            return
        self.theme = theme
        self.apply_colors()

    def select_visible(self, event=None):
        self.tree.selection_set(self.tree.get_children())
        return 'break'

    def selected_drives(self):
        ids = set(self.tree.selection())
        return [d for d in self.flash_drives if d['id'] in ids]

    def update_actions(self, event=None):
        rows = self.selected_drives()
        single = len(rows) == 1
        states = {state(d) for d in rows}
        for button, enabled in zip(self.actions, (single, states == {STOCK}, states == {ISSUED}, single)):
            button.configure(state="normal" if enabled else "disabled")
        self.count_label.configure(text=f"Выбрано {len(rows)}  •  Показано {len(self.tree.get_children())} из {len(self.flash_drives)}")

    def all_history(self):
        try:
            archive = self.storage.archived_history()
        except (sqlite3.Error, OSError, ValueError) as exc:
            messagebox.showerror('История', str(exc))
            return
        HistoryDialog(self.root, self.flash_drives + archive, 'Все операции, включая удалённые карточки')

    def selected_history(self):
        drives = self.selected_drives()
        if not drives:
            messagebox.showwarning('История', 'Выберите одну или несколько флешек')
            return
        HistoryDialog(self.root, drives, f'История выбранных флешек • {len(drives)} шт.')

    def reset_filters(self):
        for combo in self.filters:
            combo.current(0)
        self.search_var.set('')
        self.refresh_table()

    def _on_search_change(self, *_):
        if self._search_after_id:
            self.root.after_cancel(self._search_after_id)
        self._search_after_id = self.root.after(160, self.refresh_table)

    def _sort_by(self, col):
        self._sort_reverse = self._sort_column == col and not self._sort_reverse
        self._sort_column = col
        self.refresh_table()

    def refresh_table(self, event=None):
        if self._search_after_id:
            self.root.after_cancel(self._search_after_id)
            self._search_after_id = None
        unresolved = sum(bool(d.get('issued_to')) and not d.get('employee_id') for d in self.flash_drives)
        if unresolved:
            self.unlinked.configure(text=f'Без ID — {unresolved}  ·  Привязать выбранную')
            self.unlinked.pack(side=tk.RIGHT, before=self.status_label)
        else:
            self.unlinked.pack_forget()
        for label, count in zip(self.stats, summary(self.flash_drives)):
            label.configure(text=count)
        holders = {holder(d) for d in self.flash_drives if d.get('issued_to')}
        sellers = {d['seller'] for d in self.flash_drives if d.get('seller')}
        employees = sorted(holders, key=str.casefold)
        if unresolved:
            employees.insert(0, UNLINKED)
        options = ((*STATES, OVERDUE), employees, sorted(sellers, key=str.casefold))
        for combo, title, values in zip(self.filters, FILTERS, options):
            combo.configure(values=[title, *values])
            if combo.get() not in values:
                combo.current(0)
        rows = visible_rows(self.flash_drives, self.search_var.get(), [c.get() for c in self.filters],
                            self._sort_column, self._sort_reverse)
        for key, title, _ in COLUMNS:
            arrow = (" ▼" if self._sort_reverse else " ▲") if key == self._sort_column else ""
            self.tree.heading(key, text=title + arrow)
        selected = self.tree.selection()
        children = self.tree.get_children()
        if children:
            self.tree.delete(*children)
        for i, (drive, row) in enumerate(rows):
            row['comment'] = ' '.join(row['comment'].splitlines())[:50]
            tag = 'overdue' if row['status'] == OVERDUE else ('odd' if i % 2 else 'even')
            self.tree.insert('', tk.END, iid=drive['id'], tags=(tag,),
                             values=[row[key] for key, _, _ in COLUMNS])
        kept = [key for key in selected if self.tree.exists(key)]
        if kept:
            self.tree.selection_set(kept)
            self.tree.see(kept[0])
        self.update_actions()
        if rows:
            self.empty.place_forget()
        else:
            self.empty.configure(text="Нет совпадений. Сбросьте фильтры или измените запрос."
                                 if self.flash_drives else "Добавьте первую флешку в реестр")
            self.empty.place(relx=0.5, rely=0.6, anchor='center')

    def _get_selected_drive(self):
        """Получение выбранной флешки по UUID"""
        selection = self.tree.selection()
        if len(selection) != 1:
            return None, None
        
        drive_id = selection[0]  # iid = drive['id']
        for i, drive in enumerate(self.flash_drives):
            if drive.get('id') == drive_id:
                return i, drive
        return None, None

    def add_flash_drive(self):
        """Добавление новой флешки"""
        dialog = FlashDriveDialog(self.root, "Добавить флешку", self.config, self.employees,
                                  drives=self.flash_drives)
        if dialog.result:
            self.change_drive(None, dialog.result, f"Добавлена флешка: {dialog.result['name']}")

    def edit_flash_drive(self):
        """Редактирование выбранной флешки"""
        idx, drive = self._get_selected_drive()
        if idx is None:
            messagebox.showwarning("Внимание", "Выберите флешку для редактирования")
            return

        dialog = FlashDriveDialog(
            self.root, "Редактировать флешку",
            self.config, self.employees,
            drive, drives=self.flash_drives
        )
        if dialog.result:
            self.change_drive(idx, dialog.result, f"Обновлена флешка: {dialog.result['name']}")

    def delete_flash_drive(self):
        """Удаление выбранной флешки"""
        idx, drive = self._get_selected_drive()
        if idx is None:
            messagebox.showwarning("Внимание", "Выберите флешку для удаления")
            return

        if messagebox.askyesno("Подтверждение", f"Удалить флешку '{drive['name']}'?"):
            self.change_drive(idx, None, f"Удалена флешка: {drive['name']}")

    def commit_transfer(self, rows, recipient=None, deadline=''):
        try:
            records = transfer(self.flash_drives, [d['id'] for d in rows], recipient, deadline)
        except ValueError as exc:
            messagebox.showwarning('Операция отменена', str(exc))
            return
        if self.save_records(DRIVES, records):
            self.refresh_table()
            action = f"Выдано — {person_label(recipient[1], recipient[0])}" if recipient else "Возвращено на склад"
            self.status_label.configure(text=f"{action} • {len(rows)} шт.")

    def issue_flash_drive(self):
        rows = self.selected_drives()
        if not rows or any(state(d) != STOCK for d in rows):
            messagebox.showwarning('Выдача', 'Выберите только флешки со склада')
            return
        if not self.storage.people:
            messagebox.showwarning('Выдача', 'Сначала добавьте сотрудника в справочник')
            return
        dialog = IssueDialog(self.root, self.storage.people, count=len(rows))
        if dialog.result:
            recipient, deadline = dialog.result
            self.commit_transfer(rows, recipient, deadline)

    def return_flash_drive(self):
        rows = self.selected_drives()
        if not rows or any(state(d) != ISSUED for d in rows):
            messagebox.showwarning('Возврат', 'Выберите только выданные флешки')
            return
        preview = '\n'.join(f"{d['inventory_number']} — {holder(d)}" for d in rows[:10])
        if len(rows) > 10:
            preview += f"\n… и ещё {len(rows)-10}"
        if messagebox.askyesno('Возврат', f'Вернуть на склад {len(rows)} шт.?\n\n{preview}'):
            self.commit_transfer(rows)

    def link_employee(self):
        idx, drive = self._get_selected_drive()
        if not drive or not drive.get('issued_to') or drive.get('employee_id'):
            messagebox.showwarning('Привязка', 'Выберите одну выданную флешку без ID получателя')
            return
        if not self.storage.people:
            messagebox.showwarning('Привязка', 'Сначала добавьте сотрудника в справочник')
            return
        dialog = IssueDialog(self.root, self.storage.people, link=True)
        if dialog.result:
            recipient, _ = dialog.result
            updated = link_holder(drive, recipient)
            if messagebox.askyesno('Привязка', f"{drive['inventory_number']} • {holder(drive)} → {holder(updated)}?"):
                self.change_drive(idx, updated, 'Получатель привязан по ID')

    def view_flash_drive_details(self, event):
        """Просмотр детальной информации о флешке"""
        if not self.tree.identify_row(event.y):
            return
        idx, drive = self._get_selected_drive()
        if idx is not None:
            DetailsDialog(self.root, drive, self.config)

    def manage_employees(self):
        """Управление списком сотрудников"""
        dialog = EmployeesDialog(self.root, self.storage.people)
        if dialog.result is not None:
            if self.save_records(EMPLOYEES, dialog.result):
                self.refresh_table()

    def open_settings(self):
        """Открытие окна настроек"""
        dialog = SettingsDialog(self.root, self.config)
        if dialog.result:
            if self.open_database(dialog.result):
                self._sort_column = None
                self.reset_filters()
                self.status_label.config(text=f"Открыта база — {dialog.result}")


def main():
    root = tk.Tk()
    app = FlashGiveApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
