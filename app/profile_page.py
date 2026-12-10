from functools import partial

import aiosqlite
from fastapi.responses import RedirectResponse
from nicegui import ui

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
    create_template,
    execute_sql,
    select_rows,
)
from .models import describe_design

def register_profile_page():
    @ui.page('/profile', title='TAPKI PLAZA — личный кабинет')
    async def profile_page():
        # Перенаправление неавторизованных пользователей и менеджеров на их страницы
        user = await current_user()
        if user is None:
            return RedirectResponse('/login')
        if user['role'] == 'manager':
            return RedirectResponse('/manager')
        user_id = user['id']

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
