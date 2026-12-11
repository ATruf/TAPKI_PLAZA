import csv
import io
import re

from . import orders
from .config import PARTS
from .models import normalize_order_description
UNKNOWN = 'Не указано'
DETAIL_LABELS = ('Подошва', 'Стелька', 'Верх', 'Цвет подошвы', 'Цвет стельки', 'Цвет верха')

#Достаем из строки заказа названия деталей и цвета
def order_design(row):
    description = ''
    if row['description']:
        description = row['description']
    #На всякий случай парсим старое текстовое описание, если в колонках пусто
    _, legacy = normalize_order_description(description)

    parts = []
    for key in PARTS:
        variants = PARTS[key]
        index = row[key]
        # Если индекс в базе кривой или его нет — берем из старого описания
        if type(index) is not int or index < 0 or index >= len(variants):
            index = legacy[key]
        if index is not None:
            parts.append(variants[index])
        else:
            parts.append(UNKNOWN)

    #   Ищем цвета в тексте описания (типа "подошва #FFFFFF")
    colors = {}
    matches = re.findall(r'(подошва|стелька|верх)\s+(#[0-9a-f]{6})(?![0-9a-f])', description, re.IGNORECASE)
    for part, color in matches:
        colors[part.lower()] = color.upper()

    #Склеиваем в один список: сначала 3 детали, потом 3 цвета
    result = []
    for p in parts:
        result.append(p)

    for part_name in ('подошва', 'стелька', 'верх'):
        if part_name in colors:
            result.append(colors[part_name])
        else:
            result.append(UNKNOWN)

    return tuple(result)


#Собираем всю статистику по завершенным заказам
def build_report(rows):
    details = []
    #берем в отчет только завершенные заказы
    for row in rows:
        if row['status'] == orders.COMPLETED:
            item = {
                'id': row['id'],
                'order_no': row['order_no'],
                'status': row['status'],
                'size': row['size'],
                'price_cents': row['price_cents'],
                'design': order_design(row),
            }
            details.append(item)

    # Считаем среднюю цену по тем заказам, где она указана
    prices = []
    for row in details:
        if row['price_cents'] is not None:
            prices.append(row['price_cents'])

    average = None
    if len(prices) > 0:
        total_sum = sum(prices)
        count_prices = len(prices)
        average = total_sum // count_prices
        #математическое округление копеек (если остаток >= половины)
        if (total_sum % count_prices) * 2 >= count_prices:
            average += 1

    popularity = []
    breakdown = []
    part_variants = list(PARTS.values())

    #проходимся по всем 6 характеристикам (3 детали + 3 цвета) и считаем, что брали чаще
    for index in range(len(DETAIL_LABELS)):
        label = DETAIL_LABELS[index]
        counts = {}
        for row in details:
            val = row['design'][index]
            counts[val] = counts.get(val, 0) + 1

        #Для деталей идем строго по списку из конфига (чтобы вывести даже те, где 0 заказов)
        if index < len(PARTS):
            for variant in part_variants[index]:
                c = counts.get(variant, 0)
                popularity.append((f'{label} · {variant}', c))
                breakdown.append((label, variant, c))

            if counts.get(UNKNOWN, 0) > 0:
                popularity.append((f'{label} · {UNKNOWN}', counts[UNKNOWN]))
                breakdown.append((label, UNKNOWN, counts[UNKNOWN]))
        else:
            #Для цветов сортируем от самых частых к редким через обычный словарь
            color_items = list(counts.items())
            color_items.sort(key=lambda x: x[1], reverse=True)
            for value, count in color_items:
                breakdown.append((label, value, count))

    #считаем статистику по размерам обуви
    sizes = {}
    for row in details:
        s = row['size']
        sizes[s] = sizes.get(s, 0) + 1

    for size in orders.SIZES:
        breakdown.append(('Размер', size, sizes.get(size, 0)))

    #СЧитаем, какие полные комбинации (весь дизайн целиком) заказывали чаще всего
    combo_counts = {}
    for row in details:
        d = row['design']
        combo_counts[d] = combo_counts.get(d, 0) + 1

    combinations = list(combo_counts.items())
    combinations.sort(key=lambda x: x[1], reverse=True)

    #Сортируем популярность деталей от большего к меньшему
    popularity.sort(key=lambda x: x[1], reverse=True)

    return {
        'details': details,
        'total': len(rows),
        'completed_count': len(details),
        'cancelled_count': sum(row['status'] == orders.CANCELLED for row in rows),
        'priced_count': len(prices),
        'average': average,
        'popularity': popularity,
        'breakdown': breakdown,
        'combinations': combinations,
    }


#переводим цену из копеек в нормальные рубли с запятой (например, 150050 ----- "1500,50")
def rubles(cents):
    if cents is None:
        return ''
    whole = cents // 100
    fraction = cents % 100
    return f'{whole},{fraction:02d}'


#Делаем готовый CSV-файл для скачивания (utf-8-sig нужен, чтобы Excel не ломал русские буквы)
def report_csv(report):
    output = io.StringIO(newline='')
    writer = csv.writer(output, delimiter=';', lineterminator='\r\n')

    #олбщая сводка сверху файла
    writer.writerow(['Статистика заказов TAPKI PLAZA'])
    writer.writerow(['Показатель', 'Значение'])
    writer.writerow(['Завершённых заказов', report['completed_count']])
    writer.writerow(['Заказов с ценой', report['priced_count']])
    writer.writerow(['Средняя цена завершённого заказа, руб.', rubles(report['average'])])
    writer.writerow(['В статистику входят только завершённые заказы'])
    writer.writerow([])

    #Таблица по деталям, цветам и размерам
    writer.writerow(['Популярность деталей, цветов и размеров'])
    writer.writerow(['Категория', 'Вариант', 'Количество заказов'])
    for item in report['breakdown']:
        writer.writerow(item)

    #nаблица популярных сочетаний
    writer.writerow([])
    writer.writerow(['Популярность комбинаций дизайна'])
    writer.writerow(['Подошва', 'Стелька', 'Верх', 'Цвет подошвы', 'Цвет стельки', 'Цвет верха', 'Количество заказов'])
    for design, count in report['combinations']:
        row_data = list(design) + [count]
        writer.writerow(row_data)

    #gодробный список всех завершенных заказов в самом низу
    writer.writerow([])
    writer.writerow(['Завершённые заказы'])
    writer.writerow(['Номер заказа', 'Номер заказа покупателя', 'Статус', 'Размер', 'Подошва', 'Стелька', 'Верх', 'Цвет подошвы', 'Цвет стельки', 'Цвет верха', 'Цена, руб.'])
    for row in report['details']:
        status = row['status']
        if status not in orders.STATUSES:
            status = UNKNOWN

        line = [row['id'], row['order_no'], status, row['size']] + list(row['design']) + [rubles(row['price_cents'])]
        writer.writerow(line)

    return output.getvalue().encode('utf-8-sig')
