#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FlashGive - Программа учёта USB флешек в организации
Автор: Matrix Agent
Улучшенная версия с атомарной записью, UUID, сортировкой, экспортом и аудитом
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from datetime import datetime
from PIL import Image, ImageTk
import json
import os
import shutil
import uuid
import tempfile
import platform
import csv


# Путь к файлу конфигурации приложения
APP_CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".flashgive_config.json")


class FlashGiveApp:
    """Главный класс приложения FlashGive"""

    def __init__(self, root):
        self.root = root
        self.root.title("FlashGive - Учёт USB флешек")
        self._maximize_window()

        # Данные
        self.config = {}
        self.flash_drives = []
        self.employees = []
        self.photo_cache = {}  # Кэш для отображения фото
        self._photo_cache_max = 50  # Максимум записей в кэше
        self._search_after_id = None  # Для дебаунса поиска
        self._sort_reverse = False
        self._sort_column = None

        # Загрузка конфигурации или первичная настройка
        if not self.load_app_config():
            self.first_time_setup()
        else:
            self.load_all_data()

        # Создание интерфейса
        self.setup_ui()
        self.refresh_table()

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
        """Загрузка конфигурации приложения"""
        if os.path.exists(APP_CONFIG_PATH):
            try:
                with open(APP_CONFIG_PATH, 'r', encoding='utf-8') as f:
                    self.config = json.load(f)
                if 'data_directory' in self.config and os.path.exists(self.config['data_directory']):
                    return True
            except Exception as e:
                print(f"Ошибка загрузки конфигурации: {e}")
        return False

    def save_app_config(self):
        """Сохранение конфигурации приложения (атомарная запись)"""
        try:
            dir_ = os.path.dirname(APP_CONFIG_PATH)
            with tempfile.NamedTemporaryFile('w', dir=dir_ or '.', delete=False,
                                             suffix='.tmp', encoding='utf-8') as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
                tmp_path = f.name
            os.replace(tmp_path, APP_CONFIG_PATH)
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось сохранить конфигурацию: {e}")

    def first_time_setup(self):
        """Первоначальная настройка при первом запуске"""
        messagebox.showinfo(
            "Добро пожаловать в FlashGive",
            "Это первый запуск программы.\n\n"
            "Пожалуйста, выберите папку для хранения данных:\n"
            "- База флешек (flash_drives.json)\n"
            "- Список сотрудников (employees.json)\n"
            "- Фотографии флешек"
        )

        data_dir = filedialog.askdirectory(
            title="Выберите папку для хранения данных FlashGive"
        )

        if not data_dir:
            messagebox.showwarning("Внимание", "Папка не выбрана. Программа будет закрыта.")
            self.root.destroy()
            return

        self.config = {
            'data_directory': data_dir,
            'flash_drives_file': os.path.join(data_dir, 'flash_drives.json'),
            'employees_file': os.path.join(data_dir, 'employees.json'),
            'photos_directory': os.path.join(data_dir, 'photos')
        }

        # Создание папки для фото
        os.makedirs(self.config['photos_directory'], exist_ok=True)

        # Сохранение конфигурации
        self.save_app_config()

        # Инициализация пустых данных
        self.flash_drives = []
        self.employees = []
        self.save_flash_drives()
        self.save_employees()

        messagebox.showinfo("Готово", f"Данные будут храниться в:\n{data_dir}")

    def load_all_data(self):
        """Загрузка всех данных"""
        self.load_flash_drives()
        self.load_employees()

    def load_flash_drives(self):
        """Загрузка базы флешек"""
        filepath = self.config.get('flash_drives_file', '')
        if os.path.exists(filepath):
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    self.flash_drives = json.load(f)
                # Добавление UUID к старым записям без него
                for drive in self.flash_drives:
                    if 'id' not in drive:
                        drive['id'] = str(uuid.uuid4())
            except Exception as e:
                print(f"Ошибка загрузки флешек: {e}")
                self.flash_drives = []
        else:
            self.flash_drives = []

    def save_flash_drives(self):
        """Сохранение базы флешек (атомарная запись)"""
        filepath = self.config.get('flash_drives_file', '')
        if filepath:
            try:
                dir_ = os.path.dirname(filepath)
                with tempfile.NamedTemporaryFile('w', dir=dir_, delete=False,
                                                 suffix='.tmp', encoding='utf-8') as f:
                    json.dump(self.flash_drives, f, ensure_ascii=False, indent=2)
                    tmp_path = f.name
                os.replace(tmp_path, filepath)
            except Exception as e:
                messagebox.showerror("Ошибка", f"Не удалось сохранить данные: {e}")

    def load_employees(self):
        """Загрузка списка сотрудников"""
        filepath = self.config.get('employees_file', '')
        if os.path.exists(filepath):
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    self.employees = json.load(f)
            except Exception as e:
                print(f"Ошибка загрузки сотрудников: {e}")
                self.employees = []
        else:
            self.employees = []

    def save_employees(self):
        """Сохранение списка сотрудников (атомарная запись)"""
        filepath = self.config.get('employees_file', '')
        if filepath:
            try:
                dir_ = os.path.dirname(filepath)
                with tempfile.NamedTemporaryFile('w', dir=dir_, delete=False,
                                                 suffix='.tmp', encoding='utf-8') as f:
                    json.dump(self.employees, f, ensure_ascii=False, indent=2)
                    tmp_path = f.name
                os.replace(tmp_path, filepath)
            except Exception as e:
                messagebox.showerror("Ошибка", f"Не удалось сохранить список сотрудников: {e}")

    def setup_ui(self):
        """Создание интерфейса"""
        # Главное меню
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        # Меню "Файл"
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Файл", menu=file_menu)
        file_menu.add_command(label="Экспорт в CSV", command=self.export_csv)
        file_menu.add_command(label="Экспорт в PDF", command=self.export_pdf)
        file_menu.add_separator()
        file_menu.add_command(label="Настройки", command=self.open_settings)
        file_menu.add_separator()
        file_menu.add_command(label="Выход", command=self.root.quit)

        # Меню "Справочники"
        ref_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Справочники", menu=ref_menu)
        ref_menu.add_command(label="Сотрудники", command=self.manage_employees)

        # Главный фрейм
        self.main_frame = ttk.Frame(self.root, padding="10")
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        # Панель инструментов
        toolbar = ttk.Frame(self.main_frame)
        toolbar.pack(fill=tk.X, pady=(0, 10))

        # Поиск
        search_frame = ttk.Frame(toolbar)
        search_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)

        ttk.Label(search_frame, text="Поиск:").pack(side=tk.LEFT, padx=(0, 5))
        self.search_var = tk.StringVar()
        self.search_var.trace_add('write', self._on_search_change)
        search_entry = ttk.Entry(search_frame, textvariable=self.search_var, width=40)
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Кнопки действий
        btn_frame = ttk.Frame(toolbar)
        btn_frame.pack(side=tk.RIGHT)

        ttk.Button(btn_frame, text="➕ Добавить", command=self.add_flash_drive).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="✏️ Редактировать", command=self.edit_flash_drive).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="🗑️ Удалить", command=self.delete_flash_drive).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="📤 Выдать", command=self.issue_flash_drive).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="📥 Вернуть", command=self.return_flash_drive).pack(side=tk.LEFT, padx=2)

        # Таблица
        table_frame = ttk.Frame(self.main_frame)
        table_frame.pack(fill=tk.BOTH, expand=True)

        columns = ('id', 'name', 'arrival_date', 'price', 'seller', 'issued_to', 'issued_date', 'status', 'comment')
        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', selectmode='browse')

        # Заголовки колонок с сортировкой
        self.tree.heading('id', text='№', command=lambda: self._sort_by('id'))
        self.tree.heading('name', text='Название', command=lambda: self._sort_by('name'))
        self.tree.heading('arrival_date', text='Дата поступления', command=lambda: self._sort_by('arrival_date'))
        self.tree.heading('price', text='Цена', command=lambda: self._sort_by('price'))
        self.tree.heading('seller', text='Продавец', command=lambda: self._sort_by('seller'))
        self.tree.heading('issued_to', text='Кому выдана', command=lambda: self._sort_by('issued_to'))
        self.tree.heading('issued_date', text='Дата выдачи', command=lambda: self._sort_by('issued_date'))
        self.tree.heading('status', text='Статус', command=lambda: self._sort_by('status'))
        self.tree.heading('comment', text='Комментарий', command=lambda: self._sort_by('comment'))

        # Ширина колонок
        self.tree.column('id', width=50, anchor='center')
        self.tree.column('name', width=150)
        self.tree.column('arrival_date', width=120, anchor='center')
        self.tree.column('price', width=80, anchor='center')
        self.tree.column('seller', width=150)
        self.tree.column('issued_to', width=150)
        self.tree.column('issued_date', width=120, anchor='center')
        self.tree.column('status', width=100, anchor='center')
        self.tree.column('comment', width=200)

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

        self.status_label = ttk.Label(status_frame, text="Готово")
        self.status_label.pack(side=tk.LEFT)

        self.count_label = ttk.Label(status_frame, text="Всего записей: 0")
        self.count_label.pack(side=tk.RIGHT)

    def _on_search_change(self, *_):
        """Обработчик изменения поля поиска с дебаунсом"""
        if self._search_after_id:
            self.root.after_cancel(self._search_after_id)
        self._search_after_id = self.root.after(200, self.refresh_table)

    def _sort_by(self, col):
        """Сортировка таблицы по колонке"""
        if self._sort_column == col:
            self._sort_reverse = not self._sort_reverse
        else:
            self._sort_column = col
            self._sort_reverse = False

        # Сортируем список флешек
        def sort_key(drive):
            val = drive.get(col, '')
            # Для числовых полей пытаемся преобразовать
            if col in ('price', 'id'):
                try:
                    return float(str(val).replace(',', '.').replace(' ', ''))
                except:
                    return 0
            return str(val).lower()

        self.flash_drives.sort(key=sort_key, reverse=self._sort_reverse)
        self.refresh_table()

    def refresh_table(self):
        """Обновление таблицы с учётом поиска"""
        # Очистка таблицы
        for item in self.tree.get_children():
            self.tree.delete(item)

        search_text = self.search_var.get().lower()

        filtered_drives = []
        for i, drive in enumerate(self.flash_drives, 1):
            # Поиск по всем полям
            searchable = f"{drive.get('name', '')} {drive.get('seller', '')} {drive.get('issued_to', '')} {drive.get('comment', '')}".lower()
            if search_text and search_text not in searchable:
                continue
            filtered_drives.append((i, drive))

        for i, drive in filtered_drives:
            status = "Выдана" if drive.get('issued_to') else "На складе"
            self.tree.insert('', tk.END, iid=drive['id'], values=(
                i,
                drive.get('name', ''),
                drive.get('arrival_date', ''),
                drive.get('price', ''),
                drive.get('seller', ''),
                drive.get('issued_to', ''),
                drive.get('issued_date', ''),
                status,
                drive.get('comment', '')[:50]  # Ограничение комментария
            ))

        self.count_label.config(text=f"Всего записей: {len(self.flash_drives)} | Показано: {len(filtered_drives)}")

    def _get_selected_drive(self):
        """Получение выбранной флешки по UUID"""
        selection = self.tree.selection()
        if not selection:
            return None, None
        
        drive_id = selection[0]  # iid = drive['id']
        for i, drive in enumerate(self.flash_drives):
            if drive.get('id') == drive_id:
                return i, drive
        return None, None

    def add_flash_drive(self):
        """Добавление новой флешки"""
        dialog = FlashDriveDialog(self.root, "Добавить флешку", self.config, self.employees)
        if dialog.result:
            dialog.result['id'] = str(uuid.uuid4())  # Генерация UUID
            dialog.result.setdefault('history', [])
            self.flash_drives.append(dialog.result)
            self.save_flash_drives()
            self.refresh_table()
            self.status_label.config(text=f"Добавлена флешка: {dialog.result['name']}")

    def edit_flash_drive(self):
        """Редактирование выбранной флешки"""
        idx, drive = self._get_selected_drive()
        if idx is None:
            messagebox.showwarning("Внимание", "Выберите флешку для редактирования")
            return

        dialog = FlashDriveDialog(
            self.root, "Редактировать флешку",
            self.config, self.employees,
            drive
        )
        if dialog.result:
            self.flash_drives[idx] = dialog.result
            self.save_flash_drives()
            self.refresh_table()
            self.status_label.config(text=f"Обновлена флешка: {dialog.result['name']}")

    def delete_flash_drive(self):
        """Удаление выбранной флешки"""
        idx, drive = self._get_selected_drive()
        if idx is None:
            messagebox.showwarning("Внимание", "Выберите флешку для удаления")
            return

        if messagebox.askyesno("Подтверждение", f"Удалить флешку '{drive['name']}'?"):
            # Удаление фото если есть
            if drive.get('photo'):
                photo_path = os.path.join(self.config['photos_directory'], drive['photo'])
                try:
                    if os.path.exists(photo_path):
                        os.remove(photo_path)
                except:
                    pass

            del self.flash_drives[idx]
            self.save_flash_drives()
            self.refresh_table()
            self.status_label.config(text=f"Удалена флешка: {drive['name']}")

    def issue_flash_drive(self):
        """Выдача флешки сотруднику"""
        idx, drive = self._get_selected_drive()
        if idx is None:
            messagebox.showwarning("Внимание", "Выберите флешку для выдачи")
            return

        if drive.get('issued_to'):
            messagebox.showwarning("Внимание", f"Флешка уже выдана: {drive['issued_to']}")
            return

        dialog = IssueDialog(self.root, self.employees)
        if dialog.result:
            drive['issued_to'] = dialog.result
            drive['issued_date'] = datetime.now().strftime("%d.%m.%Y")
            # Запись в историю
            drive.setdefault('history', []).append({
                'action': 'issued',
                'to': dialog.result,
                'date': datetime.now().isoformat()
            })
            self.save_flash_drives()
            self.refresh_table()
            self.status_label.config(text=f"Флешка '{drive['name']}' выдана: {dialog.result}")

    def return_flash_drive(self):
        """Возврат флешки на склад"""
        idx, drive = self._get_selected_drive()
        if idx is None:
            messagebox.showwarning("Внимание", "Выберите флешку для возврата")
            return

        if not drive.get('issued_to'):
            messagebox.showwarning("Внимание", "Флешка не выдана")
            return

        if messagebox.askyesno("Подтверждение", f"Вернуть флешку от '{drive['issued_to']}'?"):
            # Запись в историю
            drive.setdefault('history', []).append({
                'action': 'returned',
                'from': drive['issued_to'],
                'date': datetime.now().isoformat()
            })
            drive['issued_to'] = ''
            drive['issued_date'] = ''
            self.save_flash_drives()
            self.refresh_table()
            self.status_label.config(text=f"Флешка '{drive['name']}' возвращена на склад")

    def view_flash_drive_details(self, event):
        """Просмотр детальной информации о флешке"""
        idx, drive = self._get_selected_drive()
        if idx is not None:
            DetailsDialog(self.root, drive, self.config)

    def manage_employees(self):
        """Управление списком сотрудников"""
        dialog = EmployeesDialog(self.root, self.employees)
        if dialog.result is not None:
            self.employees = dialog.result
            self.save_employees()

    def export_csv(self):
        """Экспорт данных в CSV"""
        path = filedialog.asksaveasfilename(
            defaultextension='.csv',
            filetypes=[('CSV файлы', '*.csv'), ('Все файлы', '*.*')],
            title='Экспорт в CSV'
        )
        if not path:
            return

        try:
            fields = ['name', 'arrival_date', 'price', 'seller', 'issued_to', 'issued_date', 'comment']
            with open(path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
                writer.writeheader()
                writer.writerows(self.flash_drives)
            self.status_label.config(text=f'Экспортировано записей: {len(self.flash_drives)}')
            messagebox.showinfo("Успех", f"Данные экспортированы в:\n{path}")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось экспортировать данные:\n{e}")

    def export_pdf(self):
        """Экспорт всех записей в PDF"""
        path = filedialog.asksaveasfilename(
            defaultextension='.pdf',
            filetypes=[('PDF файлы', '*.pdf'), ('Все файлы', '*.*')],
            title='Экспорт в PDF'
        )
        if not path:
            return

        try:
            from reportlab.lib.pagesizes import A4, landscape
            from reportlab.lib import colors
            from reportlab.lib.units import mm
            from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont

            # Регистрация шрифта
            font_path = os.path.join('font', 'ChakraPetch-Regular.ttf')
            if not os.path.exists(font_path):
                messagebox.showerror("Ошибка", f"Файл шрифта не найден:\n{font_path}\n\nПоложите шрифт в папку 'font'")
                return

            pdfmetrics.registerFont(TTFont('ChakraPetch', font_path))

            # Создание PDF
            doc = SimpleDocTemplate(path, pagesize=landscape(A4),
                                    leftMargin=10*mm, rightMargin=10*mm,
                                    topMargin=15*mm, bottomMargin=15*mm)

            elements = []
            styles = getSampleStyleSheet()
            
            # Заголовок
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontName='ChakraPetch',
                fontSize=16,
                textColor=colors.HexColor('#1E222E'),
                spaceAfter=12,
                alignment=1  # Центр
            )
            
            title = Paragraph("Реестр USB флешек FlashGive", title_style)
            elements.append(title)
            elements.append(Spacer(1, 10*mm))

            # Таблица данных
            data = [['№', 'Название', 'Дата', 'Цена', 'Продавец', 'Кому выдана', 'Дата выдачи', 'Статус']]
            
            for i, drive in enumerate(self.flash_drives, 1):
                status = "Выдана" if drive.get('issued_to') else "На складе"
                row = [
                    str(i),
                    drive.get('name', ''),
                    drive.get('arrival_date', ''),
                    drive.get('price', ''),
                    drive.get('seller', ''),
                    drive.get('issued_to', ''),
                    drive.get('issued_date', ''),
                    status
                ]
                data.append(row)

            # Стили таблицы
            table = Table(data, colWidths=[15*mm, 35*mm, 25*mm, 20*mm, 35*mm, 35*mm, 25*mm, 25*mm])
            table.setStyle(TableStyle([
                ('FONTNAME', (0, 0), (-1, -1), 'ChakraPetch'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('FONTSIZE', (0, 1), (-1, -1), 8),
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1E222E')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F5F5F5')])
            ]))

            elements.append(table)

            # Сборка PDF
            doc.build(elements)

            self.status_label.config(text=f'Экспортировано в PDF: {len(self.flash_drives)} записей')
            messagebox.showinfo("Успех", f"PDF создан:\n{path}")

        except ImportError:
            messagebox.showerror("Ошибка", "Библиотека reportlab не установлена.\n\nУстановите: pip install reportlab")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось создать PDF:\n{e}")

    def open_settings(self):
        """Открытие окна настроек"""
        dialog = SettingsDialog(self.root, self.config)
        if dialog.result:
            self.config = dialog.result
            self.save_app_config()
            messagebox.showinfo("Настройки", "Настройки сохранены.\nПерезапустите программу для применения изменений.")


