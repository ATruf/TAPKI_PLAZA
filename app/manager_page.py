from asyncio import Lock
from functools import partial

import aiosqlite
from fastapi.responses import RedirectResponse
from nicegui import app, ui

from . import orders
from .common import current_user
from .analytics import report_csv
from .db import get_order_report, offer_order_price, select_rows, update_order_status
from .models import format_order_address

STATUS_COLORS = {
    orders.NEW: 'blue-grey',
    orders.ACCEPTED: 'blue',
    orders.AWAITING_APPROVAL: 'deep-orange-10',
    orders.PRICE_APPROVED: 'teal',
    orders.IN_PRODUCTION: 'indigo',
    orders.SHIPPED: 'blue',
    orders.COMPLETED: 'positive',
    orders.CANCELLED: 'negative',
}
ACTION_LABELS = {
    orders.SHIPPED: 'Отметить отправленным',
    orders.COMPLETED: 'Завершить заказ',
}
ALL_STATUSES = 'all'
ORDER_REFRESH_SECONDS = 4

# Присоединяем логин покупателя к заказу. Запрос доступен только менеджеру.
MANAGER_ORDERS_SQL = '''
    SELECT o.id, o.order_no, o.description, o.size, o.address, o.country,
           o.city, o.street, o.house, o.apartment, o.status, o.price_cents, u.login
    FROM orders o
    JOIN users u ON u.id = o.user_id
    WHERE EXISTS (SELECT 1 FROM users WHERE id = ? AND role = 'manager')
    ORDER BY o.id DESC
'''


