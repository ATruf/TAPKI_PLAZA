import math
from functools import partial

from fastapi.responses import RedirectResponse
from nicegui import app, ui

from .common import COLOR_RE, current_user, get_draft_design, set_draft_design
from .config import ASSETS, HEIGHTS, PARTS
from .glb_color import make_color_variant


# Эти коэффициенты подгоняют размер импортированной подошвы под стельку.
OUTSOLE_SCALE = (1.93, 1.0, 1.66)
# Поворачиваем подошву на 90 градусов вокруг X, чтобы уложить её на сцену.
OUTSOLE_ROTATION = (-math.pi / 2, 0, 0)
UPPER_OFFSET_Z = 0.1
CAMERA_TARGET_Z = 0.7


# Собирает настройки одного ракурса камеры.
def _camera(x, y, z, *, up=(0, 0, 1), duration=0.45):
    up_x, up_y, up_z = up
    return dict(
        x=x, y=y, z=z, look_at_x=0, look_at_y=0, look_at_z=CAMERA_TARGET_Z,
        up_x=up_x, up_y=up_y, up_z=up_z, duration=duration,
    )


CAMERA_DEFAULT = _camera(6, -8, 7, duration=0)
CAMERA_BOTTOM = _camera(0, 0, -8, up=(0, 1, 0))
CAMERA_SIDE = _camera(8, 0, CAMERA_TARGET_Z)
CAMERA_TOP = _camera(0, 0, 8, up=(0, 1, 0))


# Возвращает адрес модели нужного цвета для браузера.
def _colored_url(
    asset_name: str, color: str, *, preserve_contrast: bool = False,
) -> str:
    original_model = ASSETS / asset_name
    color_cache = ASSETS / 'generated'
    colored_model = make_color_variant(
        original_model, color, color_cache,
        preserve_contrast=preserve_contrast,
    )
    return '/parts/generated/' + colored_model.name


# Собирает тапок на сцене из выбранных подошвы, стельки и верха.
def draw_slipper(scene, design):
    scene.delete_objects()
    sole_number = design['sole_idx']
    upper_number = design['upper_idx']
    sole_height = HEIGHTS[sole_number]
    insole_style = 'regular'
    if design['insole_idx'] == 1:
        insole_style = 'macho'

    sole_url = _colored_url(
        f'outsole_{sole_number}.glb', design['sole_color'], preserve_contrast=True,
    )
    insole_url = _colored_url(f'insole_{insole_style}.glb', design['bed_color'])
    upper_url = _colored_url(f'upper_{upper_number}.glb', design['upper_color'])

    with scene:
        sole = scene.gltf(sole_url)
        sole.scale(*OUTSOLE_SCALE)
        sole.rotate(*OUTSOLE_ROTATION)
        sole.move(z=sole_height)

        # Стелька лежит на подошве, верх крепится чуть выше.
        scene.gltf(insole_url).move(z=sole_height)
        scene.gltf(upper_url).move(z=sole_height + UPPER_OFFSET_Z)


# Создаёт стрелку, которую можно удерживать для поворота камеры.
def rotation_button(icon: str, direction: str):
    button = ui.button(icon=icon).props('round outline color=primary')
    button.style('touch-action:none;user-select:none;-webkit-user-select:none')
    button.tooltip(f'Удерживай для вращения {direction}')
    return button


