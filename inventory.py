"""Правила учёта флешек и сроков выдачи."""

from datetime import date, datetime

STOCK = 'На складе'
ISSUED = 'Выдана'
LOST = 'Утеряна'
FAULTY = 'Неисправна'
RETIRED = 'Списана'
OVERDUE = 'Просрочена'
STATES = (STOCK, ISSUED, LOST, FAULTY, RETIRED)
DATE_FORMAT = '%d.%m.%Y'


def state(drive):
    return ISSUED if drive.get('issued_to') else drive.get('status', STOCK)


def due_date(text, issued_date=''):
    if not text:
        return ''
    if not isinstance(text, str):
        raise ValueError('Некорректный срок возврата')
    try:
        deadline = datetime.strptime(text, DATE_FORMAT).date()
    except ValueError:
        raise ValueError('Укажите срок возврата в формате ДД.ММ.ГГГГ') from None
    if issued_date:
        for fmt in (DATE_FORMAT, '%Y-%m-%d', '%d/%m/%Y'):
            try:
                issued = datetime.strptime(issued_date, fmt).date()
            except ValueError:
                continue
            if deadline < issued:
                raise ValueError('Срок возврата не может быть раньше даты выдачи')
            break
    return deadline.strftime(DATE_FORMAT)


def display_status(drive, today=None):
    status = state(drive)
    if status == ISSUED and drive.get('due_date'):
        if datetime.strptime(drive['due_date'], DATE_FORMAT).date() < (today or date.today()):
            return OVERDUE
    return status


def prepare_inventory(drives, counter):
    used = set()
    for drive in drives:
        number = drive.get('inventory_number', '')
        if not isinstance(number, str):
            raise ValueError('Инвентарный номер должен быть строкой')
        number = number.strip()
        if number:
            if number.casefold() in used:
                raise ValueError(f'Инвентарный номер {number} уже занят')
            used.add(number.casefold())
            drive['inventory_number'] = number
        status = state(drive)
        if status not in STATES or drive.get('status', status) != status or (
                status == ISSUED and not drive.get('issued_to')):
            raise ValueError('Статус не соответствует выдаче')
        if drive.get('due_date'):
            if status != ISSUED:
                raise ValueError('Срок возврата доступен только для выданной флешки')
            drive['due_date'] = due_date(drive['due_date'], drive.get('issued_date'))
    for drive in drives:
        if not drive.get('inventory_number', '').strip():
            while f'usb-{counter:04d}' in used:
                counter += 1
            drive['inventory_number'] = f'USB-{counter:04d}'
            counter += 1
    return counter


def edit_state(drive, status, deadline):
    previous = state(drive)
    old_due = drive.get('due_date', '')
    if status == ISSUED:
        deadline = due_date(deadline, drive.get('issued_date'))
    else:
        deadline = ''
    if status == previous and deadline == old_due:
        return
    event = dict(date=datetime.now().isoformat(), due_date=deadline, previous_due=old_due)
    if drive.get('employee_id'):
        event['employee_id'] = drive['employee_id']
    if drive.get('issued_to'):
        event['from'] = drive['issued_to']
    if status != previous:
        event.update(action='status', previous=previous, status=status)
        if drive.get('issued_to'):
            drive.pop('employee_id', None)
            drive.update(issued_to='', issued_date='')
        drive['status'] = status
    else:
        event['action'] = 'deadline'
    drive['due_date'] = deadline
    drive['history'] = [*drive.get('history', []), event]