class FlashDriveDialog:
    """Диалог добавления/редактирования флешки"""

    def __init__(self, parent, title, config, employees, data=None):
        self.result = None
        self.config = config
        self.employees = employees
        self.photo_file = None

        self.dialog = tk.Toplevel(parent)
        self.dialog.title(title)
        self.dialog.geometry("500x600")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        # Центрирование
        self.dialog.update_idletasks()
        x = (self.dialog.winfo_screenwidth() - 500) // 2
        y = (self.dialog.winfo_screenheight() - 600) // 2
        self.dialog.geometry(f"+{x}+{y}")

        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text=title, font=('Segoe UI', 12, 'bold')).grid(
            row=0, column=0, columnspan=2, pady=(0, 20)
        )

        row = 1

        # Поля ввода
        ttk.Label(main_frame, text="Название:*").grid(row=row, column=0, sticky='w', pady=5)
        self.name_entry = ttk.Entry(main_frame, width=40)
        self.name_entry.grid(row=row, column=1, pady=5, padx=5)
        row += 1

        ttk.Label(main_frame, text="Дата поступления:*").grid(row=row, column=0, sticky='w', pady=5)
        self.date_entry = ttk.Entry(main_frame, width=40)
        self.date_entry.insert(0, datetime.now().strftime("%d.%m.%Y"))
        self.date_entry.grid(row=row, column=1, pady=5, padx=5)
        row += 1

        ttk.Label(main_frame, text="Цена:").grid(row=row, column=0, sticky='w', pady=5)
        self.price_entry = ttk.Entry(main_frame, width=40)
        self.price_entry.grid(row=row, column=1, pady=5, padx=5)
        row += 1

        ttk.Label(main_frame, text="Продавец:").grid(row=row, column=0, sticky='w', pady=5)
        self.seller_entry = ttk.Entry(main_frame, width=40)
        self.seller_entry.grid(row=row, column=1, pady=5, padx=5)
        row += 1

        ttk.Label(main_frame, text="Комментарий:").grid(row=row, column=0, sticky='w', pady=5)
        self.comment_text = tk.Text(main_frame, width=30, height=4)
        self.comment_text.grid(row=row, column=1, pady=5, padx=5)
        row += 1

        # Фото
        ttk.Label(main_frame, text="Фото:").grid(row=row, column=0, sticky='w', pady=5)
        photo_frame = ttk.Frame(main_frame)
        photo_frame.grid(row=row, column=1, pady=5, padx=5, sticky='w')

        self.photo_label = ttk.Label(photo_frame, text="Фото не выбрано")
        self.photo_label.pack(side=tk.LEFT)

        ttk.Button(photo_frame, text="Выбрать фото", command=self.select_photo).pack(side=tk.LEFT, padx=10)
        row += 1

        # Превью фото
        self.preview_label = ttk.Label(main_frame)
        self.preview_label.grid(row=row, column=0, columnspan=2, pady=10)
        row += 1

        # Кнопки
        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=row, column=0, columnspan=2, pady=20)

        ttk.Button(btn_frame, text="Сохранить", command=self.save).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="Отмена", command=self.dialog.destroy).pack(side=tk.LEFT, padx=10)

        # Заполнение данных при редактировании
        if data:
            self.name_entry.insert(0, data.get('name', ''))
            self.date_entry.delete(0, tk.END)
            self.date_entry.insert(0, data.get('arrival_date', ''))
            self.price_entry.insert(0, data.get('price', ''))
            self.seller_entry.insert(0, data.get('seller', ''))
            self.comment_text.insert('1.0', data.get('comment', ''))

            if data.get('photo'):
                self.photo_label.config(text=data['photo'])
                self.show_preview(os.path.join(config['photos_directory'], data['photo']))

        self.data = data
        self.dialog.wait_window()

    def select_photo(self):
        """Выбор фото флешки"""
        filetypes = [
            ("Изображения", "*.jpg *.jpeg *.png *.bmp *.gif"),
            ("Все файлы", "*.*")
        ]

        filepath = filedialog.askopenfilename(
            title="Выберите фото флешки",
            filetypes=filetypes
        )

        if filepath:
            self.photo_file = filepath
            self.photo_label.config(text=os.path.basename(filepath))
            self.show_preview(filepath)

    def show_preview(self, filepath):
        """Показ превью фото"""
        try:
            if os.path.exists(filepath):
                img = Image.open(filepath)
                img.thumbnail((150, 150))
                photo = ImageTk.PhotoImage(img)
                self.preview_label.config(image=photo)
                self.preview_label.image = photo
        except Exception as e:
            print(f"Ошибка загрузки превью: {e}")

    def process_photo(self, filepath):
        """Обработка и сохранение фото (сжатие до 768px)"""
        try:
            img = Image.open(filepath)

            # Конвертация в RGB (убираем альфа-канал если есть)
            if img.mode in ('RGBA', 'LA', 'P'):
                background = Image.new('RGB', img.size, (255, 255, 255))
                if img.mode == 'P':
                    img = img.convert('RGBA')
                background.paste(img, mask=img.split()[-1] if img.mode == 'RGBA' else None)
                img = background
            elif img.mode != 'RGB':
                img = img.convert('RGB')

            # Сжатие до 768px по большей стороне
            max_size = 768
            if max(img.size) > max_size:
                ratio = max_size / max(img.size)
                new_size = (int(img.size[0] * ratio), int(img.size[1] * ratio))
                img = img.resize(new_size, Image.Resampling.LANCZOS)

            # Генерация уникального имени файла
            filename = f"{uuid.uuid4().hex[:12]}.jpg"
            save_path = os.path.join(self.config['photos_directory'], filename)

            # Сохранение с оптимизацией
            img.save(save_path, 'JPEG', quality=82, optimize=True)

            return filename
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось обработать фото: {e}")
            return None

    def _validate_date(self, text):
        """Валидация даты"""
        for fmt in ('%d.%m.%Y', '%Y-%m-%d', '%d/%m/%Y'):
            try:
                datetime.strptime(text.strip(), fmt)
                return True
            except ValueError:
                continue
        return False

    def save(self):
        """Сохранение данных флешки"""
        name = self.name_entry.get().strip()
        date = self.date_entry.get().strip()

        if not name:
            messagebox.showwarning("Внимание", "Введите название флешки")
            return

        if not date:
            messagebox.showwarning("Внимание", "Введите дату поступления")
            return

        if not self._validate_date(date):
            messagebox.showwarning("Внимание", "Неверный формат даты. Используйте: ДД.ММ.ГГГГ")
            return

        result = {
            'name': name,
            'arrival_date': date,
            'price': self.price_entry.get().strip(),
            'seller': self.seller_entry.get().strip(),
            'comment': self.comment_text.get('1.0', tk.END).strip(),
            'issued_to': '',
            'issued_date': ''
        }

        # Сохранение существующих полей при редактировании
        if self.data:
            result['id'] = self.data.get('id', str(uuid.uuid4()))
            result['issued_to'] = self.data.get('issued_to', '')
            result['issued_date'] = self.data.get('issued_date', '')
            result['history'] = self.data.get('history', [])
            result['photo'] = self.data.get('photo', '')
        else:
            result['id'] = str(uuid.uuid4())
            result['history'] = []
            result['photo'] = ''

        # Обработка фото
        if self.photo_file:
            # Удаление старого фото при редактировании
            if self.data and self.data.get('photo'):
                old_photo_path = os.path.join(self.config['photos_directory'], self.data['photo'])
                try:
                    if os.path.exists(old_photo_path):
                        os.remove(old_photo_path)
                except:
                    pass

            # Сохранение нового фото
            photo_filename = self.process_photo(self.photo_file)
            if photo_filename:
                result['photo'] = photo_filename

        self.result = result
        self.dialog.destroy()


