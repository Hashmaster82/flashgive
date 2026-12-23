"""Акты выдачи и возврата, QR-этикетки и аналитические отчёты."""

import os
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from excel_io import report_rows
from inventory import DATE_FORMAT
from settings import atomic_write


def fonts():
    folder = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    for name, filename in [('FG', 'arial.ttf'), ('FGB', 'arialbd.ttf')]:
        if name not in pdfmetrics.getRegisteredFontNames():
            path = folder / filename
            if not path.exists():
                path = Path(__file__).parent / 'font' / 'ChakraPetch-Regular.ttf'
            pdfmetrics.registerFont(TTFont(name, str(path)))


def qr_data(number):
    output = BytesIO()
    qr = qrcode.QRCode(box_size=12, border=4, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(number)
    qr.make_image().save(output, format='PNG')
    return output.getvalue()


def fit(canvas, text, x, y, width, size=12, font='FG'):
    text = ' '.join(str(text).splitlines())
    size = min(size, size * width / max(1, pdfmetrics.stringWidth(text, font, size)))
    canvas.setFont(font, size)
    canvas.drawString(x, y, text)


def labels_pdf(path, drives):
    if not drives:
        raise ValueError('Выборка пуста')
    fonts()
    data = BytesIO()
    c = Canvas(data, pagesize=A4)
    c.setTitle('FlashGive • QR-этикетки')
    for i, drive in enumerate(drives):
        if i and i % 24 == 0:
            c.showPage()
        x = (12 + 62 * (i % 3)) * mm
        y = (276 - 33 * (i % 24 // 3) - 30) * mm
        c.setStrokeColor(colors.HexColor('#B9C8D8'))
        c.rect(x, y, 62*mm, 33*mm)
        number = drive['inventory_number']
        c.drawImage(ImageReader(BytesIO(qr_data(number))), x+mm, y+3*mm, 27*mm, 27*mm)
        fit(c, 'FlashGive', x+29*mm, y+22*mm, 30*mm, 8)
        fit(c, number, x+29*mm, y+15*mm, 30*mm, 12, 'FGB')
        fit(c, drive['name'], x+29*mm, y+9*mm, 30*mm, 9)
    c.save()
    atomic_write(path, data.getvalue())


def transfer_info(drive):
    if drive.get('issued_to'):
        event = next((e for e in reversed(drive.get('history', [])) if e['action'] == 'issued'), {})
        return ('Выдача', drive['issued_to'], drive.get('issued_date'), drive.get('due_date'),
                event.get('inventory_number', drive['inventory_number']), event.get('name', drive['name']))
    for event in reversed(drive.get('history', [])):
        if event['action'] == 'returned':
            return ('Возврат', event.get('from'), datetime.fromisoformat(event['date']).strftime(DATE_FORMAT),
                    event.get('due_date'), event.get('inventory_number', drive['inventory_number']),
                    event.get('name', drive['name']))
    raise ValueError('У выбранной флешки нет активной выдачи или зарегистрированного возврата.')


def act_pdf(path, drive, organization='', officer=''):
    kind, person, when, deadline, number, name = transfer_info(drive)
    fonts()
    data = BytesIO()
    c = Canvas(data, pagesize=A4)
    c.setTitle(f'Акт приёма-передачи • {number}')
    left, width = 20*mm, 170*mm
    c.setFillColor(colors.HexColor('#162D48'))
    fit(c, organization or 'Организация ______________________________________', left, 765, 380)
    c.drawImage(ImageReader(BytesIO(qr_data(number))), 457, 716, 80, 80)
    fit(c, 'Акт приёма-передачи USB-накопителя', left, 674, width, 21, 'FGB')
    fit(c, f"{kind}     /     {when or '________________'}", left, 644, width, 13)
    officer = officer or '________________________________'
    sender, receiver = (officer, person) if kind == 'Выдача' else (person, officer)
    fields = [('Передал', sender), ('Принял', receiver), ('Инвентарный номер', number),
              ('Наименование', name), ('Количество', '1 шт.'), ('Срок возврата', deadline or 'Не установлен')]
    for i, (label, value) in enumerate(fields):
        y = 590 - 34*i
        c.setStrokeColor(colors.HexColor('#C6D1DE'))
        c.line(left, y-10, left+width, y-10)
        fit(c, label, left, y, 148, 11)
        fit(c, value or '________________', left+155, y, width-155, 12, 'FGB')
    fit(c, 'Состояние накопителя и замечания', left, 370, width, 12, 'FGB')
    for y in (335, 305, 275):
        c.line(left, y, left+width, y)
    fit(c, 'Подписями стороны подтверждают передачу и получение накопителя.', left, 230, width, 11)
    for y, label, value in [(170, 'Передал', sender), (110, 'Принял', receiver)]:
        fit(c, label, left, y, 80, 12, 'FGB')
        fit(c, '_________________', left+88, y, 130)
        fit(c, value or '_________________', left+230, y, width-230)
    c.save()
    atomic_write(path, data.getvalue())


def report_pdf(path, drives, title, scope):
    fonts()
    rows = report_rows(drives)[title]
    data = BytesIO()
    doc = SimpleDocTemplate(data, pagesize=landscape(A4), leftMargin=36, rightMargin=36,
                            topMargin=50, bottomMargin=44, title=title)
    def page(c, doc):
        c.setFillColor(colors.HexColor('#415777'))
        fit(c, f'FlashGive    /    {title}    /    {date.today():%d.%m.%Y}', 42, 565, 600, 10, 'FGB')
        fit(c, f'Страница {doc.page}', 700, 23, 100, 9)
    def paragraph(value, size=10, header=False):
        if isinstance(value, datetime):
            value = value.strftime('%d.%m.%Y %H:%M')
        return Paragraph(escape(str(value)), ParagraphStyle('cell', fontName='FGB' if header else 'FG',
                         fontSize=size, leading=size+4, textColor=colors.white if header else colors.HexColor('#172D49')))
    story = [paragraph(title, 20), Spacer(1, 8), paragraph(f'{scope} • Флешек в выборке — {len(drives)}'),
             Spacer(1, 14)]
    if len(rows) == 1:
        story.append(paragraph('Для выбранных флешек нет записей.'))
    else:
        table = Table([[paragraph(v, header=i == 0) for v in row] for i, row in enumerate(rows)],
                      repeatRows=1, colWidths=[(doc.width-12)/len(rows[0])]*len(rows[0]))
        table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#19375D')),
                                   ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.HexColor('#EDF4FC'), colors.white]),
                                   ('VALIGN',(0,0),(-1,-1),'MIDDLE'),
                                   ('TOPPADDING',(0,0),(-1,-1),6), ('BOTTOMPADDING',(0,0),(-1,-1),6)]))
        story.append(table)
    doc.build(story, onFirstPage=page, onLaterPages=page)
    atomic_write(path, data.getvalue())