# Подключает конструктор по адресу /.
def register_constructor_page() -> None:
    # Проверяет вход и строит страницу с 3D-сценой и кнопками.
    @ui.page('/', title='TAPKI PLAZA')
    async def main_page():
        user = await current_user()
        if user is None:
            return RedirectResponse('/login')

        if user['role'] == 'manager':
            return RedirectResponse('/manager')
        user_id = user['id']
        selected = get_draft_design(user_id)
        set_draft_design(selected, user_id)

        pickers = {}
        variant_labels = {}

        # Отправляет на вход, если сессия сменилась после открытия страницы.
        def session_valid() -> bool:
            if app.storage.user.get('user_id') != user_id:
                ui.navigate.to('/login')
                return False
            return True

        # Проверяет новый цвет, сохраняет его в черновике и обновляет 3D-сцену.
        def change_color(color_key: str, event) -> None:
            if not session_valid():
                return
            color = event.value or ''
            if not COLOR_RE.fullmatch(color):
                return
            color = color.lower()
            selected[color_key] = color
            set_draft_design(selected, user_id)

            picker = pickers.get(color_key)
            if picker is not None and picker.value != color:
                picker.set_value(color)

            draw_slipper(scene, selected)

        # Переключает вариант одной детали и обновляет модель и подпись.
        def change_part(part_key: str, step: int) -> None:
            if not session_valid():
                return

            variants = PARTS[part_key]
            current_index = selected[part_key]
            # Остаток от деления замыкает список вариантов в обе стороны.
            next_index = (current_index + step) % len(variants)
            selected[part_key] = next_index
            set_draft_design(selected, user_id)
            draw_slipper(scene, selected)
            variant_labels[part_key].set_text(variants[next_index])

        # Останавливает ручное вращение и ставит камеру в выбранный ракурс.
        def set_camera_view(camera: dict) -> None:
            if not session_valid():
                return

            # Останавливаем вращение перед сменой ракурса.
            ui.run_javascript(f'''
                const state = window.__tapkiCameraHold_{scene.id};
                if (state && state.stop) state.stop();
            ''')

            scene.move_camera(**camera)

        # Завершает сессию и открывает страницу входа.
        def logout() -> None:
            app.storage.user.clear()
            ui.navigate.to('/login')

        with ui.header().classes(
            'items-center justify-between bg-slate-900 px-4 sm:px-6'
        ):
            ui.label('TAPKI PLAZA').classes(
                'text-lg sm:text-xl font-black tracking-tight'
            )

            with ui.row().classes('items-center gap-2 flex-wrap justify-end'):
                ui.button(
                    user['login'],
                    icon='account_circle',
                    on_click=lambda: ui.navigate.to('/profile'),
                ).props('flat color=white')

                ui.button('Выйти', on_click=logout).props('flat color=white')

        with ui.column().classes(
            'w-full max-w-7xl mx-auto p-3 sm:p-4 gap-5 sm:gap-6'
        ):
            ui.label('Конструктор тапок').classes(
                'text-2xl sm:text-3xl font-bold text-slate-800'
            )

            with ui.element('div').classes(
                'grid grid-cols-1 xl:grid-cols-12 w-full items-start gap-4 sm:gap-6'
            ):
                with ui.card().classes(
                    'xl:col-span-8 w-full min-w-0 p-3 sm:p-4 gap-3 overflow-hidden'
                ):
                    scene = ui.scene(
                        width=940,
                        height=560,
                        grid=False,
                        camera=ui.scene.perspective_camera(fov=45),
                        background_color='#edf2f7',
                        control_type='orbit',
                        fps=40,
                    ).classes(
                        'w-full rounded-xl overflow-hidden'
                    ).style(
                        'width:100%;max-width:100%;height:clamp(320px,52vh,560px)'
                    )

                    ui.label(
                        'Удерживай стрелку для вращения · Колёсико мыши — приближение'
                    ).classes('text-sm text-slate-500')

                    with ui.row().classes('w-full items-center justify-center gap-2 flex-wrap'):
                        for title, camera in (
                            ('Вид снизу', CAMERA_BOTTOM),
                            ('Вид сбоку', CAMERA_SIDE),
                            ('Вид сверху', CAMERA_TOP),
                        ):
                            ui.button(title, on_click=partial(set_camera_view, camera)).props(
                                'outline rounded color=primary'
                            )

                    ui.label('Поворот ракурса').classes(
                        'w-full text-center text-sm font-semibold text-slate-600'
                    )

                    with ui.column().classes('w-full items-center gap-1'):
                        rotate_up = rotation_button('arrow_upward', 'вверх')
                        with ui.row().classes('items-center justify-center gap-2'):
                            rotate_left = rotation_button('arrow_back', 'влево')
                            rotate_down = rotation_button('arrow_downward', 'вниз')
                            rotate_right = rotation_button('arrow_forward', 'вправо')

                with ui.card().classes(
                    'xl:col-span-4 w-full min-w-0 p-4 sm:p-5 gap-4'
                ):
                    for key, title in [
                        ('sole_idx', 'Подошва'),
                        ('insole_idx', 'Стелька'),
                        ('upper_idx', 'Верхняя часть'),
                    ]:
                        ui.label(title).classes('font-bold')

                        with ui.row().classes('w-full items-center no-wrap gap-2'):
                            ui.button(
                                '◀',
                                on_click=partial(change_part, key, -1),
                            ).props('flat dense')

                            variant_labels[key] = ui.label(
                                PARTS[key][selected[key]]
                            ).classes('flex-1 text-center text-sm')

                            ui.button(
                                '▶',
                                on_click=partial(change_part, key, 1),
                            ).props('flat dense')

                    ui.separator()

                    for key, title in [
                        ('sole_color', 'Цвет подошвы'),
                        ('bed_color', 'Цвет стельки'),
                        ('upper_color', 'Цвет верхней части'),
                    ]:
                        ui.label(title).classes('font-semibold text-sm')
                        pickers[key] = ui.color_input(
                            'HEX-код цвета',
                            value=selected[key],
                            preview=False,
                            on_change=partial(change_color, key),
                        ).classes('w-full')

                    ui.separator()
                    ui.button(
                        'Перейти в личный кабинет',
                        icon='person',
                        on_click=lambda: ui.navigate.to('/profile'),
                    ).classes('w-full')

        draw_slipper(scene, selected)
        scene.move_camera(**CAMERA_DEFAULT)
        try:
            await scene.initialized()
        except RuntimeError:
            ui.notify('Браузер не смог открыть 3D-сцену.', type='warning')
            return

        rotation_js = ROTATION_JS
        replacements = {
            '__SCENE_ID__': str(scene.id),
            '__UP_ID__': str(rotate_up.id),
            '__DOWN_ID__': str(rotate_down.id),
            '__LEFT_ID__': str(rotate_left.id),
            '__RIGHT_ID__': str(rotate_right.id),
        }
        for placeholder, value in replacements.items():
            rotation_js = rotation_js.replace(placeholder, value)
        ui.run_javascript(rotation_js)