class IssueDialog:
    """Диалог выдачи флешки сотруднику"""

    def __init__(self, parent, employees):
        self.result = None

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Выдать флешку")
        self.dialog.geometry("400x200")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        # Центрирование
        self.dialog.update_idletasks()
        x = (self.dialog.winfo_screenwidth() - 400) // 2
        y = (self.dialog.winfo_screenheight() - 200) // 2
        self.dialog.geometry(f"+{x}+{y}")

        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="Выдать флешку сотруднику", font=('Segoe UI', 11, 'bold')).pack(pady=(0, 20))

        ttk.Label(main_frame, text="Выберите сотрудника:").pack(anchor='w')

        self.employee_var = tk.StringVar()
        employee_combo = ttk.Combobox(main_frame, textvariable=self.employee_var, values=employees, state='readonly', width=35)
        employee_combo.pack(pady=10, fill=tk.X)

        if employees:
            employee_combo.current(0)

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(pady=20)

        ttk.Button(btn_frame, text="Выдать", command=self.save).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="Отмена", command=self.dialog.destroy).pack(side=tk.LEFT, padx=10)

        self.dialog.wait_window()

    def save(self):
        """Сохранение выдачи"""
        employee = self.employee_var.get().strip()
        if not employee:
            messagebox.showwarning("Внимание", "Выберите сотрудника")
            return

        self.result = employee
        self.dialog.destroy()


