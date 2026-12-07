import argparse
import asyncio

from app.db import execute_sql, init_db, select_rows
from app.validation import validate_login


async def main():
    await init_db()

    print('Создание менеджера TAPKI PLAZA')
    login = input('Логин менеджера: ').strip()
    if await select_rows('SELECT id FROM users WHERE login=?', (login,)):
        await execute_sql("UPDATE users SET role='manager' WHERE login=?", (login,))
        print(f'Пользователь {login} теперь менеджер. Пароль остался прежним.')
    elif error := validate_login(login):
        print(error)
    else:
        password = input('Пароль: ')
        await execute_sql("INSERT INTO users(login,password,role) VALUES(?,?,'manager')", (login, password))
        print(f'Аккаунт менеджера {login} создан. Теперь войди через страницу авторизации.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.parse_args()
    asyncio.run(main())