# Браузер вращает камеру при удержании кнопки, без запроса на каждый кадр.
ROTATION_JS = r'''
// Подключает стрелки вращения к текущей сцене.
(() => {
    const sceneElement = getElement(__SCENE_ID__);
    if (!sceneElement || !sceneElement.camera || !sceneElement.controls) return;

    const key = '__tapkiCameraHold___SCENE_ID__';
    window[key]?.cleanup();

    // Оставляет приближение колёсиком и задаёт пределы приближения.
    const configureControls = () => {
        Object.assign(sceneElement.controls, {
            enableRotate: false,
            enablePan: false,
            enableZoom: true,
            enableDamping: true,
            dampingFactor: 0.08,
            minDistance: 3,
            maxDistance: 18,
        });
    };
    const createControls = sceneElement.create_controls;
    // Возвращает наши настройки после того, как NiceGUI пересоздаст управление.
    sceneElement.create_controls = (up) => {
        createControls(up);
        configureControls();
    };
    configureControls();

    const buttons = {
        up: getHtmlElement(__UP_ID__),
        down: getHtmlElement(__DOWN_ID__),
        left: getHtmlElement(__LEFT_ID__),
        right: getHtmlElement(__RIGHT_ID__),
    };

    let direction = null;
    let frame = 0;
    let lastTime = 0;

    // Останавливает вращение при отпускании стрелки или потере фокуса.
    const stop = () => {
        direction = null;
        lastTime = 0;
        if (frame) cancelAnimationFrame(frame);
        frame = 0;
    };

    // Поворачивает камеру вокруг тапка на один шаг, сохраняя расстояние.
    function rotateCamera(camera, controls, seconds) {
        const target = controls.target.clone();
        const offset = camera.position.clone().sub(target);
        const radius = offset.length();
        if (radius <= 0.001) return;
        const speed = 1.15; // Радиан в секунду.
        const step = speed * seconds;

        let axis, angle;
        if (direction === 'left' || direction === 'right') {
            axis = camera.up.clone().set(0, 0, 1);
            angle = direction === 'right' ? step : -step;
        } else {
            // Ограничиваем наклон, чтобы не перевернуть кадр на полюсе.
            const polar = Math.acos(Math.max(-1, Math.min(1, offset.z / radius)));
            const requested = polar + (direction === 'up' ? -step : step);
            angle = Math.max(0.12, Math.min(Math.PI - 0.12, requested)) - polar;
            if (Math.abs(angle) > 0.000001) {
                const forward = target.clone().sub(camera.position).normalize();
                axis = forward.cross(camera.up.clone()).normalize();
            }
        }
        if (axis) {
            offset.applyAxisAngle(axis, angle);
            camera.up.applyAxisAngle(axis, angle).normalize();
        }
        camera.position.copy(target.add(offset));
        camera.lookAt(controls.target);
        controls.update();
    }

    // Вычисляет время между кадрами и запускает очередной шаг вращения.
    function tick(time) {
        if (!direction) return stop();
        frame = requestAnimationFrame(tick);
        const {camera, controls} = sceneElement;
        if (!camera || !controls) return;

        // Переводим миллисекунды в секунды и ограничиваем шаг после пропуска кадров.
        let seconds = 0;
        if (lastTime) {
            seconds = Math.min((time - lastTime) / 1000, 0.04);
        }
        lastTime = time;
        if (seconds > 0) rotateCamera(camera, controls, seconds);
    }

    // Запоминает направление нажатой стрелки и запускает вращение.
    const start = (event, newDirection, element) => {
        if (event.button !== undefined && event.button !== 0) return;
        event.preventDefault();
        direction = newDirection;
        lastTime = 0;
        sceneElement.camera_tween?.stop();
        try { element.setPointerCapture(event.pointerId); } catch (_) {}
        if (!frame) frame = requestAnimationFrame(tick);
    };

    const listeners = new AbortController();
    const options = {signal: listeners.signal};
    for (const [direction, element] of Object.entries(buttons)) {
        if (!element) continue;
        element.addEventListener(
            'pointerdown', event => start(event, direction, element),
            {...options, passive: false},
        );
        for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) {
            element.addEventListener(name, stop, options);
        }
    }

    for (const name of ['pointerup', 'pointercancel', 'blur']) {
        window.addEventListener(name, stop, options);
    }

    // Снимает старые обработчики перед повторной настройкой сцены.
    const cleanup = () => {
        stop();
        sceneElement.create_controls = createControls;
        listeners.abort();
    };

    window[key] = {stop, cleanup};
})();
'''
