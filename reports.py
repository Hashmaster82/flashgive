"""Экспорт реестра."""

from inventory import display_status, OVERDUE
from operations import holder

import csv
import os
from tkinter import filedialog, messagebox


def export_csv(drives, status_label):
    """Экспорт данных в CSV"""
    path = filedialog.asksaveasfilename(
        defaultextension='.csv',
        filetypes=[('CSV файлы', '*.csv'), ('Все файлы', '*.*')],
        title='Экспорт в CSV'
    )
    if not path:
        return

    try:
        fields = ['inventory_number', 'status', 'due_date', 'name', 'arrival_date', 'price', 'seller', 'issued_to', 'issued_date', 'comment', 'employee_id']
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(dict(d, status=display_status(d)) for d in drives)
        status_label.config(text=f'Экспортировано записей: {len(drives)}')
        messagebox.showinfo("Успех", f"Данные экспортированы в:\n{path}")
    except Exception as e:
        messagebox.showerror("Ошибка", f"Не удалось экспортировать данные:\n{e}")


def export_pdf(drives, status_label):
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
        font_path = os.path.join(os.environ.get('WINDIR', 'C:/Windows'), 'Fonts', 'arial.ttf')
        if not os.path.isfile(font_path):
            font_path = os.path.join(os.path.dirname(__file__), 'font', 'ChakraPetch-Regular.ttf')
        if not os.path.exists(font_path):
            messagebox.showerror("Ошибка", f"Файл шрифта не найден:\n{font_path}\n\nПоложите шрифт в папку 'font'")
            return

        pdfmetrics.registerFont(TTFont('RegistryFont', font_path))

        # Создание PDF
        doc = SimpleDocTemplate(os.fspath(path), pagesize=landscape(A4),
                                leftMargin=10*mm, rightMargin=10*mm,
                                topMargin=15*mm, bottomMargin=15*mm)

        elements = []
        styles = getSampleStyleSheet()

        # Заголовок
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontName='RegistryFont',
            fontSize=16,
            textColor=colors.HexColor('#1E222E'),
            spaceAfter=12,
            alignment=1  # Центр
        )

        title = Paragraph("Реестр USB флешек FlashGive", title_style)
        elements.append(title)
        elements.append(Spacer(1, 10*mm))

        # Таблица данных
        data = [['Инв. номер', 'Название', 'Дата', 'Цена', 'Продавец', 'Кому выдана', 'Дата выдачи', 'Вернуть до', 'Статус']]

        for i, drive in enumerate(drives, 1):
            status = display_status(drive)
            row = [
                drive.get('inventory_number', ''),
                drive.get('name', ''),
                drive.get('arrival_date', ''),
                drive.get('price', ''),
                drive.get('seller', ''),
                holder(drive),
                drive.get('issued_date', ''),
                drive.get('due_date', ''), status
            ]
            data.append(row)

        # Стили таблицы
        table = Table(data, repeatRows=1, colWidths=[30*mm, 38*mm, 24*mm, 18*mm, 32*mm, 42*mm, 25*mm, 25*mm, 32*mm])
        table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'RegistryFont'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1E222E')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F5F5F5')])
        ]))

        for i, row in enumerate(data[1:], 1):
            if row[-1] == OVERDUE:
                table.setStyle(TableStyle([('BACKGROUND', (0, i), (-1, i), colors.HexColor('#ffe2e5'))]))
        elements.append(table)

        # Сборка PDF
        doc.build(elements)

        status_label.config(text=f'Экспортировано в PDF: {len(drives)} записей')
        messagebox.showinfo("Успех", f"PDF создан:\n{path}")

    except ImportError:
        messagebox.showerror("Ошибка", "Библиотека reportlab не установлена.\n\nУстановите: pip install reportlab")
    except Exception as e:
        messagebox.showerror("Ошибка", f"Не удалось создать PDF:\n{e}")
