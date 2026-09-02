#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FlashGive - Программа учёта USB флешек в организации
Автор: Matrix Agent
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from tkinter.scrolledtext import ScrolledText
from datetime import datetime
from PIL import Image, ImageTk
import json
import os
import shutil
import uuid
from pathlib import Path

# Путь к файлу конфигурации приложения
APP_CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".flashgive_config.json")


class FlashGiveApp:
    """Главный класс приложения FlashGive"""

    def __init__(self, root):
        self.root = root
        self.root.title("FlashGive - Учёт USB флешек")
        self.root.state('zoomed')  # Открытие на весь экран (Windows)

        # Данные
        self.config = {}
        self.flash_drives = []
        self.employees = []
        self.photo_cache = {}  # Кэш для отображения фото

        # Загрузка конфигурации или первичная настройка
        if not self.load_app_config():
            self.first_time_setup()
        else:
            self.load_all_data()

        # Создание интерфейса
        self.setup_ui()
        self.refresh_table()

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
        """Сохранение конфигурации приложения"""
        try:
            with open(APP_CONFIG_PATH, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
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
            except Exception as e:
                print(f"Ошибка загрузки флешек: {e}")
                self.flash_drives = []
        else:
            self.flash_drives = []

    def save_flash_drives(self):
        """Сохранение базы флешек"""
        filepath = self.config.get('flash_drives_file', '')
        if filepath:
            try:
                with open(filepath, 'w', encoding='utf-8') as f:
                    json.dump(self.flash_drives, f, ensure_ascii=False, indent=2)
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
        """Сохранение списка сотрудников"""
        filepath = self.config.get('employees_file', '')
        if filepath:
            try:
                with open(filepath, 'w', encoding='utf-8') as f:
                    json.dump(self.employees, f, ensure_ascii=False, indent=2)
            except Exception as e:
                messagebox.showerror("Ошибка", f"Не удалось сохранить сотрудников: {e}")

    def setup_ui(self):
        """Создание пользовательского интерфейса"""
        # Главный контейнер
        self.main_frame = ttk.Frame(self.root, padding="10")
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        # Заголовок
        title_frame = ttk.Frame(self.main_frame)
        title_frame.pack(fill=tk.X, pady=(0, 10))

        title_label = ttk.Label(
            title_frame,
            text="FlashGive - Учёт USB флешек",
            font=('Segoe UI', 18, 'bold')
        )
        title_label.pack(side=tk.LEFT)

        # Панель инструментов
        toolbar = ttk.Frame(self.main_frame)
        toolbar.pack(fill=tk.X, pady=(0, 10))

        ttk.Button(toolbar, text="Добавить флешку", command=self.add_flash_drive).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="Редактировать", command=self.edit_flash_drive).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="Удалить", command=self.delete_flash_drive).pack(side=tk.LEFT, padx=5)
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=10, fill=tk.Y)
        ttk.Button(toolbar, text="Выдать флешку", command=self.issue_flash_drive).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="Вернуть флешку", command=self.return_flash_drive).pack(side=tk.LEFT, padx=5)
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=10, fill=tk.Y)
        ttk.Button(toolbar, text="Сотрудники", command=self.manage_employees).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="Настройки", command=self.open_settings).pack(side=tk.LEFT, padx=5)

        # Поиск
        search_frame = ttk.Frame(toolbar)
        search_frame.pack(side=tk.RIGHT, padx=5)
        ttk.Label(search_frame, text="Поиск:").pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        self.search_var.trace('w', lambda *args: self.refresh_table())
        search_entry = ttk.Entry(search_frame, textvariable=self.search_var, width=30)
        search_entry.pack(side=tk.LEFT, padx=5)

        # Таблица с флешками
        table_frame = ttk.Frame(self.main_frame)
        table_frame.pack(fill=tk.BOTH, expand=True)

        # Настройка колонок
        columns = (
            'id', 'name', 'arrival_date', 'price', 'seller',
            'issued_to', 'issued_date', 'status', 'comment'
        )

        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=20)

        # Заголовки колонок
        self.tree.heading('id', text='№')
        self.tree.heading('name', text='Название')
        self.tree.heading('arrival_date', text='Дата поступления')
        self.tree.heading('price', text='Цена')
        self.tree.heading('seller', text='Продавец')
        self.tree.heading('issued_to', text='Кому выдана')
        self.tree.heading('issued_date', text='Дата выдачи')
        self.tree.heading('status', text='Статус')
        self.tree.heading('comment', text='Комментарий')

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
            self.tree.insert('', tk.END, values=(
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

    def add_flash_drive(self):
        """Добавление новой флешки"""
        dialog = FlashDriveDialog(self.root, "Добавить флешку", self.config, self.employees)
        if dialog.result:
            self.flash_drives.append(dialog.result)
            self.save_flash_drives()
            self.refresh_table()
            self.status_label.config(text=f"Добавлена флешка: {dialog.result['name']}")

    def edit_flash_drive(self):
        """Редактирование выбранной флешки"""
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Внимание", "Выберите флешку для редактирования")
            return

        item = self.tree.item(selection[0])
        idx = int(item['values'][0]) - 1

        if 0 <= idx < len(self.flash_drives):
            dialog = FlashDriveDialog(
                self.root, "Редактировать флешку",
                self.config, self.employees,
                self.flash_drives[idx]
            )
            if dialog.result:
                self.flash_drives[idx] = dialog.result
                self.save_flash_drives()
                self.refresh_table()
                self.status_label.config(text=f"Обновлена флешка: {dialog.result['name']}")

    def delete_flash_drive(self):
        """Удаление выбранной флешки"""
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Внимание", "Выберите флешку для удаления")
            return

        item = self.tree.item(selection[0])
        idx = int(item['values'][0]) - 1

        if 0 <= idx < len(self.flash_drives):
            drive = self.flash_drives[idx]
            if messagebox.askyesno("Подтверждение", f"Удалить флешку '{drive['name']}'?"):
                # Удаление фото если есть
                if drive.get('photo'):
                    photo_path = os.path.join(self.config['photos_directory'], drive['photo'])
                    if os.path.exists(photo_path):
                        try:
                            os.remove(photo_path)
                        except:
                            pass

                del self.flash_drives[idx]
                self.save_flash_drives()
                self.refresh_table()
                self.status_label.config(text=f"Удалена флешка: {drive['name']}")

    def issue_flash_drive(self):
        """Выдача флешки сотруднику"""
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Внимание", "Выберите флешку для выдачи")
            return

        item = self.tree.item(selection[0])
        idx = int(item['values'][0]) - 1

        if 0 <= idx < len(self.flash_drives):
            drive = self.flash_drives[idx]

            if drive.get('issued_to'):
                messagebox.showwarning("Внимание", f"Флешка уже выдана: {drive['issued_to']}")
                return

            if not self.employees:
                messagebox.showwarning("Внимание", "Список сотрудников пуст. Добавьте сотрудников в меню 'Сотрудники'.")
                return

            dialog = IssueDialog(self.root, self.employees)
            if dialog.result:
                drive['issued_to'] = dialog.result['employee']
                drive['issued_date'] = dialog.result['date']
                self.save_flash_drives()
                self.refresh_table()
                self.status_label.config(text=f"Флешка '{drive['name']}' выдана: {dialog.result['employee']}")

    def return_flash_drive(self):
        """Возврат флешки на склад"""
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Внимание", "Выберите флешку для возврата")
            return

        item = self.tree.item(selection[0])
        idx = int(item['values'][0]) - 1

        if 0 <= idx < len(self.flash_drives):
            drive = self.flash_drives[idx]

            if not drive.get('issued_to'):
                messagebox.showwarning("Внимание", "Флешка не была выдана")
                return

            if messagebox.askyesno("Подтверждение", f"Вернуть флешку '{drive['name']}' от {drive['issued_to']}?"):
                drive['issued_to'] = ''
                drive['issued_date'] = ''
                self.save_flash_drives()
                self.refresh_table()
                self.status_label.config(text=f"Флешка '{drive['name']}' возвращена на склад")

    def view_flash_drive_details(self, event):
        """Просмотр деталей флешки"""
        selection = self.tree.selection()
        if not selection:
            return

        item = self.tree.item(selection[0])
        idx = int(item['values'][0]) - 1

        if 0 <= idx < len(self.flash_drives):
            drive = self.flash_drives[idx]
            DetailsDialog(self.root, drive, self.config)

    def manage_employees(self):
        """Управление списком сотрудников"""
        dialog = EmployeesDialog(self.root, self.employees)
        if dialog.result is not None:
            self.employees = dialog.result
            self.save_employees()

    def open_settings(self):
        """Открытие окна настроек"""
        dialog = SettingsDialog(self.root, self.config)
        if dialog.result:
            old_config = self.config.copy()
            self.config = dialog.result
            self.save_app_config()

            # Если изменилась директория, перезагрузить данные
            if old_config.get('data_directory') != self.config.get('data_directory'):
                # Создание папки для фото в новой директории
                os.makedirs(self.config['photos_directory'], exist_ok=True)
                self.load_all_data()
                self.refresh_table()

            self.status_label.config(text="Настройки сохранены")


class FlashDriveDialog:
    """Диалог добавления/редактирования флешки"""

    def __init__(self, parent, title, config, employees, data=None):
        self.result = None
        self.config = config
        self.employees = employees
        self.photo_file = None
        self.existing_photo = data.get('photo') if data else None

        self.dialog = tk.Toplevel(parent)
        self.dialog.title(title)
        self.dialog.geometry("500x550")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        # Центрирование окна
        self.dialog.update_idletasks()
        x = (self.dialog.winfo_screenwidth() - 500) // 2
        y = (self.dialog.winfo_screenheight() - 550) // 2
        self.dialog.geometry(f"+{x}+{y}")

        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Поля формы
        row = 0

        ttk.Label(main_frame, text="Название флешки:*").grid(row=row, column=0, sticky='w', pady=5)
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

            # Уменьшение цветовой палитры (конвертация в 8-bit)
            img = img.quantize(colors=256).convert('RGB')

            # Генерация уникального имени файла
            filename = f"{uuid.uuid4().hex[:12]}.jpg"
            save_path = os.path.join(self.config['photos_directory'], filename)

            # Сохранение с оптимизацией
            img.save(save_path, 'JPEG', quality=80, optimize=True)

            return filename
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось обработать фото: {e}")
            return None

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

        # Обработка фото
        photo_filename = self.existing_photo
        if self.photo_file:
            new_photo = self.process_photo(self.photo_file)
            if new_photo:
                # Удаление старого фото если было
                if self.existing_photo:
                    old_path = os.path.join(self.config['photos_directory'], self.existing_photo)
                    if os.path.exists(old_path):
                        try:
                            os.remove(old_path)
                        except:
                            pass
                photo_filename = new_photo

        self.result = {
            'id': self.data.get('id') if self.data else str(uuid.uuid4()),
            'name': name,
            'arrival_date': date,
            'price': self.price_entry.get().strip(),
            'seller': self.seller_entry.get().strip(),
            'comment': self.comment_text.get('1.0', tk.END).strip(),
            'photo': photo_filename,
            'issued_to': self.data.get('issued_to', '') if self.data else '',
            'issued_date': self.data.get('issued_date', '') if self.data else ''
        }

        self.dialog.destroy()


class IssueDialog:
    """Диалог выдачи флешки"""

    def __init__(self, parent, employees):
        self.result = None

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Выдача флешки")
        self.dialog.geometry("350x180")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        # Центрирование
        self.dialog.update_idletasks()
        x = (self.dialog.winfo_screenwidth() - 350) // 2
        y = (self.dialog.winfo_screenheight() - 180) // 2
        self.dialog.geometry(f"+{x}+{y}")

        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="Сотрудник:").grid(row=0, column=0, sticky='w', pady=10)
        self.employee_combo = ttk.Combobox(main_frame, values=employees, width=25, state='readonly')
        self.employee_combo.grid(row=0, column=1, pady=10, padx=10)
        if employees:
            self.employee_combo.current(0)

        ttk.Label(main_frame, text="Дата выдачи:").grid(row=1, column=0, sticky='w', pady=10)
        self.date_entry = ttk.Entry(main_frame, width=28)
        self.date_entry.insert(0, datetime.now().strftime("%d.%m.%Y"))
        self.date_entry.grid(row=1, column=1, pady=10, padx=10)

        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=2, column=0, columnspan=2, pady=20)

        ttk.Button(btn_frame, text="Выдать", command=self.save).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="Отмена", command=self.dialog.destroy).pack(side=tk.LEFT, padx=10)

        self.dialog.wait_window()

    def save(self):
        """Сохранение выдачи"""
        employee = self.employee_combo.get()
        date = self.date_entry.get().strip()

        if not employee:
            messagebox.showwarning("Внимание", "Выберите сотрудника")
            return

        if not date:
            messagebox.showwarning("Внимание", "Введите дату выдачи")
            return

        self.result = {'employee': employee, 'date': date}
        self.dialog.destroy()


