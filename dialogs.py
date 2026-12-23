"""Диалоги карточек, сотрудников и выбора базы."""

import os
import tkinter as tk
import uuid
from datetime import datetime
from tkinter import ttk, filedialog, messagebox, simpledialog

from PIL import Image, ImageTk

from operations import history_rows, person_label, holder
from inventory import STOCK, ISSUED, STATES, DATE_FORMAT, state, display_status, due_date, edit_state


def show_dialog(dialog):
    """Размер окна зависит от содержимого и масштаба экрана."""
    dialog.update_idletasks()
    x = max(0, (dialog.winfo_screenwidth() - dialog.winfo_reqwidth()) // 2)
    y = max(0, (dialog.winfo_screenheight() - dialog.winfo_reqheight()) // 2 - 20)
    dialog.geometry(f"+{x}+{y}")
    dialog.wait_window()


class FlashDriveDialog:
    """Диалог добавления/редактирования флешки"""

    def __init__(self, parent, title, config, employees, data=None, drives=()):
        self.result = None
        self.config = config
        self.employees = employees
        self.photo_file = None

        self.dialog = tk.Toplevel(parent)
        self.dialog.title(title)
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text=title, font=('Segoe UI', 12, 'bold')).grid(
            row=0, column=0, columnspan=2, pady=(0, 20)
        )

        row = 1

        current = data or {}
        self.taken = {d['inventory_number'].casefold() for d in drives if d.get('id') != current.get('id')}
        ttk.Label(main_frame, text="Инв. № (пусто — авто)").grid(row=row, column=0, sticky='w')
        self.number = tk.StringVar(value=current.get('inventory_number', ''))
        ttk.Entry(main_frame, textvariable=self.number, width=40).grid(row=row, column=1, pady=3)
        row += 1
        ttk.Label(main_frame, text="Статус").grid(row=row, column=0, sticky='w')
        self.status = tk.StringVar(value=state(current))
        choices = [v for v in STATES if v != (STOCK if current.get('issued_to') else ISSUED)]
        ttk.Combobox(main_frame, textvariable=self.status, values=choices, state='readonly',
                     width=38).grid(row=row, column=1, pady=3)
        row += 1
        self.deadline = tk.StringVar(value=current.get('due_date', ''))
        if current.get('issued_to'):
            ttk.Label(main_frame, text="Вернуть до (ДД.ММ.ГГГГ)").grid(row=row, column=0, sticky='w')
            ttk.Entry(main_frame, textvariable=self.deadline, width=40).grid(row=row, column=1, pady=3)
            row += 1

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
        self.comment_text = tk.Text(main_frame, width=30, height=3)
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
        btn_frame.grid(row=row, column=0, columnspan=2, pady=6)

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
        show_dialog(self.dialog)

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
                with Image.open(filepath) as source:
                    img = source.copy()
                img.thumbnail((110, 110))
                photo = ImageTk.PhotoImage(img)
                self.preview_label.config(image=photo)
                self.preview_label.image = photo
        except Exception as e:
            print(f"Ошибка загрузки превью: {e}")

    def process_photo(self, filepath):
        """Обработка и сохранение фото (сжатие до 768px)"""
        try:
            with Image.open(filepath) as source:
                img = source.copy()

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
            with open(save_path, 'xb') as output:
                try:
                    img.save(output, 'JPEG', quality=82, optimize=True)
                except Exception:
                    output.close()
                    os.remove(save_path)
                    raise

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
            **(self.data or {}),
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

        number = self.number.get().strip()
        if number.casefold() in self.taken:
            messagebox.showwarning("Инвентарный номер", "Этот номер уже занят", parent=self.dialog)
            return
        result['inventory_number'] = number
        status = self.status.get()
        if result['issued_to'] and status != ISSUED:
            if not messagebox.askyesno("Завершение выдачи",
                    f"Установить статус «{status}» и закрыть выдачу? Получатель останется в истории.",
                    parent=self.dialog):
                return
        try:
            edit_state(result, status, self.deadline.get().strip())
        except ValueError as exc:
            messagebox.showwarning("Срок возврата", str(exc), parent=self.dialog)
            return

        # Обработка фото
        if self.photo_file:
            photo_filename = self.process_photo(self.photo_file)
            if not photo_filename:
                return
            result['photo'] = photo_filename

        self.result = result
        self.dialog.destroy()


class IssueDialog:
    """Диалог выдачи флешки сотруднику"""

    def __init__(self, parent, employees, count=1, link=False):
        self.result = None
        self.people = list(employees.items())
        title = "Привязать сотрудника" if link else f"Выдать флешки • {count} шт."

        self.dialog = tk.Toplevel(parent)
        self.dialog.title(title)
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text=title, font=('Segoe UI', 11, 'bold')).pack(pady=(0, 20))

        ttk.Label(main_frame, text="Выберите сотрудника:").pack(anchor='w')

        self.employee_var = tk.StringVar()
        self.employee_combo = ttk.Combobox(main_frame, textvariable=self.employee_var, values=[person_label(name, key) for key, name in self.people], state='readonly', width=35)
        self.employee_combo.pack(pady=10, fill=tk.X)

        if employees:
            self.employee_combo.current(0)
        self.deadline = tk.StringVar()
        if not link:
            ttk.Label(main_frame, text="Вернуть до (ДД.ММ.ГГГГ, необязательно)").pack(anchor='w')
            ttk.Entry(main_frame, textvariable=self.deadline).pack(fill=tk.X, pady=(4, 0))

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(pady=20)

        ttk.Button(btn_frame, text="Привязать" if link else "Выдать", command=self.save).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="Отмена", command=self.dialog.destroy).pack(side=tk.LEFT, padx=10)

        show_dialog(self.dialog)

    def save(self):
        """Сохранение выдачи"""
        index = self.employee_combo.current()
        if index < 0:
            messagebox.showwarning("Внимание", "Выберите сотрудника")
            return

        try:
            deadline = due_date(self.deadline.get().strip(), datetime.now().strftime(DATE_FORMAT))
        except ValueError as exc:
            messagebox.showwarning("Срок возврата", str(exc), parent=self.dialog)
            return
        self.result = self.people[index], deadline
        self.dialog.destroy()


