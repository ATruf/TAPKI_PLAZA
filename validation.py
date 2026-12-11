#ПРоверка логина и пароля на валидность

import re

COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')
LOGIN_MAX_LENGTH = 40
PASSWORD_MAX_LENGTH = 128
LOGIN_RULES = 'Логин длиной 2–40 символов может включать буквы, цифры, точку, дефис и подчёркивание.'
PASSWORD_RULES = 'Пароль длиной 6–128 символов может включать любые символы.'

#Проверяем, из чего состоит логин, нет ли запрещенных символов из фулмача и либо выдаем None, либо строку 
def validate_login(login: str) -> str | None:
    if not 2 <= len(login) <= LOGIN_MAX_LENGTH or not re.fullmatch(r'[\w.-]+', login):
        return LOGIN_RULES
    if not any(char.isalnum() for char in login):
        return 'В логине должна быть хотя бы одна буква или цифра.'
    return None

#Аналогично для пароля
def validate_password(password: str) -> str | None:
    if not 6 <= len(password) <= PASSWORD_MAX_LENGTH or not password.strip():
        return 'Пароль должен содержать 6–128 символов и хотя бы один символ кроме пробела.'
    return None