class DetailsDialog:
    """Диалог просмотра деталей флешки"""

    def __init__(self, parent, drive, config):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title(f"Флешка: {drive['name']}")
        self.dialog.geometry("450x500")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)

        # Центрирование
        self.dialog.update_idletasks()
        x = (self.dialog.winfo_screenwidth() - 450) // 2
        y = (self.dialog.winfo_screenheight() - 500) // 2
        self.dialog.geometry(f"+{x}+{y}")

        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Фото
        if drive.get('photo'):
            photo_path = os.path.join(config['photos_directory'], drive['photo'])
            if os.path.exists(photo_path):
                try:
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
        """Сохранение списка"""
        self.result = self.employees
        self.dialog.destroy()


class SettingsDialog:
    """Диалог настроек"""

    def __init__(self, parent, config):
        self.result = None
        self.config = config.copy()

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Настройки")
        self.dialog.geometry("550x250")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        # Центрирование
        self.dialog.update_idletasks()
        x = (self.dialog.winfo_screenwidth() - 550) // 2
        y = (self.dialog.winfo_screenheight() - 250) // 2
        self.dialog.geometry(f"+{x}+{y}")

        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="Папка с данными:").grid(row=0, column=0, sticky='w', pady=10)

        path_frame = ttk.Frame(main_frame)
        path_frame.grid(row=0, column=1, pady=10, padx=10, sticky='w')

        self.path_entry = ttk.Entry(path_frame, width=40)
        self.path_entry.insert(0, config.get('data_directory', ''))
        self.path_entry.pack(side=tk.LEFT)

        ttk.Button(path_frame, text="Обзор...", command=self.browse_directory).pack(side=tk.LEFT, padx=5)

        # Информация о файлах
        info_frame = ttk.LabelFrame(main_frame, text="Файлы данных", padding="10")
        info_frame.grid(row=1, column=0, columnspan=2, pady=10, sticky='ew')

        ttk.Label(info_frame, text=f"База флешек: flash_drives.json").pack(anchor='w')
        ttk.Label(info_frame, text=f"Сотрудники: employees.json").pack(anchor='w')
        ttk.Label(info_frame, text=f"Фотографии: папка 'photos'").pack(anchor='w')

        # Кнопки
        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=2, column=0, columnspan=2, pady=20)

        ttk.Button(btn_frame, text="Сохранить", command=self.save).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="Отмена", command=self.dialog.destroy).pack(side=tk.LEFT, padx=10)

        self.dialog.wait_window()

    def browse_directory(self):
        """Выбор папки"""
        directory = filedialog.askdirectory(
            title="Выберите папку для данных",
            initialdir=self.config.get('data_directory', '')
        )
        if directory:
            self.path_entry.delete(0, tk.END)
            self.path_entry.insert(0, directory)

    def save(self):
        """Сохранение настроек"""
        data_dir = self.path_entry.get().strip()

        if not data_dir:
            messagebox.showwarning("Внимание", "Укажите папку для данных")
            return

        if not os.path.exists(data_dir):
            if messagebox.askyesno("Вопрос", "Папка не существует. Создать?"):
                try:
                    os.makedirs(data_dir)
                except Exception as e:
                    messagebox.showerror("Ошибка", f"Не удалось создать папку: {e}")
                    return
            else:
                return

        self.result = {
            'data_directory': data_dir,
            'flash_drives_file': os.path.join(data_dir, 'flash_drives.json'),
            'employees_file': os.path.join(data_dir, 'employees.json'),
            'photos_directory': os.path.join(data_dir, 'photos')
        }

        self.dialog.destroy()


def main():
    """Точка входа в приложение"""
    root = tk.Tk()

    # Настройка стиля
    style = ttk.Style()
    style.theme_use('clam')

    app = FlashGiveApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
