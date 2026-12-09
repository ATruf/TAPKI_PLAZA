#Из конфига заберем части обуви для обработки
from .config import PARTS

# Переводим индексы деталей в нормальный текст для заказа
def describe_design(design):
    sole = PARTS['sole_idx'][design['sole_idx']]
    insole = PARTS['insole_idx'][design['insole_idx']]
    print_name = PARTS['print_idx'][design['print_idx']]
    upper = PARTS['upper_idx'][design['upper_idx']]

    c1 = design['sole_color']
    c2 = design['bed_color']
    c3 = design['upper_color']

    text = f"Подошва: {sole}; стелька: {insole}; след: {print_name}; верх: {upper}; цвета: {c1}, {c2}, {c3}"
    return text


# Собираем адрес доставки из полей заказа
def format_order_address(order):
    # Достаем поля, если они вообще есть в заказе

    country = ''
    if 'country' in order.keys() and order['country']:
        country = order['country'].strip()


    city = ''
    if 'city' in order.keys() and order['city']:
        city = order['city'].strip()


    street = ''
    if 'street' in order.keys() and order['street']:
        street = order['street'].strip()


    house = ''
    if 'house' in order.keys() and order['house']:
        house = order['house'].strip()

    apartment = ''
    if 'apartment' in order.keys() and order['apartment']:
        apartment = order['apartment'].strip()
    # Если хоть что-то из нового адреса заполнено — склеиваем по частям
    if country != '' or city != '' or street != '' or house != '' or apartment != '':
        parts = []

        if country != '':
            parts.append(country)
        if city != '':
            parts.append(city)
        if street != '':

            parts.append(street)
        if house != '':
            parts.append('дом ' + house)
        if apartment != '':
            parts.append('кв. ' + apartment)

        return ', '.join(parts)

    # Иначе берем старое поле address (для старых заказов)
    if order['address']:
        return order['address'].strip()
    return 'Адрес не указан'