class DetailsDialog:
    """Диалог просмотра детальной информации о флешке"""

    def __init__(self, parent, drive, config):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title(f"Детали: {drive.get('name', '')}")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Фото
        if drive.get('photo'):
            photo_path = os.path.join(config['photos_directory'], drive['photo'])
            try:
                if os.path.exists(photo_path):
                    img = Image.open(photo_path)
                    img.thumbnail((130, 130))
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
            ("Инв. номер:", drive.get('inventory_number', '')),
            ("Вернуть до:", drive.get('due_date') or '—'),
            ("Название:", drive.get('name', '')),
            ("Дата поступления:", drive.get('arrival_date', '')),
            ("Цена:", drive.get('price', '')),
            ("Продавец:", drive.get('seller', '')),
            ("Статус:", display_status(drive)),
            ("Кому выдана:", holder(drive) or "—"),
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

        ttk.Button(main_frame, text=f"Вся история ({len(drive.get('history', []))})",
                   command=lambda: HistoryDialog(self.dialog, [drive])).pack(pady=5)
        ttk.Button(main_frame, text="Закрыть", command=self.dialog.destroy).pack(pady=10)
        show_dialog(self.dialog)


class EmployeesDialog:
    """Диалог управления списком сотрудников"""

    def __init__(self, parent, employees):
        self.result = None
        self.employees = list(employees.items())

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Управление сотрудниками")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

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

        show_dialog(self.dialog)

    def refresh_list(self):
        """Обновление списка"""
        self.listbox.delete(0, tk.END)
        for key, name in self.employees:
            self.listbox.insert(tk.END, person_label(name, key) if key else f"{name} · новый")

    def add_employee(self):
        """Добавление сотрудника"""
        name = simpledialog.askstring("Добавить сотрудника", "ФИО сотрудника:", parent=self.dialog)
        if name and name.strip():
            self.employees.append((None, name.strip()))
            self.refresh_list()

    def edit_employee(self):
        """Редактирование сотрудника"""
        selection = self.listbox.curselection()
        if not selection:
            messagebox.showwarning("Внимание", "Выберите сотрудника")
            return

        idx = selection[0]
        key, current_name = self.employees[idx]

        name = simpledialog.askstring(
            "Редактировать сотрудника",
            "ФИО сотрудника:",
            initialvalue=current_name,
            parent=self.dialog
        )
        if name and name.strip():
            self.employees[idx] = (key, name.strip())
            self.refresh_list()

    def delete_employee(self):
        """Удаление сотрудника"""
        selection = self.listbox.curselection()
        if not selection:
            messagebox.showwarning("Внимание", "Выберите сотрудника")
            return

        idx = selection[0]
        if messagebox.askyesno("Подтверждение", f"Удалить сотрудника '{self.employees[idx][1]}'?"):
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
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="Настройки приложения", font=('Segoe UI', 11, 'bold')).pack(pady=(0, 20))

        # Путь к данным
        ttk.Label(main_frame, text="Папка данных:").pack(anchor='w')

        path_frame = ttk.Frame(main_frame)
        path_frame.pack(fill=tk.X, pady=5)

        self.path_var = tk.StringVar(value=self.config.get('data_directory', ''))
        path_entry = ttk.Entry(path_frame, textvariable=self.path_var, width=42, state='readonly')
        path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        ttk.Button(path_frame, text="Обзор...", command=self.browse_directory).pack(side=tk.LEFT, padx=(5, 0))

        # Информация
        info_text = (
            "\nВнимание: Выбранная база откроется сразу после сохранения.\n"
            "Существующие данные не будут перенесены автоматически."
        )
        ttk.Label(main_frame, text=info_text, style="Muted.TLabel", wraplength=450).pack(pady=10)

        # Кнопки
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(pady=20)

        ttk.Button(btn_frame, text="Сохранить", command=self.save).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="Отмена", command=self.dialog.destroy).pack(side=tk.LEFT, padx=10)

        show_dialog(self.dialog)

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
        if not new_dir or not os.path.isdir(new_dir):
            messagebox.showwarning("Внимание", "Выберите существующую папку")
            return

        self.result = new_dir
        self.dialog.destroy()


