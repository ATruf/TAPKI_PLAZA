from asyncio import Lock
from functools import partial

import aiosqlite
from fastapi.responses import RedirectResponse
from nicegui import ui

from . import orders
from .common import (
    clean_design,
    current_user,
    get_draft_design,
    logout,
    session_valid,
    set_draft_design,
)
from .db import (
    DuplicateTemplateName,
    create_order,
    create_template,
    execute_sql,
    respond_to_order_price,
    select_rows,
    update_order_details,
)
from .models import describe_design, format_order_address


# Поля размера и доставки
def shipping_fields(values):
    size = ui.select(list(orders.SIZES), value=values.get('size', 40), label='Размер ноги').classes('w-full').props(
        'outlined',
    )
    ui.label('Адрес доставки').classes('text-lg font-semibold')
    # Подстановка сохраненной страны и города
    country_value = values.get('country')
    if country_value == 'Беларусь':
        country_value = 'Республика Беларусь'
    city_value = values.get('city')
    cities = list(orders.PICKUP_POINTS.get(country_value, {}))
    country = ui.select(list(orders.COUNTRIES), label='Страна',
                        value=country_value if country_value in orders.COUNTRIES else None).classes('w-full').props('outlined')
    city = ui.select(cities, label='Город', value=city_value if city_value in cities else None).classes('w-full').props('outlined')
    options = orders.pickup_options(country.value, city.value)
    # Поиск ранее выбранного пункта выдачи
    old_address = tuple(values.get(key, '') or '' for key in ('street', 'house', 'apartment'))
    selected = next((label for label, address in options.items() if address == old_address), None)
    pickup = ui.select(list(options), label='Пункт выдачи', value=selected).classes('w-full').props('outlined options-dense')

    # Обновление пунктов выдачи при смене города
    def update_pickups():
        options = orders.pickup_options(country.value, city.value)
        pickup.set_options(list(options), value=None)
        pickup.set_enabled(bool(options))

    # Обновление городов при смене страны
    def update_cities():
        city.set_options(list(orders.PICKUP_POINTS.get(country.value, {})), value=None)
        update_pickups()

    # Обработчики изменения страны и города
    country.on_value_change(lambda _: update_cities())
    city.on_value_change(lambda _: update_pickups())
    pickup.set_enabled(bool(options))

    # Получение выбранных параметров доставки
    def get_shipping():
        address = orders.pickup_options(country.value, city.value).get(pickup.value)
        if address is None:
            raise ValueError('Выбери пункт выдачи.')
        street, house, apartment = address
        return {
            'size': size.value, 'country': country.value, 'city': city.value,
            'street': street, 'house': house, 'apartment': apartment,
        }

    return get_shipping