# Подключает кабинет менеджера по адресу /manager.
def register_manager_page():
    # Проверяет роль пользователя и строит страницу заказов.
    @ui.page('/manager', title='TAPKI PLAZA — менеджер')
    async def manager_page():
        user = await current_user()
        if user is None:
            return RedirectResponse('/login')
        if user['role'] != 'manager':
            return RedirectResponse('/')

        user_id = user['id']
        loaded_orders = None
        orders_lock = Lock()
        quote_saving = False
        price_order_id = None

        # Проверяет, что страницей всё ещё пользуется тот же менеджер.
        def session_valid():
            if app.storage.user.get('user_id') != user_id:
                ui.navigate.to('/login')
                return False
            return True

        # Завершает сессию менеджера и открывает страницу входа.
        def logout():
            app.storage.user.clear()
            ui.navigate.to('/login')

        # Передаёт новый статус в базу и обновляет список заказов.
        async def change_status(order_id, status):
            if not session_valid():
                return
            try:
                changed = await update_order_status(order_id, status, user_id)
            except aiosqlite.Error:
                ui.notify('Не удалось обновить статус заказа.', type='negative')
                return
            if changed:
                ui.notify(f'Новый статус: {status}.', type='positive')
            else:
                ui.notify('Заказ уже изменён. Проверь его текущий статус.', type='warning')
            await refresh_orders()

        # Открывает пустую форму цены для выбранного заказа.
        def open_price(row):
            nonlocal price_order_id
            if not session_valid() or quote_saving:
                return
            price_order_id = row['id']
            price_title.set_text(f"{row['login']} · заказ №{row['order_no']}")
            price_input.set_value('')
            price_dialog.open()

        # Проверяет введённую цену и отправляет предложение покупателю.
        async def save_price():
            nonlocal quote_saving
            if not session_valid() or quote_saving or price_order_id is None:
                return
            try:
                price = orders.parse_price(price_input.value)
            except ValueError as error:
                ui.notify(str(error), type='warning')
                return

            # Пока база записывает цену, повторный клик игнорируется.
            quote_saving = True
            send_price_button.disable()
            try:
                changed = await offer_order_price(price_order_id, price, user_id)
                price_dialog.close()
                if changed:
                    ui.notify('Цена отправлена покупателю.', type='positive')
                else:
                    ui.notify('Заказ уже изменён. Проверь его текущий статус.', type='warning')
                await refresh_orders()
            except aiosqlite.Error:
                ui.notify('Не удалось отправить цену.', type='negative')
            finally:
                quote_saving = False
                send_price_button.enable()

        # Показывает карточки заказов и доступные для каждого статуса кнопки.
        @ui.refreshable
        def show_orders(rows, status):
            visible_rows = rows
            if status != ALL_STATUSES:
                visible_rows = [row for row in rows if row['status'] == status]
            if not visible_rows:
                message = 'Пока заказов нет.'
                if rows:
                    message = 'Заказов с таким статусом нет.'
                ui.label(message).classes('text-slate-500')
                return
            ui.label(f'Показано заказов: {len(visible_rows)} из {len(rows)}').classes('text-sm text-slate-500')
            for row in visible_rows:
                order_id = row['id']
                order_status = row['status']
                with ui.card().classes('w-full shadow-none border border-slate-200 p-4 sm:p-5 gap-3'):
                    with ui.row().classes('w-full items-center justify-between gap-2'):
                        ui.label(f"{row['login']} · заказ №{row['order_no']}").classes('text-lg font-bold break-all')
                        ui.badge(order_status, color=STATUS_COLORS.get(order_status, 'blue-grey')).props('outline')
                    ui.label(row['description']).classes('text-sm text-slate-600 break-words')
                    ui.label(f"Размер: {row['size']}")
                    ui.label(f"Адрес: {format_order_address(row)}").classes('break-words')
                    if row['price_cents'] is not None:
                        ui.label(f"Цена: {orders.format_price(row['price_cents'])}").classes('font-semibold')
                    if order_status in (orders.COMPLETED, orders.CANCELLED):
                        continue
                    next_status = orders.MANAGER_NEXT_STATUS.get(order_status)
                    with ui.row().classes('w-full gap-2'):
                        if order_status == orders.ACCEPTED:
                            ui.button('Назначить цену', icon='sell', on_click=partial(open_price, row))
                        elif next_status:
                            ui.button(
                                ACTION_LABELS.get(next_status, next_status),
                                on_click=partial(change_status, order_id, next_status),
                            )
                        ui.button(
                            'Отменить заказ', color='negative',
                            on_click=partial(change_status, order_id, orders.CANCELLED),
                        ).props('outline')

        # Фильтрует уже загруженные заказы по выбранному статусу.
        async def apply_filter():
            if session_valid() and loaded_orders is not None:
                await show_orders.refresh(loaded_orders, status_filter.value)

        # Загружает заказы из базы и обновляет карточки, если список изменился.
        async def refresh_orders(*, silent=False):
            nonlocal loaded_orders
            if not session_valid():
                return
            # Таймер и кнопка «Обновить» могут сработать одновременно.
            async with orders_lock:
                try:
                    rows = await select_rows(MANAGER_ORDERS_SQL, (user_id,))
                except aiosqlite.Error:
                    if not silent:
                        ui.notify('Не удалось загрузить заказы.', type='negative')
                    return
                if rows == loaded_orders or not session_valid():
                    return
                loaded_orders = rows
                await show_orders.refresh(loaded_orders, status_filter.value)

        # Рисует среднюю цену и график популярности деталей по данным отчёта.
        @ui.refreshable
        def show_analytics(report):
            average = report['average']
            popularity = report['popularity']
            ui.label(f"Всего заказов: {report['total']} · завершено: {report['completed_count']} · отменено: {report['cancelled_count']}").classes('text-sm text-slate-600')
            with ui.card().classes('w-full shadow-none bg-slate-50 p-4 gap-1'):
                ui.label('Средняя цена заказа').classes('text-sm text-slate-600')
                if average is None:
                    ui.label('Пока нет согласованных цен.').classes('font-semibold')
                else:
                    ui.label(orders.format_price(average)).classes('text-2xl font-bold')
                    ui.label(f"По {report['priced_count']} заказам с согласованной ценой (без отменённых).").classes('text-sm text-slate-600')
            ui.label('Популярность деталей').classes('text-lg font-bold')
            ui.label('Количество заказов по вариантам деталей. Отменённые заказы исключены.').classes(
                'text-sm text-slate-600',
            )
            labels = []
            counts = []
            for label, count in popularity:
                labels.append(label)
                counts.append(count)
            if not any(counts):
                ui.label('Пока нет данных о деталях в заказах.').classes('text-slate-500')
                return
            chart_height = max(340, 32 * len(popularity) + 60)
            with ui.element('div').classes('w-full overflow-x-auto'):
                ui.echart({
                    'animation': False,
                    'grid': {'top': 6, 'left': 12, 'right': 44, 'bottom': 18, 'containLabel': True},
                    'xAxis': {'type': 'value', 'minInterval': 1},
                    'yAxis': {'type': 'category', 'inverse': True, 'data': labels},
                    'tooltip': {'trigger': 'axis', 'axisPointer': {'type': 'shadow'}},
                    'series': [{
                        'name': 'Заказов', 'type': 'bar', 'data': counts,
                        'itemStyle': {'color': '#0f766e', 'borderRadius': [0, 4, 4, 0]},
                        'barMaxWidth': 21, 'label': {'show': True, 'position': 'right'},
                    }],
                }).classes('w-full min-w-[510px]').style(f'height: {chart_height}px')

        # Загружает отчёт и открывает окно аналитики или скачивает CSV.
        async def show_report(*, download=False):
            if not session_valid():
                return
            try:
                report = await get_order_report(user_id)
            except PermissionError:
                ui.navigate.to('/login')
                return
            except aiosqlite.Error:
                ui.notify('Не удалось загрузить статистику.', type='negative')
                return
            if not session_valid():
                return
            await show_analytics.refresh(report)
            if download:
                ui.download.content(report_csv(report), 'tapki_order_statistics.csv', 'text/csv')
            else:
                analytics_dialog.open()

        with ui.header().classes('items-center justify-between bg-slate-900 px-4 sm:px-6'):
            ui.label('TAPKI PLAZA').classes('text-lg font-black')
            with ui.row().classes('items-center gap-2'):
                ui.label(user['login']).classes('text-white')
                ui.button('Выйти', on_click=logout).props('flat color=white')

        with ui.column().classes('w-full max-w-5xl mx-auto p-4 gap-4'):
            with ui.row().classes('w-full items-center justify-between gap-3'):
                ui.label('Заказы').classes('text-3xl font-bold text-slate-900')
                ui.button('Аналитика', icon='bar_chart', on_click=show_report).props('outline')
            with ui.row().classes('w-full items-center justify-between gap-3'):
                filter_options = {ALL_STATUSES: 'Все статусы'}
                for status in orders.STATUSES:
                    filter_options[status] = status
                status_filter = ui.select(
                    filter_options, value=ALL_STATUSES, label='Статус заказа', on_change=apply_filter,
                ).classes('w-full sm:w-80').props('outlined dense')
                ui.button('Обновить', icon='refresh', on_click=refresh_orders).props('flat')
            show_orders([], ALL_STATUSES)

        with ui.dialog() as price_dialog, ui.card().classes('w-full max-w-md p-5 gap-4'):
            ui.label('Назначить цену').classes('text-xl font-bold')
            price_title = ui.label().classes('text-sm text-slate-600 break-all')
            price_input = ui.input('Цена, ₽', placeholder='Например, 2500,50').classes('w-full').props(
                'outlined inputmode=decimal',
            )
            price_input.on('keydown.enter', save_price)
            with ui.row().classes('w-full justify-end'):
                ui.button('Закрыть', on_click=price_dialog.close).props('flat')
                send_price_button = ui.button('Отправить цену', on_click=save_price)

        with ui.dialog() as analytics_dialog, ui.card().classes('p-5 gap-3').style(
            'width: min(48rem, calc(100vw - 48px)); max-width: none',
        ):
            with ui.row().classes('w-full items-center justify-between'):
                ui.label('Аналитика заказов').classes('text-xl font-bold')
                ui.button('Закрыть', icon='close', on_click=analytics_dialog.close).props('flat')
            ui.button('Выгрузить статистику (CSV)', icon='download', on_click=partial(show_report, download=True)).props('outline')
            show_analytics({'average': None, 'popularity': [], 'total': 0, 'completed_count': 0, 'cancelled_count': 0, 'priced_count': 0})

        await refresh_orders()
        ui.timer(ORDER_REFRESH_SECONDS, partial(refresh_orders, silent=True), immediate=False)
