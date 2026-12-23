"""Операции с выбранными карточками и представление журнала."""

from copy import deepcopy
from datetime import datetime

from inventory import DATE_FORMAT, ISSUED, STOCK, due_date, state


UNLINKED = 'Без привязки к ID'

ACTIONS = {'issued': 'Выдача', 'returned': 'Возврат', 'deadline': 'Изменение срока',
           'status': 'Изменение статуса', 'linked': 'Привязка ID'}


def person_label(name, key):
    return f'{name} · ID {key}' if key else name


def holder(drive):
    return person_label(drive.get('issued_to', ''), drive.get('employee_id'))


def transfer(drives, keys, recipient=None, deadline=''):
    keys = set(keys)
    selected = [d for d in drives if d['id'] in keys]
    required = STOCK if recipient else ISSUED
    if not keys or len(keys) != len(selected) or any(state(d) != required for d in selected):
        raise ValueError(f'Все выбранные флешки должны иметь статус «{required}»')
    now = datetime.now()
    today = now.strftime(DATE_FORMAT)
    if recipient:
        deadline = due_date(deadline, today)
    result = []
    for current in drives:
        if current['id'] not in keys:
            result.append(current)
            continue
        drive = deepcopy(current)
        event = dict(date=now.isoformat(), inventory_number=drive['inventory_number'], name=drive['name'])
        if recipient:
            key, name = recipient
            drive.update(issued_to=name, employee_id=key, issued_date=today, status=ISSUED, due_date=deadline)
            event.update(action='issued', to=name, employee_id=key, due_date=deadline)
        else:
            event.update(action='returned', due_date=drive.get('due_date', ''))
            event['from'] = drive['issued_to']
            if 'employee_id' in drive:
                event['employee_id'] = drive.pop('employee_id')
            drive.update(issued_to='', issued_date='', due_date='', status=STOCK)
        drive.setdefault('history', []).append(event)
        result.append(drive)
    return result


def link_holder(current, recipient):
    drive = deepcopy(current)
    key, name = recipient
    drive.setdefault('history', []).append(dict(action='linked', date=datetime.now().isoformat(),
        previous=drive['issued_to'], to=name, employee_id=key, inventory_number=drive['inventory_number'],
        name=drive['name']))
    drive.update(employee_id=key, issued_to=name)
    return drive


def history_rows(drives):
    rows = []
    for drive in drives:
        for event in reversed(drive.get('history', [])):
            when = datetime.fromisoformat(event['date']).replace(tzinfo=None)
            action = event['action']
            target = event.get('status') or {'issued': ISSUED, 'returned': STOCK}.get(action, '')
            deadline = event.get('due_date', '')
            if action == 'deadline':
                target = deadline or 'Без срока'
            previous = event.get('previous') or event.get('previous_due')
            if previous:
                target = f"{previous} → {event.get('to') or target}"
            rows.append((when, event.get('inventory_number', drive['inventory_number']),
                         event.get('name', drive['name']), ACTIONS.get(action, action),
                         person_label(event.get('to') or event.get('from', ''), event.get('employee_id')),
                         target, deadline))
    return sorted(rows, key=lambda row: row[0], reverse=True)
