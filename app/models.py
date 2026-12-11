# Берём названия деталей из конфига
from .config import PARTS


PART_LABELS = {
    'sole_idx': 'Подошва',
    'insole_idx': 'стелька',
    'print_idx': 'след',
    'upper_idx': 'верх',
}

PART_FIELDS = {label.casefold(): key for key, label in PART_LABELS.items()}


# Переводим индексы деталей в текст для заказа
def describe_design(design):
    sole = PARTS['sole_idx'][design['sole_idx']]
    insole = PARTS['insole_idx'][design['insole_idx']]
    upper = PARTS['upper_idx'][design['upper_idx']]

    text = f'Подошва: {sole}; стелька: {insole}'
    if 'print_idx' in PARTS and 'print_idx' in design:
        print_name = PARTS['print_idx'][design['print_idx']]
        text += f'; след: {print_name}'

    sole_color = design['sole_color']
    bed_color = design['bed_color']
    upper_color = design['upper_color']

    text += (
        f'; верх: {upper}; цвета: подошва {sole_color}, '
        f'стелька {bed_color}, верх {upper_color}'
    )
    return text


# Находим индексы деталей по их названиям из текущего конфига
def normalize_order_description(description):
    fields = (description or '').split(';')
    indices = dict.fromkeys(PARTS)

    for position, field in enumerate(fields):
        label, separator, value = field.partition(':')
        key = PART_FIELDS.get(label.strip().casefold())
        if not separator or key not in PARTS:
            continue

        name = value.strip().casefold()
        for index, variant in enumerate(PARTS[key]):
            if name == variant.casefold():
                indices[key] = index
                indent = field[:len(field) - len(field.lstrip())]
                fields[position] = f'{indent}{PART_LABELS[key]}: {variant}'
                break

    return ';'.join(fields), indices


# Собираем адрес из полей заказа
def format_order_address(order):
    order = dict(order)
    country = (order.get('country') or '').strip()
    city = (order.get('city') or '').strip()
    street = (order.get('street') or '').strip()
    house = (order.get('house') or '').strip()
    apartment = (order.get('apartment') or '').strip()

    parts = [country, city, street]
    if house:
        parts.append('дом ' + house)
    if apartment:
        parts.append('кв. ' + apartment)

    address = ', '.join(part for part in parts if part)
    if address:
        return address

    return (order.get('address') or '').strip() or 'Адрес не указан'
