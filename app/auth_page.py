import aiosqlite
from fastapi.responses import RedirectResponse
from nicegui import app, ui

from .common import current_user
from .db import select_rows


def register_auth_page():
    @ui.page('/login', title='TAPKI PLAZA — вход')
    async def login_page():
        user = await current_user()
        if user:
            return RedirectResponse('/manager' if user['role'] == 'manager' else '/')

        authenticating = False

        async def submit():
            nonlocal authenticating
            if authenticating:
                return
            login = (login_input.value or '').strip()
            password = password_input.value or ''
            if not login or not password:
                ui.notify('Заполни логин и пароль.', type='warning')
                return
            authenticating = True
            submit_button.disable()
            try:
                rows = await select_rows(
                    'SELECT id,role FROM users WHERE login=? AND password=?', (login, password),
                )
                if not rows:
                    ui.notify('Неверный логин или пароль.', type='negative')
                    return
                user_id, role = rows[0]
                app.storage.user.clear()
                app.storage.user['user_id'] = user_id
                ui.navigate.to('/manager' if role == 'manager' else '/')
            except aiosqlite.Error:
                ui.notify('Не удалось обратиться к базе данных.', type='negative')
            finally:
                authenticating = False
                submit_button.enable()

        with ui.element('div').classes('auth-screen w-full min-h-screen flex items-center justify-center p-4'):
            with ui.card().classes('auth-card w-full max-w-md p-6 sm:p-8 gap-4'):
                ui.label('TAPKI PLAZA').classes('text-2xl sm:text-3xl font-black tracking-tight')
                login_input = ui.input('Логин').classes('w-full').props('outlined autocomplete=username')
                password_input = ui.input('Пароль', password=True, password_toggle_button=True).classes('w-full').props(
                    'outlined autocomplete=current-password',
                )
                login_input.on('keydown.enter', submit)
                password_input.on('keydown.enter', submit)
                submit_button = ui.button('Войти', on_click=submit).classes('w-full')
