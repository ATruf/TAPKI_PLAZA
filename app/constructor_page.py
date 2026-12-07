import math

from fastapi.responses import RedirectResponse
from nicegui import app, ui

from .common import COLOR_RE, current_user, get_draft_design, set_draft_design
from .config import ASSETS, HEIGHTS, PARTS
from .glb_color import make_color_variant


OUTSOLE_SCALE = (1.93, 1.0, 1.66)
OUTSOLE_ROTATION = (-math.pi / 2, 0, 0)
CAMERA_TARGET_Z = 0.7

CAMERA_DEFAULT = {
    'x': 6,
    'y': -8,
    'z': 7,
    'look_at_x': 0,
    'look_at_y': 0,
    'look_at_z': CAMERA_TARGET_Z,
    'up_x': 0,
    'up_y': 0,
    'up_z': 1,
    'duration': 0.0,
}

CAMERA_BOTTOM = {
    'x': 0,
    'y': 0,
    'z': -8,
    'look_at_x': 0,
    'look_at_y': 0,
    'look_at_z': CAMERA_TARGET_Z,
    'up_x': 0,
    'up_y': 1,
    'up_z': 0,
    'duration': 0.45,
}

CAMERA_SIDE = {
    'x': 8,
    'y': 0,
    'z': CAMERA_TARGET_Z,
    'look_at_x': 0,
    'look_at_y': 0,
    'look_at_z': CAMERA_TARGET_Z,
    'up_x': 0,
    'up_y': 0,
    'up_z': 1,
    'duration': 0.45,
}

CAMERA_TOP = {
    'x': 0,
    'y': 0,
    'z': 8,
    'look_at_x': 0,
    'look_at_y': 0,
    'look_at_z': CAMERA_TARGET_Z,
    'up_x': 0,
    'up_y': 1,
    'up_z': 0,
    'duration': 0.45,
}


def _colored_url(
    asset_name: str,
    color: str,
    *,
    preserve_contrast: bool = False,
) -> str:
    source = ASSETS / asset_name
    target = make_color_variant(
        source,
        color,
        ASSETS / 'generated',
        preserve_contrast=preserve_contrast,
    )
    return '/parts/generated/' + target.name


