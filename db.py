import aiosqlite

from . import orders
from .analytics import build_report
from .config import COLORS, DB_PATH


class DuplicateTemplateName(Exception):
    pass


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(f'''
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
                name_key TEXT NOT NULL,
                sole_idx INTEGER NOT NULL,
                insole_idx INTEGER NOT NULL,
                upper_idx INTEGER NOT NULL,
                sole_color TEXT NOT NULL DEFAULT '{COLORS["sole_color"]}',
                bed_color TEXT NOT NULL DEFAULT '{COLORS["bed_color"]}',
                upper_color TEXT NOT NULL DEFAULT '{COLORS["upper_color"]}',
                UNIQUE(user_id, name_key)
            );
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                order_no INTEGER NOT NULL,
                description TEXT NOT NULL,
                size INTEGER NOT NULL,
                address TEXT NOT NULL,
                country TEXT NOT NULL DEFAULT '',
                city TEXT NOT NULL DEFAULT '',
                street TEXT NOT NULL DEFAULT '',
                house TEXT NOT NULL DEFAULT '',
                apartment TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL,
                price_cents INTEGER,
                sole_idx INTEGER NOT NULL,
                insole_idx INTEGER NOT NULL,
                upper_idx INTEGER NOT NULL,
                UNIQUE(user_id, order_no)
            );
        ''')


async def select_rows(sql, parameters=()):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        return await db.execute_fetchall(sql, parameters)


async def execute_sql(sql, parameters=(), *, return_rowcount=False):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(sql, parameters)
        await db.commit()
        return cursor.rowcount if return_rowcount else cursor.lastrowid


async def update_order(sql, parameters):
    """Выполняет UPDATE заказа. True, если строка действительно изменилась."""
    return await execute_sql(sql, parameters, return_rowcount=True) == 1


async def create_template(user_id: int, name: str, design: dict) -> int | None:
    name = ' '.join(name.split())
    try:
        return await execute_sql(
            """INSERT INTO templates
               (user_id, name, name_key, sole_idx, insole_idx, upper_idx, sole_color, bed_color, upper_color)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, name, name.casefold(),
             design['sole_idx'], design['insole_idx'], design['upper_idx'],
             design['sole_color'], design['bed_color'], design['upper_color']),
        )
    except aiosqlite.IntegrityError:
        raise DuplicateTemplateName(name)


async def create_order(
    user_id: int, description: str, size: int,
    country: str, city: str, street: str, house: str, apartment: str = '',
    *, design: dict,
) -> int:
    shipping = orders.validate_shipping(size, country, city, street, house, apartment)
    # Номер заказа считается прямо в INSERT, поэтому два заказа одновременно не получат один номер.
    order_id = await execute_sql(
        """INSERT INTO orders
           (user_id, order_no, description, size, address, country, city, street, house, apartment, status,
            sole_idx, insole_idx, upper_idx)
           SELECT ?, COALESCE(MAX(order_no), 0) + 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
           FROM orders WHERE user_id=?""",
        (user_id, description, size, *shipping, orders.NEW,
         design['sole_idx'], design['insole_idx'], design['upper_idx'], user_id),
    )
    rows = await select_rows('SELECT order_no FROM orders WHERE id=?', (order_id,))
    return list(rows)[0]['order_no']


async def update_order_details(
    user_id: int, order_no: int, size: int,
    country: str, city: str, street: str, house: str, apartment: str = '',
) -> bool:
    shipping = orders.validate_shipping(size, country, city, street, house, apartment)
    return await update_order(
        """UPDATE orders SET size=?, address=?, country=?, city=?, street=?, house=?, apartment=?
           WHERE user_id=? AND order_no=? AND status=?""",
        (size, *shipping, user_id, order_no, orders.NEW),
    )


async def update_order_status(order_id: int, status: str, actor_user_id=None) -> bool:
    if status == orders.CANCELLED:
        return await update_order(
            'UPDATE orders SET status=? WHERE id=? AND status NOT IN (?, ?)',
            (status, order_id, orders.COMPLETED, orders.CANCELLED),
        )
    for old_status, new_status in orders.MANAGER_NEXT_STATUS.items():
        if new_status == status:
            return await update_order(
                'UPDATE orders SET status=? WHERE id=? AND status=?',
                (status, order_id, old_status),
            )
    raise ValueError('Недопустимый статус заказа.')


async def offer_order_price(order_id: int, price_cents: int, actor_user_id=None) -> bool:
    if type(price_cents) is not int or not 1 <= price_cents <= orders.MAX_PRICE_CENTS:
        raise ValueError(orders.PRICE_ERROR)
    return await update_order(
        'UPDATE orders SET price_cents=?, status=? WHERE id=? AND status=? AND price_cents IS NULL',
        (price_cents, orders.AWAITING_APPROVAL, order_id, orders.ACCEPTED),
    )


async def respond_to_order_price(user_id: int, order_id: int, price_cents: int, agree: bool) -> bool:
    status = orders.PRICE_APPROVED if agree else orders.CANCELLED
    return await update_order(
        'UPDATE orders SET status=? WHERE id=? AND user_id=? AND status=? AND price_cents=?',
        (status, order_id, user_id, orders.AWAITING_APPROVAL, price_cents),
    )


async def get_order_report(actor_user_id=None):
    rows = await select_rows(
        """SELECT id, order_no, status, price_cents, size, description, sole_idx, insole_idx, upper_idx
           FROM orders ORDER BY id DESC"""
    )
    return build_report(rows)
