import aiosqlite  # асинхронная работа с SQLite

from . import orders  # статусы заказов, правила переходов и предел цены
from .analytics import build_report  # собираем отчёт из записей заказов
from .config import DB_PATH  # путь к файлу базы
from .models import format_order_address  #красиво собираем полный адрес из отдельных частей


# ошибка при попытке сохранить шаблон с уже занятым у клиента именем
class DuplicateTemplateName(Exception):  # свой тип исключения на основе Exception
    pass



async def init_db():  # создаём таблицы users, templates и orders, если их ещё нет
    async with aiosqlite.connect(DB_PATH) as db:  # открываем соединение с базой под именем db
        await db.executescript('''
            CREATE TABLE IF NOT EXISTS users (  
                id INTEGER PRIMARY KEY, 
                login TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user'
            );
            CREATE TABLE IF NOT EXISTS templates (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                name_key TEXT NOT NULL,  -- имя в нижнем регистре для проверки совпадений
                sole_idx INTEGER NOT NULL,
                insole_idx INTEGER NOT NULL,
                upper_idx INTEGER NOT NULL,
                sole_color TEXT NOT NULL,
                bed_color TEXT NOT NULL,
                upper_color TEXT NOT NULL,
                UNIQUE(user_id, name_key)  -- в одном аккаунте имена шаблонов уникальны
            );
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                order_no INTEGER NOT NULL,
                description TEXT NOT NULL,
                size INTEGER NOT NULL,
                address TEXT NOT NULL,
                country TEXT NOT NULL,
                city TEXT NOT NULL,
                street TEXT NOT NULL,
                house TEXT NOT NULL,
                apartment TEXT NOT NULL,
                status TEXT NOT NULL,
                price_cents INTEGER,
                sole_idx INTEGER NOT NULL,
                insole_idx INTEGER NOT NULL,
                upper_idx INTEGER NOT NULL,
                UNIQUE(user_id, order_no)  -- личный номер order_no уникален у клиента, общий id использует менеджер
            );
        ''')


async def select_rows(sql, parameters=()):  # читаем строки результата запроса
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row  # можно брать значения по имени колонки, например row['id']
        return await db.execute_fetchall(sql, parameters)  # выполняем запрос с параметрами и возвращаем все строки результата


async def execute_sql(sql, parameters=()):  # выполняем SQL-команду записи
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(sql, parameters)  # выполняем запрос и получаем курсор
        await db.commit()  # сохраняем изменения в базе
        return cursor.lastrowid  # после INSERT возвращаем ID добавленной строки


async def execute_update(sql, parameters):  # выполняем UPDATE и возвращаем число затронутых строк
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(sql, parameters)  # выполняем UPDATE и получаем курсор
        await db.commit()
        return cursor.rowcount  # возвращаем число затронутых строк


async def insert_return(sql, parameters):  # выполняем INSERT с RETURNING
    async with aiosqlite.connect(DB_PATH) as db:
        rows = await db.execute_fetchall(sql, parameters)
        await db.commit()
        return rows  # возвращаем строки, которые выдал RETURNING


async def create_template(user_id: int, name: str, design: dict) -> int:  # сохраняем шаблон и возвращаем его ID
    name = ' '.join(name.split())  # убираем лишние пробелы из имени
    rows = await insert_return(
        """INSERT INTO templates
           (user_id, name, name_key, sole_idx, insole_idx, upper_idx, sole_color, bed_color, upper_color)
           VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(user_id, name_key) DO NOTHING  -- пропускаем вставку, если имя у этого клиента уже занято
           RETURNING id""",  # SQLite назначает ID и возвращает его в результате запроса
        (user_id, name, name.lower(),
         design['sole_idx'], design['insole_idx'], design['upper_idx'],
         design['sole_color'], design['bed_color'], design['upper_color']),
    )
    if not rows:
        raise DuplicateTemplateName(name)  # вставка пропущена из-за совпадения имени
    return rows[0][0]  # берём ID из первой колонки первой строки


def shipping_values(country, city, street, house, apartment):  # собираем полный адрес и его части в одном кортеже
    address = format_order_address({
        'country': country,
        'city': city,
        'street': street,
        'house': house,
        'apartment': apartment,
    })
    return address, country, city, street, house, apartment  # сначала полный адрес, затем его части в порядке колонок SQL