def register_constructor_page() -> None:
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

        def session_valid() -> bool:
            if app.storage.user.get('user_id') != user_id:
                ui.navigate.to('/login')
                return False
            return True

        def draw_slipper() -> None:
            scene.delete_objects()

            sole_idx = selected['sole_idx']
            insole_style = 'macho' if selected['insole_idx'] == 1 else 'regular'

            sole_url = _colored_url(
                f'outsole_{sole_idx}.glb',
                selected['sole_color'],
                preserve_contrast=True,
            )
            insole_url = _colored_url(
                f'insole_{insole_style}.glb',
                selected['bed_color'],
            )
            upper_url = _colored_url(
                f'upper_{selected["upper_idx"]}.glb',
                selected['upper_color'],
            )

            with scene:
                scene.gltf(sole_url) \
                    .scale(*OUTSOLE_SCALE) \
                    .rotate(*OUTSOLE_ROTATION) \
                    .move(z=HEIGHTS[sole_idx])
                scene.gltf(insole_url).move(z=HEIGHTS[sole_idx])
                scene.gltf(upper_url).move(z=HEIGHTS[sole_idx] + 0.1)

            for key, label in variant_labels.items():
                label.set_text(PARTS[key][selected[key]])

        def recolor_value(key: str, color: str) -> None:
            if not session_valid():
                return
            if not COLOR_RE.fullmatch(color or ''):
                return

            color = color.lower()
            selected[key] = color
            set_draft_design(selected, user_id)

            picker = pickers.get(key)
            if picker is not None and picker.value != color:
                picker.set_value(color)

            draw_slipper()

        def recolor_event(key: str, event) -> None:
            recolor_value(key, event.value or '')

        async def change_part(key: str, step: int) -> None:
            if not session_valid():
                return

            selected[key] = (selected[key] + step) % len(PARTS[key])
            set_draft_design(selected, user_id)
            draw_slipper()

        def set_camera_view(camera: dict) -> None:
            if not session_valid():
                return

            # Останавливаем вращение перед сменой ракурса.
            ui.run_javascript(f'''
                const state = window.__tapkiCameraHold_{scene.id};
                if (state && state.stop) state.stop();
            ''')

            scene.move_camera(**camera)

        async def logout() -> None:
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
                    with ui.scene(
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
                    ) as scene:
                        pass

                    ui.label(
                        'Удерживай стрелку для вращения · Колёсико мыши — приближение'
                    ).classes('text-sm text-slate-500')

                    with ui.row().classes(
                        'w-full items-center justify-center gap-2 flex-wrap'
                    ):
                        ui.button(
                            'Вид снизу',
                            on_click=lambda: set_camera_view(CAMERA_BOTTOM),
                        ).props('outline rounded color=primary')
                        ui.button(
                            'Вид сбоку',
                            on_click=lambda: set_camera_view(CAMERA_SIDE),
                        ).props('outline rounded color=primary')
                        ui.button(
                            'Вид сверху',
                            on_click=lambda: set_camera_view(CAMERA_TOP),
                        ).props('outline rounded color=primary')

                    ui.label('Поворот ракурса').classes(
                        'w-full text-center text-sm font-semibold text-slate-600'
                    )

                    with ui.column().classes('w-full items-center gap-1'):
                        rotate_up = ui.button(icon='arrow_upward').props(
                            'round outline color=primary'
                        ).style('touch-action:none;user-select:none;-webkit-user-select:none')

                        with ui.row().classes('items-center justify-center gap-2'):
                            rotate_left = ui.button(icon='arrow_back').props(
                                'round outline color=primary'
                            ).style('touch-action:none;user-select:none;-webkit-user-select:none')
                            rotate_down = ui.button(icon='arrow_downward').props(
                                'round outline color=primary'
                            ).style('touch-action:none;user-select:none;-webkit-user-select:none')
                            rotate_right = ui.button(icon='arrow_forward').props(
                                'round outline color=primary'
                            ).style('touch-action:none;user-select:none;-webkit-user-select:none')

                    rotate_up.tooltip('Удерживай для вращения вверх')
                    rotate_down.tooltip('Удерживай для вращения вниз')
                    rotate_left.tooltip('Удерживай для вращения влево')
                    rotate_right.tooltip('Удерживай для вращения вправо')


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
                                on_click=lambda k=key: change_part(k, -1),
                            ).props('flat dense')

                            variant_labels[key] = ui.label(
                                PARTS[key][selected[key]]
                            ).classes('flex-1 text-center text-sm')

                            ui.button(
                                '▶',
                                on_click=lambda k=key: change_part(k, 1),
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
                            on_change=lambda event, k=key: recolor_event(k, event),
                        ).classes('w-full')

                    ui.separator()
                    ui.button(
                        'Перейти в личный кабинет',
                        icon='person',
                        on_click=lambda: ui.navigate.to('/profile'),
                    ).classes('w-full')

        # Вращаем камеру в браузере, чтобы не отправлять запрос на каждом кадре.
        draw_slipper()
        scene.move_camera(**CAMERA_DEFAULT)
        try:
            await scene.initialized()
        except RuntimeError:
            ui.notify('Браузер не смог открыть 3D-сцену.', type='warning')
            return

        rotation_js = r'''
        (() => {
            const sceneElement = getElement(__SCENE_ID__);
            if (!sceneElement || !sceneElement.camera || !sceneElement.controls) return;

            const key = '__tapkiCameraHold___SCENE_ID__';
            const previous = window[key];
            if (previous && previous.cleanup) previous.cleanup();

            const configureControls = () => {
                const controls = sceneElement.controls;
                controls.enableRotate = false;
                controls.enablePan = false;
                controls.enableZoom = true;
                controls.enableDamping = true;
                controls.dampingFactor = 0.08;
                controls.minDistance = 3;
                controls.maxDistance = 18;
            };
            // При смене оси верха NiceGUI пересоздаёт управление камерой.
            const createControls = sceneElement.create_controls;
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

            const state = {
                direction: null,
                frame: 0,
                lastTime: 0,
                handlers: [],
                stop: null,
                cleanup: null,
            };

            const stop = () => {
                state.direction = null;
                state.lastTime = 0;
                if (state.frame) cancelAnimationFrame(state.frame);
                state.frame = 0;
            };
            state.stop = stop;

            const rotateVector = (vector, axis, angle) => {
                vector.applyAxisAngle(axis, angle);
                return vector;
            };

            const tick = (time) => {
                if (!state.direction) {
                    state.frame = 0;
                    state.lastTime = 0;
                    return;
                }

                const camera = sceneElement.camera;
                const controls = sceneElement.controls;
                if (!camera || !controls) {
                    state.frame = requestAnimationFrame(tick);
                    return;
                }

                const dt = state.lastTime
                    ? Math.min((time - state.lastTime) / 1000, 0.04)
                    : 0;
                state.lastTime = time;

                if (dt > 0) {
                    // При вращении сохраняем расстояние до модели.
                    const target = controls.target.clone();
                    const offset = camera.position.clone().sub(target);
                    const radius = offset.length();

                    if (radius > 0.001) {
                        const speed = 1.15; // radians per second

                        if (state.direction === 'left' || state.direction === 'right') {
                            const worldUp = camera.up.clone().set(0, 0, 1);
                            const angle = (state.direction === 'right' ? 1 : -1) * speed * dt;
                            rotateVector(offset, worldUp, angle);
                            rotateVector(camera.up, worldUp, angle).normalize();
                        } else {
                            const polar = Math.acos(Math.max(-1, Math.min(1, offset.z / radius)));
                            const requestedDelta = (state.direction === 'up' ? -1 : 1) * speed * dt;
                            const nextPolar = Math.max(0.12, Math.min(Math.PI - 0.12, polar + requestedDelta));
                            const angle = nextPolar - polar;

                            if (Math.abs(angle) > 0.000001) {
                                const forward = target.clone().sub(camera.position).normalize();
                                const rightAxis = forward.cross(camera.up.clone()).normalize();
                                rotateVector(offset, rightAxis, angle);
                                rotateVector(camera.up, rightAxis, angle).normalize();
                            }
                        }

                        camera.position.copy(target.add(offset));
                        camera.lookAt(controls.target);
                        controls.update();
                    }
                }

                state.frame = requestAnimationFrame(tick);
            };

            const start = (direction, element) => (event) => {
                if (event.button !== undefined && event.button !== 0) return;
                event.preventDefault();
                state.direction = direction;
                state.lastTime = 0;
                sceneElement.camera_tween?.stop();
                try { element.setPointerCapture(event.pointerId); } catch (_) {}
                if (!state.frame) state.frame = requestAnimationFrame(tick);
            };

            const stopHandler = () => stop();

            Object.entries(buttons).forEach(([direction, element]) => {
                if (!element) return;
                const onDown = start(direction, element);
                element.addEventListener('pointerdown', onDown, {passive: false});
                element.addEventListener('pointerup', stopHandler);
                element.addEventListener('pointercancel', stopHandler);
                element.addEventListener('lostpointercapture', stopHandler);
                state.handlers.push([element, 'pointerdown', onDown]);
                state.handlers.push([element, 'pointerup', stopHandler]);
                state.handlers.push([element, 'pointercancel', stopHandler]);
                state.handlers.push([element, 'lostpointercapture', stopHandler]);
            });

            window.addEventListener('pointerup', stopHandler);
            window.addEventListener('pointercancel', stopHandler);
            window.addEventListener('blur', stopHandler);

            state.cleanup = () => {
                stop();
                sceneElement.create_controls = createControls;
                state.handlers.forEach(([element, eventName, handler]) => {
                    element.removeEventListener(eventName, handler);
                });
                window.removeEventListener('pointerup', stopHandler);
                window.removeEventListener('pointercancel', stopHandler);
                window.removeEventListener('blur', stopHandler);
            };

            window[key] = state;
        })();
        '''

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