class DetailsDialog:
    """Диалог просмотра детальной информации о флешке"""

    def __init__(self, parent, drive, config):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title(f"Детали: {drive.get('name', '')}")
        self.dialog.geometry("450x650")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        # Центрирование
        self.dialog.update_idletasks()
        x = (self.dialog.winfo_screenwidth() - 450) // 2
        y = (self.dialog.winfo_screenheight() - 650) // 2
        self.dialog.geometry(f"+{x}+{y}")

        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Фото
        if drive.get('photo'):
            photo_path = os.path.join(config['photos_directory'], drive['photo'])
            try:
                if os.path.exists(photo_path):
                    img = Image.open(photo_path)
                    img.thumbnail((200, 200))
                    photo = ImageTk.PhotoImage(img)
                    photo_label = ttk.Label(main_frame, image=photo)
                    photo_label.image = photo
                    photo_label.pack(pady=10)
            except:
                pass

        # Информация
        info_frame = ttk.LabelFrame(main_frame, text="Информация", padding="10")
        info_frame.pack(fill=tk.X, pady=10)

        fields = [
            ("Название:", drive.get('name', '')),
            ("Дата поступления:", drive.get('arrival_date', '')),
            ("Цена:", drive.get('price', '')),
            ("Продавец:", drive.get('seller', '')),
            ("Статус:", "Выдана" if drive.get('issued_to') else "На складе"),
            ("Кому выдана:", drive.get('issued_to', '-')),
            ("Дата выдачи:", drive.get('issued_date', '-')),
        ]

        for i, (label, value) in enumerate(fields):
            ttk.Label(info_frame, text=label, font=('Segoe UI', 9, 'bold')).grid(
                row=i, column=0, sticky='w', pady=3
            )
            ttk.Label(info_frame, text=value).grid(row=i, column=1, sticky='w', pady=3, padx=10)

        # Комментарий
        if drive.get('comment'):
            comment_frame = ttk.LabelFrame(main_frame, text="Комментарий", padding="10")
            comment_frame.pack(fill=tk.BOTH, expand=True, pady=10)

            comment_label = ttk.Label(comment_frame, text=drive['comment'], wraplength=380)
            comment_label.pack(fill=tk.BOTH, expand=True)

        # История операций
        if drive.get('history'):
            history_frame = ttk.LabelFrame(main_frame, text="История", padding="10")
            history_frame.pack(fill=tk.BOTH, expand=True, pady=10)

            for entry in drive['history'][-5:]:  # Последние 5 записей
                action_text = "Выдана" if entry['action'] == 'issued' else "Возвращена"
                person = entry.get('to') or entry.get('from', '')
                date_obj = datetime.fromisoformat(entry['date'])
                date_str = date_obj.strftime("%d.%m.%Y %H:%M")
                
                text = f"{date_str} - {action_text}"
                if person:
                    text += f": {person}"
                
                ttk.Label(history_frame, text=text, font=('Segoe UI', 8)).pack(anchor='w', pady=2)

        ttk.Button(main_frame, text="Закрыть", command=self.dialog.destroy).pack(pady=10)