async def create_order(
    user_id: int, description: str, size: int,
    country: str, city: str, street: str, house: str, apartment: str,
    design: dict,
) -> int:
    rows = await select_rows('SELECT COUNT(*) FROM orders WHERE user_id=?', (user_id,))  # считаем заказы этого клиента
    order_no = rows[0][0] + 1  # личный номер равен количеству его заказов плюс один

    address, country, city, street, house, apartment = shipping_values(
        country, city, street, house, apartment
    )  # распаковываем полный адрес и его части

    await execute_sql(
        """INSERT INTO orders
           (user_id, order_no, description, size, address, country, city, street, house, apartment,
            status, sole_idx, insole_idx, upper_idx)  -- колонки, в которые записываем данные заказа
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            user_id, order_no, description, size, address, country, city, street, house, apartment,
            orders.NEW, design['sole_idx'], design['insole_idx'], design['upper_idx'],
        ),
    )  # сохраняем заказ со статусом «Новый»
    return order_no  # возвращаем личный номер заказа клиента



async def update_order_details(  # меняем размер и адрес нового заказа клиента
    user_id: int, order_no: int, size: int,
    country: str, city: str, street: str, house: str, apartment: str,
):
    shipping = shipping_values(country, city, street, house, apartment)
    return await execute_update(
        """UPDATE orders SET size=?, address=?, country=?, city=?, street=?, house=?, apartment=?
           WHERE user_id=? AND order_no=? AND status=?""",
        (size, *shipping, user_id, order_no, orders.NEW),  # поля для записи, затем владелец, личный номер и статус «Новый»
    )


async def update_order_status(order_id: int, status: str, actor_user_id: int):
    # Менеджер может отменить любой заказ, кроме завершённого или уже отменённого.
    if status == orders.CANCELLED:
        return await execute_update(
            """UPDATE orders SET status=? WHERE id=? AND status NOT IN (?, ?)
               AND EXISTS (SELECT 1 FROM users WHERE id=? AND role='manager')""",
            (status, order_id, orders.COMPLETED, orders.CANCELLED, actor_user_id),
        )

    # Для смены статуса у заказа должен быть предыдущий статус из правил.
    for old_status, new_status in orders.MANAGER_NEXT_STATUS.items():
        if new_status == status:
            return await execute_update(
                """UPDATE orders SET status=? WHERE id=? AND status=?
                   AND EXISTS (SELECT 1 FROM users WHERE id=? AND role='manager')""",
                (status, order_id, old_status, actor_user_id),
            )
    return 0


async def offer_order_price(order_id: int, price_cents: int, actor_user_id: int):
    # Цена хранится в копейках и должна быть целым числом в допустимых пределах.
    if type(price_cents) is not int or not 1 <= price_cents <= orders.MAX_PRICE_CENTS:
        raise ValueError(orders.PRICE_ERROR)
    # Менеджер может предложить цену один раз, пока заказ в статусе «Принят».
    return await execute_update(
        """UPDATE orders SET price_cents=?, status=? WHERE id=? AND status=? AND price_cents IS NULL
           AND EXISTS (SELECT 1 FROM users WHERE id=? AND role='manager')""",
        (price_cents, orders.AWAITING_APPROVAL, order_id, orders.ACCEPTED, actor_user_id),
    )


async def respond_to_order_price(user_id: int, order_id: int, price_cents: int, agree: bool):  # записываем ответ клиента на предложенную цену
    status = orders.PRICE_APPROVED if agree else orders.CANCELLED
    return await execute_update(
        'UPDATE orders SET status=? WHERE id=? AND user_id=? AND status=? AND price_cents=?',
        (status, order_id, user_id, orders.AWAITING_APPROVAL, price_cents),
    )  # меняем статус своего заказа, если он ещё ждёт ответа на цену


async def get_order_report(actor_user_id: int):
    # Сначала проверяем роль, чтобы отличить отказ в доступе от пустого отчёта.
    manager = await select_rows(
        "SELECT id FROM users WHERE id=? AND role='manager'",
        (actor_user_id,),
    )
    if not manager:
        raise PermissionError('Статистика доступна только менеджеру.')

    # Проверяем роль и при чтении заказов: она могла измениться между запросами.
    rows = await select_rows(
        """SELECT id, order_no, status, price_cents, size,
                  description, sole_idx, insole_idx, upper_idx
           FROM orders
           WHERE EXISTS (SELECT 1 FROM users WHERE id=? AND role='manager')
           ORDER BY id DESC""",
        (actor_user_id,),
    )
    return build_report(rows)
