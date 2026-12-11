import asyncio

from app.db import execute_sql, init_db, select_rows
from app.validation import validate_login, validate_password


async def main():
    await init_db()

    print('Создание менеджера TAPKI PLAZA')
    login = input('Логин менеджера: ').strip()
    if error := validate_login(login):
        print(error)
    elif await select_rows('SELECT id FROM users WHERE login=?', (login,)):
        print(f'Логин {login} уже занят. Выберите другой.')
    else:
        password = input('Пароль (6–128 символов): ')
        if error := validate_password(password):
            print(error)
        else:
            await execute_sql("INSERT INTO users(login,password,role) VALUES(?,?,'manager')", (login, password))
            print(f'Аккаунт менеджера {login} создан. Теперь войди через страницу авторизации.')


if __name__ == '__main__':
    asyncio.run(main())