class EmployeesDialog:
    """Диалог управления списком сотрудников"""

    def __init__(self, parent, employees):
        self.result = None
        self.employees = employees.copy()

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Управление сотрудниками")
        self.dialog.geometry("400x450")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        # Центрирование
        self.dialog.update_idletasks()
        x = (self.dialog.winfo_screenwidth() - 400) // 2
        y = (self.dialog.winfo_screenheight() - 450) // 2
        self.dialog.geometry(f"+{x}+{y}")

        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="Список сотрудников:", font=('Segoe UI', 10, 'bold')).pack(anchor='w')

        # Список
        list_frame = ttk.Frame(main_frame)
        list_frame.pack(fill=tk.BOTH, expand=True, pady=10)

        self.listbox = tk.Listbox(list_frame, height=15)
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.listbox.yview)
        self.listbox.config(yscrollcommand=scrollbar.set)

        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.refresh_list()

        # Кнопки управления
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=10)

        ttk.Button(btn_frame, text="Добавить", command=self.add_employee).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Редактировать", command=self.edit_employee).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Удалить", command=self.delete_employee).pack(side=tk.LEFT, padx=5)

        # Кнопки диалога
        dialog_btn_frame = ttk.Frame(main_frame)
        dialog_btn_frame.pack(fill=tk.X, pady=10)

        ttk.Button(dialog_btn_frame, text="Сохранить", command=self.save).pack(side=tk.LEFT, padx=5)
        ttk.Button(dialog_btn_frame, text="Отмена", command=self.dialog.destroy).pack(side=tk.LEFT, padx=5)

        self.dialog.wait_window()

    def refresh_list(self):
        """Обновление списка"""
        self.listbox.delete(0, tk.END)
        for emp in self.employees:
            self.listbox.insert(tk.END, emp)

    def add_employee(self):
        """Добавление сотрудника"""
        name = simpledialog.askstring("Добавить сотрудника", "ФИО сотрудника:", parent=self.dialog)
        if name and name.strip():
            self.employees.append(name.strip())
            self.refresh_list()

    def edit_employee(self):
        """Редактирование сотрудника"""
        selection = self.listbox.curselection()
        if not selection:
            messagebox.showwarning("Внимание", "Выберите сотрудника")
            return

        idx = selection[0]
        current_name = self.employees[idx]

        name = simpledialog.askstring(
            "Редактировать сотрудника",
            "ФИО сотрудника:",
            initialvalue=current_name,
            parent=self.dialog
        )
        if name and name.strip():
            self.employees[idx] = name.strip()
            self.refresh_list()

    def delete_employee(self):
        """Удаление сотрудника"""
        selection = self.listbox.curselection()
        if not selection:
            messagebox.showwarning("Внимание", "Выберите сотрудника")
            return

        idx = selection[0]
        if messagebox.askyesno("Подтверждение", f"Удалить сотрудника '{self.employees[idx]}'?"):
            del self.employees[idx]
            self.refresh_list()

    def save(self):
        """Сохранение изменений"""
        self.result = self.employees
        self.dialog.destroy()


