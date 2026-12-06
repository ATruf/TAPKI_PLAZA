import os
import unicodedata
from contextlib import asynccontextmanager

import aiosqlite

from . import orders
from .config import COLORS, DB_PATH, PARTS
from .models import normalize_order_description
from .validation import validate_login, validate_password


class DuplicateTemplateName(Exception):
    pass


def normalize_template_name(name: str) -> tuple[str, str]:
    display_name = ' '.join(unicodedata.normalize('NFKC', name).split())
    return display_name, display_name.casefold()


async def add_missing_columns(db, table, definitions):
    existing = {row[1] for row in await db.execute_fetchall(f'PRAGMA table_info({table})')}
    for column, definition in definitions.items():
        if column not in existing:
            await db.execute(f'ALTER TABLE {table} ADD COLUMN {column} {definition}')
    return existing


async def migrate_templates(db):
    existing = await add_missing_columns(db, 'templates', {
        'name_key': "TEXT NOT NULL DEFAULT ''",
        **{key: f"TEXT NOT NULL DEFAULT '{color}'" for key, color in COLORS.items()},
    })
    if 'print_idx' in existing:
        await db.execute('ALTER TABLE templates DROP COLUMN print_idx')

    await db.execute('DROP INDEX IF EXISTS uq_templates_user_name')
    seen = {}
    rows = await db.execute_fetchall('SELECT id,user_id,name,name_key FROM templates ORDER BY user_id,id')
    for template_id, user_id, old_name, old_key in rows:
        name, key = normalize_template_name(old_name or '')
        name, key = name or 'Шаблон', key or 'шаблон'
        used = seen.setdefault(user_id, set())
        base = name[:52].rstrip()
        suffix = 2
        while key in used:
            name = f'{base} ({suffix})'
            key = name.casefold()
            suffix += 1
        used.add(key)
        if (name, key) != (old_name, old_key):
            await db.execute('UPDATE templates SET name=?,name_key=? WHERE id=?', (name, key, template_id))


async def migrate_orders(db):
    await add_missing_columns(db, 'orders', {
        'order_no': 'INTEGER',
        **{key: "TEXT NOT NULL DEFAULT ''" for key in ('country', 'city', 'street', 'house', 'apartment')},
        'price_cents': 'INTEGER CHECK(price_cents > 0)',
        **dict.fromkeys(PARTS, 'INTEGER'),
    })
    rows = await db.execute_fetchall('SELECT id,description,sole_idx,insole_idx,upper_idx FROM orders')
    for order_id, description, *indices in rows:
        updated_description, parts = normalize_order_description(description)
        updated_indices = [
            index if type(index) is int and 0 <= index < len(PARTS[key]) else parts[key]
            for key, index in zip(PARTS, indices)
        ]
        if updated_description != description or updated_indices != indices:
            await db.execute(
                'UPDATE orders SET description=?,sole_idx=?,insole_idx=?,upper_idx=? WHERE id=?',
                (updated_description, *updated_indices, order_id),
            )

    await db.executemany(
        'UPDATE orders SET status=? WHERE status=?',
        ((orders.ACCEPTED, 'Подтверждён'), (orders.CANCELLED, 'Отменён')),
    )
    numbers = await db.execute_fetchall('SELECT id,user_id,order_no FROM orders ORDER BY user_id,id')
    user_numbers = {(user_id, number) for _, user_id, number in numbers}
    from_global_ids = (
        len({user_id for _, user_id, _ in numbers}) > 1
        and all(order_id == number for order_id, _, number in numbers)
    )
    if from_global_ids or len(user_numbers) != len(numbers) or any(
        number is None or number < 1 for _, number in user_numbers
    ):
        await db.execute('DROP INDEX IF EXISTS uq_orders_user_no')
        counters = {}
        for order_id, user_id, _ in numbers:
            counters[user_id] = counters.get(user_id, 0) + 1
            await db.execute('UPDATE orders SET order_no=? WHERE id=?', (counters[user_id], order_id))


async def configure_manager(db):
    login = os.environ.get('TAPKI_MANAGER_LOGIN', '').strip()
    password = os.environ.get('TAPKI_MANAGER_PASSWORD', '')
    if not login or not password:
        return
    if error := validate_password(password):
        raise ValueError(f'TAPKI_MANAGER_PASSWORD: {error}')
    if await db.execute_fetchall('SELECT id FROM users WHERE login=?', (login,)):
        await db.execute("UPDATE users SET role='manager' WHERE login=? AND role!='manager'", (login,))
    else:
        if error := validate_login(login):
            raise ValueError(f'TAPKI_MANAGER_LOGIN: {error}')
        await db.execute("INSERT INTO users(login,password,role) VALUES(?,?,'manager')", (login, password))


async def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        await db.execute('PRAGMA journal_mode=WAL')
        await db.execute('PRAGMA foreign_keys=ON')
        await db.execute('BEGIN IMMEDIATE')
        await db.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            login TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL DEFAULT '',
            role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user','manager'))
        )''')
        await db.execute('''CREATE TABLE IF NOT EXISTS templates (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            name TEXT NOT NULL,
            name_key TEXT NOT NULL DEFAULT '',
            sole_idx INTEGER NOT NULL DEFAULT 0 CHECK(sole_idx BETWEEN 0 AND 2),
            insole_idx INTEGER NOT NULL DEFAULT 0 CHECK(insole_idx BETWEEN 0 AND 1),
            upper_idx INTEGER NOT NULL DEFAULT 0 CHECK(upper_idx BETWEEN 0 AND 2),
            sole_color TEXT NOT NULL DEFAULT '#35434d',
            bed_color TEXT NOT NULL DEFAULT '#eadac5',
            upper_color TEXT NOT NULL DEFAULT '#518e94'
        )''')
        await db.execute('''CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            order_no INTEGER,
            description TEXT NOT NULL,
            size INTEGER NOT NULL CHECK(size BETWEEN 36 AND 45),
            address TEXT NOT NULL,
            country TEXT NOT NULL DEFAULT '',
            city TEXT NOT NULL DEFAULT '',
            street TEXT NOT NULL DEFAULT '',
            house TEXT NOT NULL DEFAULT '',
            apartment TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Новый',
            price_cents INTEGER CHECK(price_cents > 0),
            sole_idx INTEGER,
            insole_idx INTEGER,
            upper_idx INTEGER
        )''')

        [(version,)] = await db.execute_fetchall('PRAGMA user_version')
        if version == 0:
            columns = await add_missing_columns(db, 'users', {
                'role': "TEXT NOT NULL DEFAULT 'user'",
                'password': "TEXT NOT NULL DEFAULT ''",
            })
            if 'password_hash' in columns:
                await db.execute('ALTER TABLE users DROP COLUMN password_hash')
            await migrate_templates(db)
            await migrate_orders(db)
            await db.execute('PRAGMA user_version=1')

        await db.execute('CREATE UNIQUE INDEX IF NOT EXISTS uq_templates_user_name ON templates(user_id,name_key)')
        await db.execute('CREATE UNIQUE INDEX IF NOT EXISTS uq_orders_user_no ON orders(user_id,order_no)')
        await db.execute(f"""CREATE TRIGGER IF NOT EXISTS orders_completed_final
            BEFORE UPDATE OF status ON orders
            FOR EACH ROW
            WHEN OLD.status = '{orders.COMPLETED}' AND NEW.status IS NOT OLD.status
            BEGIN
                SELECT RAISE(ABORT, 'Завершённый заказ нельзя изменить');
            END""")
        await configure_manager(db)
        await db.commit()