def register_profile_page():
    @ui.page('/profile', title='TAPKI PLAZA — личный кабинет')
    async def profile_page():
        # Перенаправление неавторизованных пользователей и менеджеров
        user = await current_user()
        if user is None:
            return RedirectResponse('/login')
        if user['role'] == 'manager':
            return RedirectResponse('/manager')
        user_id = user['id']
        # Состояние отправки и обновления заказов
        order_submitting = False
        order_rows = None
        orders_lock = Lock()

        # Сохранение текущего дизайна в шаблоны пользователя
        async def save_template():
            if not session_valid(user_id):
                return
            name = (template_name.value or '').strip()
            if not 1 <= len(name) <= 60:
                ui.notify('Название шаблона должно содержать от 1 до 60 символов.', type='warning')
                return
            # Защита от повторного нажатия при сохранении
            save_button.disable()
            try:
                design = get_draft_design(user_id)
                await create_template(user_id, name, design)
                template_name.set_value('')
                await show_templates.refresh()
                ui.notify('Шаблон сохранён.', type='positive')
            except DuplicateTemplateName:
                ui.notify('У тебя уже есть шаблон с таким названием. Выбери другое имя.', type='warning')
            except aiosqlite.Error:
                ui.notify('Не удалось сохранить шаблон.', type='negative')
            finally:
                save_button.enable()

        # Загрузка сохраненного дизайна в конструктор
        async def load_template(template_id):
            if not session_valid(user_id):
                return
            rows = await select_rows('SELECT * FROM templates WHERE id=? AND user_id=?', (template_id, user_id))
            if rows:
                set_draft_design(dict(rows[0]), user_id)
                ui.notify('Дизайн загружен в конструктор.', type='positive')
                ui.navigate.to('/')

        # Удаление шаблона пользователя
        async def delete_template(template_id):
            if not session_valid(user_id):
                return
            try:
                await execute_sql('DELETE FROM templates WHERE id=? AND user_id=?', (template_id, user_id))
            except aiosqlite.Error:
                ui.notify('Не удалось удалить шаблон.', type='negative')
                return
            ui.notify('Шаблон удалён.')
            await show_templates.refresh()

        # Открытие формы оформления или изменения заказа
        def open_order(row=None):
            if not session_valid(user_id) or order_submitting:
                return
            editing = row is not None
            design = get_draft_design(user_id) if not editing else None

            # Сохранение заказа
            async def submit_order():
                nonlocal order_submitting
                if not session_valid(user_id) or order_submitting:
                    return
                # Защита от повторной отправки заказа
                order_submitting = True
                submit_button.disable()
                try:
                    shipping = fields()
                    # Изменение существующего заказа или создание нового
                    if editing:
                        changed = await update_order_details(user_id, row['order_no'], **shipping)
                        if changed:
                            ui.notify('Заказ обновлён.', type='positive')
                        else:
                            ui.notify('Заказ уже передан в обработку.', type='warning')
                    else:
                        order_no = await create_order(user_id, describe_design(design), design=design, **shipping)
                        ui.notify(f'Заказ №{order_no} оформлен.', type='positive')
                    order_dialog.close()
                    await refresh_orders()
                except ValueError as error:
                    ui.notify(str(error), type='warning')
                except aiosqlite.Error:
                    ui.notify('Не удалось сохранить заказ.', type='negative')
                finally:
                    order_submitting = False
                    submit_button.enable()

            # Заполнение окна оформления заказа
            order_dialog.clear()
            with order_dialog, ui.card().classes('w-full max-w-xl p-5 gap-4'):
                ui.label('Изменить заказ' if editing else 'Оформление заказа').classes('text-2xl font-bold')
                summary = f'Текущий адрес: {format_order_address(row)}' if editing else describe_design(design)
                ui.label(summary).classes('text-sm text-slate-600')
                fields = shipping_fields(row or {})
                with ui.row().classes('w-full justify-end'):
                    ui.button('Отмена', on_click=order_dialog.close).props('flat')
                    submit_button = ui.button(
                        'Сохранить изменения' if editing else 'Подтвердить заказ', on_click=submit_order,
                    )
            order_dialog.open()

        # Согласование цены или отмена заказа
        async def answer_price(order_id, price_cents, agree):
            if not session_valid(user_id):
                return
            try:
                changed = await respond_to_order_price(user_id, order_id, price_cents, agree)
            except aiosqlite.Error:
                ui.notify('Не удалось сохранить ответ.', type='negative')
                return
            if changed:
                ui.notify('Цена согласована.' if agree else 'Заказ отменён.', type='positive')
            else:
                ui.notify('Заказ уже изменён. Проверь его текущий статус.', type='warning')
            await refresh_orders()

        # Список шаблонов с обновлением после сохранения или удаления
        @ui.refreshable
        async def show_templates():
            rows = await select_rows('SELECT * FROM templates WHERE user_id=? ORDER BY id DESC', (user_id,))
            if not rows:
                ui.label('Нет сохранённых шаблонов.').classes('text-slate-500')
            for row in rows:
                with ui.card().classes('w-full shadow-none border'):
                    ui.label(row['name']).classes('text-lg font-bold')
                    ui.label(describe_design(clean_design(dict(row)))).classes('text-sm text-slate-600')
                    with ui.row():
                        ui.button('Загрузить в 3D', on_click=partial(load_template, row['id']))
                        ui.button('Удалить', on_click=partial(delete_template, row['id'])).props('flat color=negative')

        # Отображение заказов пользователя
        @ui.refreshable
        def show_orders(rows):
            if not rows:
                ui.label('Нет заказов.').classes('text-slate-500')
            for row in rows:
                with ui.card().classes('w-full shadow-none border'):
                    ui.label(f"Заказ №{row['order_no']} · {row['status']}").classes('text-lg font-bold')
                    ui.label(row['description']).classes('text-sm text-slate-600')
                    ui.label(f"Размер: {row['size']}")
                    ui.label(f"Адрес: {format_order_address(row)}")
                    price = row['price_cents']
                    if price is not None:
                        ui.label(f'Цена от менеджера: {orders.format_price(price)}').classes('font-semibold')
                    # Кнопка изменения для новых заказов
                    if row['status'] == orders.NEW:
                        ui.button('Изменить заказ', icon='edit',
                                  on_click=partial(open_order, dict(row))).props('outline dense')
                    elif row['status'] == orders.ACCEPTED:
                        ui.label('Менеджер готовит предложение по цене.').classes('text-sm text-slate-500')
                    # Действия пользователя при согласовании цены
                    elif row['status'] == orders.AWAITING_APPROVAL and price is not None:
                        with ui.row().classes('w-full gap-2'):
                            ui.button('Согласен', icon='check', on_click=partial(answer_price, row['id'], price, True))
                            ui.button('Отменить заказ', color='negative',
                                      on_click=partial(answer_price, row['id'], price, False)).props('outline')

        # Обновление списка заказов
        async def refresh_orders(*, silent=False):
            nonlocal order_rows
            if not session_valid(user_id):
                return
            # Защита от одновременного обновления заказов
            async with orders_lock:
                try:
                    rows = await select_rows('''SELECT id,order_no,description,size,address,country,city,street,
                        house,apartment,status,price_cents
                        FROM orders WHERE user_id=? ORDER BY order_no DESC''', (user_id,))
                except aiosqlite.Error:
                    if not silent:
                        ui.notify('Не удалось загрузить заказы.', type='negative')
                    return
                # Обновление интерфейса только при изменении данных
                if rows != order_rows and session_valid(user_id):
                    order_rows = rows
                    await show_orders.refresh(rows)

        # Верхняя панель навигации
        with ui.header().classes('items-center justify-between bg-slate-900 px-6'):
            ui.label('TAPKI PLAZA').classes('text-xl font-black tracking-tight')
            with ui.row().classes('items-center gap-2'):
                ui.button('Конструктор', on_click=lambda: ui.navigate.to('/')).props('flat color=white')
                ui.button('Выйти', on_click=logout).props('flat color=white')

        # Содержимое личного кабинета
        with ui.column().classes('w-full max-w-5xl mx-auto p-4 gap-6'):
            ui.label('Личный кабинет').classes('text-3xl font-bold text-slate-800')
            with ui.card().classes('w-full p-5 gap-1'):
                ui.label('Профиль пользователя').classes('text-lg font-bold')
                ui.label(f"{user['login']}").classes('text-slate-600')
            with ui.card().classes('w-full p-5 gap-3'):
                ui.label('Сохранить текущий дизайн').classes('text-xl font-bold')
                ui.label(describe_design(get_draft_design(user_id))).classes('text-sm text-slate-600')
                template_name = ui.input('Название шаблона').classes('w-full').props('outlined maxlength=60')
                save_button = ui.button('Сохранить шаблон', on_click=save_template).classes('w-full')
            with ui.column().classes('w-full gap-3'):
                ui.label('Мои шаблоны').classes('text-xl font-bold')
                await show_templates()
            # Переход к оформлению заказа
            with ui.card().classes('w-full p-5 gap-3'):
                ui.label('Оформить заказ').classes('text-xl font-bold')
                ui.button('Перейти к оформлению', on_click=open_order).classes('w-full').props('outline')
            # Список заказов и кнопка обновления
            with ui.column().classes('w-full gap-3'):
                with ui.row().classes('w-full items-center justify-between'):
                    ui.label('Мои заказы').classes('text-xl font-bold')
                    ui.button('Обновить', icon='refresh', on_click=refresh_orders).props('flat')
                show_orders([])
                await refresh_orders()
                # Автоматическое обновление заказов каждые 4 секунды
                ui.timer(4, partial(refresh_orders, silent=True), immediate=False)

        # Окно оформления и изменения заказа
        order_dialog = ui.dialog()
