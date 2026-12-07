#======================================
#импортим из nicegui app и ui, чтобы работать с конкретным пользователем, возвращаться к окну входа
#из файлов берем константы для цветов 
#select_rows берем, чтобы из гыукы брать логин и пароль
#передаем COLOR_RE, чтобы проверить, точно ли наш цвет совпадает с нужным
#======================================

from nicegui import app, ui
from .config import COLORS, PARTS
from .db import select_rows
from .validation import COLOR_RE



#собираем словарь, где всем деталям из PARTS присвоен индекс, потом объединяем с COLORS
def default_design():
    return {**{key: 0 for key in PARTS}, **COLORS}

#проверка дизайна и выдача итогового 
def clean_design(raw):
    design = default_design()

    #Если ошибочно передали не то- возвращаем дефолтный словарь дизайна
    if not isinstance(raw, dict):
        return design

    
    for key, variants in PARTS.items():
        try:
            value = int(raw.get(key, 0))
        except (TypeError, ValueError):
            value = 0

        #Записываем индекс, только если значение лежит в нашем диапазоне, иначе сообщаем 
        design[key] = value if 0 <= value < len(variants) else 0

    for key, default in COLORS.items():
        value = raw.get(key, default)

        #Проверяем, точно ли вся строка совпадает по дизайну с COLOR_RE по шаблону и добавляем индексами
        if isinstance(value, str) and COLOR_RE.fullmatch(value):
            design[key] = value
    return design


#=================================================================
#Управление сессией пользователя и хранением черновиков в браузере
#=================================================================

#Возвращаем черновик дизайна из сессии, если он принадлежит пользователю
def get_draft_design(user_id):
    if app.storage.user.get('draft_owner_id') != user_id:
        return default_design()
    return clean_design(app.storage.user.get('draft_design'))


#Сохраняем очищенный черновик дизайна в текущем пользователи
def set_draft_design(design, user_id):
    app.storage.user['draft_owner_id'] = user_id
    app.storage.user['draft_design'] = clean_design(design)


#Проверяем совпадение ID в сессии. Если несовпадает- отправляет на /login
def session_valid(user_id):
    if app.storage.user.get('user_id') == user_id:
        return True
    ui.navigate.to('/login')
    return False


#Сбрасывает сессию пользователя и перенаправляет на страницу входа
def logout():
    app.storage.user.clear()
    ui.navigate.to('/login')


#=========================================================
#Возвращает данные (id, login, role) текущего авторизованного пользователя из БД или None.
#=========================================================

async def current_user():

    # Получаем ID пользователя из хранилища
    user_id = app.storage.user.get('user_id')

    if user_id is None:
        return None
    
    #запрашиваем запрос из бд и выволдим его, а если не нашли, то выводим none
    rows = await select_rows('SELECT id,login,role FROM users WHERE id=?', (user_id,))
    return rows[0] if rows else None
