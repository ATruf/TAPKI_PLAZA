import csv
import io
import re
from collections import Counter

from . import orders
from .config import PARTS
from .models import normalize_order_description

UNKNOWN = 'Не указано'
DETAIL_LABELS = ('Подошва', 'Стелька', 'Верх', 'Цвет подошвы', 'Цвет стельки', 'Цвет верха')


def order_design(row):
    description = row['description'] or ''
    _, legacy = normalize_order_description(description)
    parts = []
    for key, variants in PARTS.items():
        index = row[key]
        if type(index) is not int or not 0 <= index < len(variants):
            index = legacy[key]
        parts.append(variants[index] if index is not None else UNKNOWN)
    colors = {}
    for part, color in re.findall(r'(подошва|стелька|верх)\s+(#[0-9a-f]{6})(?![0-9a-f])', description, re.IGNORECASE):
        colors[part.casefold()] = color.upper()
    return (*parts, *(colors.get(part, UNKNOWN) for part in ('подошва', 'стелька', 'верх')))


def build_report(rows):
    details = [
        {
            'id': row['id'], 'order_no': row['order_no'], 'status': row['status'],
            'size': row['size'], 'price_cents': row['price_cents'], 'design': order_design(row),
        }
        for row in rows
    ]
    active = [row for row in details if row['status'] != orders.CANCELLED]
    prices = [row['price_cents'] for row in active if row['status'] in orders.AGREED_PRICE_STATUSES
              and row['price_cents'] is not None]
    average = None
    if prices:
        average, remainder = divmod(sum(prices), len(prices))
        if remainder * 2 >= len(prices):
            average += 1
    popularity = []
    breakdown = []
    part_variants = tuple(PARTS.values())
    for index, label in enumerate(DETAIL_LABELS):
        counts = Counter(row['design'][index] for row in active)
        if index < len(PARTS):
            for variant in part_variants[index]:
                popularity.append((f'{label} · {variant}', counts[variant]))
                breakdown.append((label, variant, counts[variant]))
            if counts[UNKNOWN]:
                popularity.append((f'{label} · {UNKNOWN}', counts[UNKNOWN]))
                breakdown.append((label, UNKNOWN, counts[UNKNOWN]))
        else:
            breakdown.extend((label, value, count) for value, count in counts.most_common())
    sizes = Counter(row['size'] for row in active)
    breakdown.extend(('Размер', size, sizes[size]) for size in orders.SIZES)
    combinations = Counter(row['design'] for row in active)
    return {
        'details': details, 'total': len(details), 'active_count': len(active),
        'cancelled_count': len(details) - len(active),
        'completed_count': sum(row['status'] == orders.COMPLETED for row in active),
        'priced_count': len(prices), 'average': average,
        'popularity': sorted(popularity, key=lambda pair: pair[1], reverse=True),
        'breakdown': breakdown, 'combinations': combinations.most_common(),
    }


def rubles(cents):
    if cents is None:
        return ''
    whole, fraction = divmod(cents, 100)
    return f'{whole},{fraction:02d}'


def report_csv(report):
    output = io.StringIO(newline='')
    writer = csv.writer(output, delimiter=';', lineterminator='\r\n')
    writer.writerows([
        ['Статистика заказов TAPKI PLAZA'],
        ['Показатель', 'Значение'],
        ['Всего заказов', report['total']],
        ['Неотменённых заказов', report['active_count']],
        ['Завершённых заказов', report['completed_count']],
        ['Отменённых заказов', report['cancelled_count']],
        ['Заказов с согласованной ценой', report['priced_count']],
        ['Средняя согласованная цена заказа, руб.', rubles(report['average'])],
        ['В популярности учитываются все неотменённые заказы. Средняя цена только по согласованным ценам'],
        [],
        ['Популярность деталей, цветов и размеров'],
        ['Категория', 'Вариант', 'Количество заказов'],
    ])
    writer.writerows(report['breakdown'])
    writer.writerows([[], ['Популярность комбинаций дизайна'], [*DETAIL_LABELS, 'Количество заказов']])
    writer.writerows([*design, count] for design, count in report['combinations'])
    writer.writerows([[], ['Все заказы (включая отменённые)'],
                      ['ID заказа', 'Номер заказа покупателя', 'Статус', 'Размер', *DETAIL_LABELS, 'Цена, руб.']])
    for row in report['details']:
        status = row['status'] if row['status'] in orders.STATUSES else UNKNOWN
        writer.writerow([row['id'], row['order_no'], status, row['size'], *row['design'], rubles(row['price_cents'])])
    return output.getvalue().encode('utf-8-sig')
