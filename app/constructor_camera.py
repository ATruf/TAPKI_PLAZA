from nicegui import ui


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


def move_camera(scene, preset):
    # Останавливаем вращение перед сменой ракурса.
    ui.run_javascript(f'''
        const state = window.__tapkiCameraHold_{scene.id};
        if (state && state.stop) state.stop();
    ''')

    scene.move_camera(**preset)


def bind_rotation(scene, rotate_up, rotate_down, rotate_left, rotate_right):
    # Камера вращается в браузере без запросов к серверу на каждом кадре.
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
