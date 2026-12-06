import argparse
import asyncio

from app.db import execute_sql, init_db, select_rows
from app.instance_lock import acquire_instance_lock
from app.validation import validate_login, validate_password


def read_password():
    password = input('Пароль (6–128 символов): ')
    if error := validate_password(password):
        print(error)
    elif password != input('Повтори пароль: '):
        print('Пароли не совпадают')
    else:
        return password


async def main(reset_login):
    await init_db()
    if reset_login is not None:
        if not await select_rows('SELECT id FROM users WHERE login=?', (reset_login,)):
            raise SystemExit('Пользователь не найден.')
        if password := read_password():
            await execute_sql('UPDATE users SET password=? WHERE login=?', (password, reset_login))
            print(f'Пароль пользователя {reset_login} обновлён.')
        return

    print('Создание менеджера TAPKI PLAZA')
    login = input('Логин менеджера: ').strip()
    if await select_rows('SELECT id FROM users WHERE login=?', (login,)):
        await execute_sql("UPDATE users SET role='manager' WHERE login=?", (login,))
        print(f'Пользователь {login} теперь менеджер. Пароль остался прежним.')
    elif error := validate_login(login):
        print(error)
    elif password := read_password():
        await execute_sql("INSERT INTO users(login,password,role) VALUES(?,?,'manager')", (login, password))
        print(f'Аккаунт менеджера {login} создан. Теперь войди через страницу авторизации.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--reset-password', metavar='LOGIN', help='задать новый пароль существующего пользователя')
    args = parser.parse_args()
    try:
        acquire_instance_lock()
    except RuntimeError as error:
        raise SystemExit(str(error))
    asyncio.run(main(args.reset_password))
