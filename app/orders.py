import re
#для точныфх расчетов
from decimal import Decimal

#Словарь с адесами точек
PICKUP_POINTS = {'Россия': {'Москва': [('ул. Солнечная', '14, корп. 2', '37'),
                       ('ул. Липовая', '28, стр. 1', '56'),
                       ('Цветочный переулок', '9, корп. 3', '112')],
            'Санкт-Петербург': [('ул. Янтарная', '18, корп. 2', '45'),
                                ('ул. Лазурная', '32, стр. 1', '78'),
                                ('Северный переулок', '7, корп. 3', '104')],
            'Казань': [('ул. Берёзовая', '24, корп. 2', '36'),
                       ('ул. Озёрная', '16, стр. 1', '82'),
                       ('Лесной переулок', '11, корп. 3', '57')]},
 'Республика Беларусь': {'Минск': [('ул. Сосновая', '12, корп. 2', '48'),
                                   ('ул. Радужная', '35, корп. 1', '76'),
                                   ('Сиреневый переулок', '8, корп. 3', '19')],
                         'Гомель': [('ул. Кленовая', '17, корп. 2', '34'),
                                    ('ул. Луговая', '26, корп. 1', '59'),
                                    ('Речной переулок', '9, корп. 3', '81')],
                         'Могилёв': [('ул. Васильковая', '21, корп. 2', '43'),
                                     ('ул. Яблоневая', '38, корп. 1', '65'),
                                     ('Садовый переулок', '6, корп. 3', '27')]},
 'Казахстан': {'Алматы': [('ул. Абрикосовая', '25, корп. 2', '41'), ('ул. Горная', '36, корп. 1', '73'), ('Солнечный переулок', '12, корп. 3', '58')],
               'Астана': [('ул. Степная', '19, корп. 2', '47'), ('ул. Жемчужная', '34, корп. 1', '92'), ('Звёздный переулок', '8, корп. 3', '63')],
               'Актобе': [('ул. Сапфировая', '23, корп. 2', '46'), ('ул. Весенняя', '31, корп. 1', '84'), ('Тихий переулок', '14, корп. 3', '62')]}}
COUNTRIES = tuple(PICKUP_POINTS)

def pickup_options(country, city):
    return {f"г. {city}, {street}, д. {house}, кв. {apartment}": (street, house, apartment)
            for street, house, apartment in PICKUP_POINTS.get(country, {}).get(city, [])}

#Размеры обуви
SIZES = tuple(range(36, 46))

#Статусы заказа
NEW = 'Новый'
ACCEPTED = 'Заказ принят'
AWAITING_APPROVAL = 'Ожидает согласования цены'
PRICE_APPROVED = 'Цена согласована'
IN_PRODUCTION = 'В производстве'
SHIPPED = 'Отправлен'
COMPLETED = 'Завершён'
CANCELLED = 'Заказ отменён'

STATUSES = (NEW, ACCEPTED, AWAITING_APPROVAL, PRICE_APPROVED, IN_PRODUCTION, SHIPPED, COMPLETED, CANCELLED)
MANAGER_NEXT_STATUS = {
    NEW: ACCEPTED,
    PRICE_APPROVED: IN_PRODUCTION,
    IN_PRODUCTION: SHIPPED,
    SHIPPED: COMPLETED,
}
AGREED_PRICE_STATUSES = (PRICE_APPROVED, IN_PRODUCTION, SHIPPED, COMPLETED)

MAX_PRICE_CENTS = 9_999_999_999
PRICE_ERROR = 'Введи цену в рублях от 0,01 до 99 999 999,99, до двух знаков после запятой.'


#Валидация адресов
def validate_shipping(size, country, city, street, house, apartment):
    if type(size) is not int or size not in SIZES:
        raise ValueError('Выбери размер от 36 до 45.')
    if country not in COUNTRIES:
        raise ValueError('Выбери страну доставки из списка.')
    city, street, house, apartment = ((field or '').strip() for field in (city, street, house, apartment))
    if city not in PICKUP_POINTS[country]:
        raise ValueError('Выбери город из списка.')
    if (street, house, apartment) not in PICKUP_POINTS[country][city]:
        raise ValueError('Выбери пункт выдачи из списка.')
    address = f'{country}, {city}, {street}, дом {house}'
    if apartment:
        address += f', кв. {apartment}'
    return address, country, city, street, house, apartment

#Парсим цену
def parse_price(value: str) -> int:
    normalized = (value or '').strip().replace(',', '.')
    if not re.fullmatch(r'[0-9]{1,8}(?:\.[0-9]{1,2})?', normalized):
        raise ValueError(PRICE_ERROR)
    price_cents = int(Decimal(normalized) * 100)
    if price_cents == 0:
        raise ValueError(PRICE_ERROR)
    return price_cents

#Вывод цен
def format_price(price_cents: int) -> str:
    rubles, kopecks = divmod(price_cents, 100)
    rubles_display = f'{rubles:,}'.replace(',', '\u00a0')
    return f'{rubles_display},{kopecks:02d}\u00a0₽'
