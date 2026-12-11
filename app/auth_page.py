import aiosqlite
from fastapi.responses import RedirectResponse
from nicegui import app, ui

from .common import current_user
from .db import execute_sql, select_rows
from .validation import (
    LOGIN_MAX_LENGTH,
    LOGIN_RULES,
    PASSWORD_MAX_LENGTH,
    PASSWORD_RULES,
    validate_login,
    validate_password,
)


def register_auth_page():
    @ui.page('/login', title='TAPKI PLAZA — вход')
    async def login_page():
        # Проверяем, вошел ли пользователь в аккаунт
        user = await current_user()
        if user:
            return RedirectResponse('/manager' if user['role'] == 'manager' else '/')

        # Защита от повторного входа
        authenticating = False

        # Вход или создание аккаунта
        async def authenticate(login, password, register):
            if register:
                try:
                    user_id = await execute_sql(
                        'INSERT INTO users(login,password) VALUES(?,?)', (login, password),
                    )
                except aiosqlite.IntegrityError:
                    ui.notify('Этот логин уже занят.', type='warning')
                    return
                role = 'user'
            else:
                rows = await select_rows(
                    'SELECT id,role FROM users WHERE login=? AND password=?', (login, password),
                )
                if not rows:
                    ui.notify('Неверный логин или пароль.', type='negative')
                    return
                user_id, role = rows[0]

            # Запоминаем пользователя
            app.storage.user.clear()
            app.storage.user['user_id'] = user_id
            ui.navigate.to('/manager' if role == 'manager' else '/')

        # Форма авторизации
        def auth_form(register):
            async def submit():
                nonlocal authenticating
                if authenticating:
                    return
                login = (login_input.value or '').strip()
                password = password_input.value or ''
                # Проверка данных при регистрации
                if register:
                    error = validate_login(login) or validate_password(password)
                    if error is None:
                        if not confirm_input.value:
                            error = 'Повтори пароль.'
                        elif password != confirm_input.value:
                            error = 'Пароли не совпадают.'
                elif not login or not password:
                    error = 'Заполни логин и пароль.'
                else:
                    error = None
                if error:
                    ui.notify(error, type='warning')
                    return

                # Блокируем кнопку до завершения входа или регистрации
                authenticating = True
                submit_button.disable()
                try:
                    await authenticate(login, password, register)
                except aiosqlite.Error:
                    ui.notify('Не удалось обратиться к базе данных.', type='negative')
                finally:
                    authenticating = False
                    submit_button.enable()

            # Поля для ввода данных
            with ui.column().classes('w-full gap-3'):
                login_input = ui.input('Логин').classes('w-full').props('outlined autocomplete=username')
                autocomplete = 'new-password' if register else 'current-password'
                password_input = ui.input('Пароль', password=True, password_toggle_button=True).classes('w-full').props(
                    f'outlined autocomplete={autocomplete}',
                )
                if register:
                    login_input.props(f'maxlength={LOGIN_MAX_LENGTH}')
                    password_input.props(f'maxlength={PASSWORD_MAX_LENGTH}')
                    confirm_input = ui.input('Повтори пароль', password=True, password_toggle_button=True).classes(
                        'w-full',
                    ).props(f'outlined maxlength={PASSWORD_MAX_LENGTH} autocomplete=new-password')
                    confirm_input.on('keydown.enter', submit)
                    ui.label(LOGIN_RULES).classes('text-xs text-slate-600')
                    ui.label(PASSWORD_RULES).classes('text-xs text-slate-600')
                login_input.on('keydown.enter', submit)
                password_input.on('keydown.enter', submit)
                submit_button = ui.button(
                    'Зарегистрироваться' if register else 'Войти', on_click=submit,
                ).classes('w-full')

        with ui.element('div').classes('auth-screen w-full min-h-screen flex items-center justify-center p-4'):
            # Фон страницы
            with ui.element('div').classes('auth-marquee'):
                for _ in range(24):
                    ui.label('TAPKI PLAZA  ·  ' * 16).classes('marquee-line')
            with ui.card().classes('auth-card w-full max-w-md p-6 sm:p-8 gap-4'):
                ui.label('TAPKI PLAZA').classes('text-2xl sm:text-3xl font-black tracking-tight')
                # Вкладки входа и регистрации
                with ui.tabs().props('align=justify').classes('w-full') as tabs:
                    login_tab = ui.tab('login', label='Вход')
                    register_tab = ui.tab('register', label='Регистрация')
                with ui.tab_panels(tabs, value=login_tab).classes('w-full bg-transparent'):
                    with ui.tab_panel(login_tab).classes('p-0'):
                        auth_form(register=False)
                    with ui.tab_panel(register_tab).classes('p-0'):
                        auth_form(register=True)