class HistoryDialog:
    """Все операции по одной карточке, выборке или всему реестру."""

    def __init__(self, parent, drives, title='История операций'):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title(title)
        self.dialog.transient(parent)
        self.dialog.grab_set()
        frame = ttk.Frame(self.dialog, padding=14)
        frame.pack(fill='both', expand=True)
        frame.rowconfigure(1, weight=1)
        frame.columnconfigure(0, weight=1)
        bar = ttk.Frame(frame)
        bar.grid(row=0, column=0, sticky='ew', pady=(0, 10))
        ttk.Label(bar, text='Поиск по журналу').pack(side='left')
        self.query = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.query)
        entry.pack(side='left', expand=True, fill='x', padx=10)
        self.count = ttk.Label(bar)
        self.count.pack(side='right')
        columns = ('Дата и время', 'Инв. номер', 'Название', 'Операция', 'Сотрудник', 'Изменение', 'Вернуть до')
        self.table = ttk.Treeview(frame, show='headings', columns=columns, height=14)
        self.table.grid(row=1, column=0, sticky='nsew')
        for col, width in zip(columns, (165, 120, 160, 165, 210, 200, 110)):
            self.table.heading(col, text=col, anchor='w')
            self.table.column(col, width=width, minwidth=width)
        vertical = ttk.Scrollbar(frame, orient='vertical', command=self.table.yview)
        horizontal = ttk.Scrollbar(frame, orient='horizontal', command=self.table.xview)
        vertical.grid(row=1, column=1, sticky='ns')
        horizontal.grid(row=2, column=0, sticky='ew')
        self.table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.rows = [(row[0].strftime('%d.%m.%Y %H:%M:%S'), *row[1:]) for row in history_rows(drives)]
        self.query.trace_add('write', self.refresh)
        self.refresh()
        self.dialog.bind('<Escape>', lambda event: self.dialog.destroy())
        entry.focus_set()
        self.dialog.geometry(f"{min(1180, parent.winfo_screenwidth()-70)}x{min(610, parent.winfo_screenheight()-100)}")
        show_dialog(self.dialog)
        if isinstance(parent, tk.Toplevel) and parent.winfo_exists():
            parent.grab_set()

    def refresh(self, *_):
        query = self.query.get().strip().casefold()
        self.table.delete(*self.table.get_children())
        count = 0
        for row in self.rows:
            if query in ' '.join(map(str, row)).casefold():
                self.table.insert('', 'end', values=row)
                count += 1
        self.count.configure(text=f'Операций {count} из {len(self.rows)}')