class SettingsDialog:
    """Диалог настроек приложения"""

    def __init__(self, parent, config):
        self.result = None
        self.config = config.copy()

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Настройки")
        self.dialog.geometry("500x250")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        # Центрирование
        self.dialog.update_idletasks()
        x = (self.dialog.winfo_screenwidth() - 500) // 2
        y = (self.dialog.winfo_screenheight() - 250) // 2
        self.dialog.geometry(f"+{x}+{y}")

        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="Настройки приложения", font=('Segoe UI', 11, 'bold')).pack(pady=(0, 20))

        # Путь к данным
        ttk.Label(main_frame, text="Папка данных:").pack(anchor='w')

        path_frame = ttk.Frame(main_frame)
        path_frame.pack(fill=tk.X, pady=5)

        self.path_var = tk.StringVar(value=self.config.get('data_directory', ''))
        path_entry = ttk.Entry(path_frame, textvariable=self.path_var, state='readonly')
        path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        ttk.Button(path_frame, text="Обзор...", command=self.browse_directory).pack(side=tk.LEFT, padx=(5, 0))

        # Информация
        info_text = (
            "\nВнимание: Изменение папки данных требует перезапуска программы.\n"
            "Существующие данные не будут перенесены автоматически."
        )
        ttk.Label(main_frame, text=info_text, foreground='#666', wraplength=450).pack(pady=10)

        # Кнопки
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(pady=20)

        ttk.Button(btn_frame, text="Сохранить", command=self.save).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="Отмена", command=self.dialog.destroy).pack(side=tk.LEFT, padx=10)

        self.dialog.wait_window()

    def browse_directory(self):
        """Выбор папки"""
        directory = filedialog.askdirectory(
            title="Выберите папку для данных",
            initialdir=self.path_var.get()
        )
        if directory:
            self.path_var.set(directory)

    def save(self):
        """Сохранение настроек"""
        new_dir = self.path_var.get()
        if not new_dir or not os.path.exists(new_dir):
            messagebox.showwarning("Внимание", "Выберите существующую папку")
            return

        self.config['data_directory'] = new_dir
        self.config['flash_drives_file'] = os.path.join(new_dir, 'flash_drives.json')
        self.config['employees_file'] = os.path.join(new_dir, 'employees.json')
        self.config['photos_directory'] = os.path.join(new_dir, 'photos')

        # Создание папки для фото если нужно
        os.makedirs(self.config['photos_directory'], exist_ok=True)

        self.result = self.config
        self.dialog.destroy()


def main():
    root = tk.Tk()
    app = FlashGiveApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
