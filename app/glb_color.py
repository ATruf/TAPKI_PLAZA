import json
import os
import struct
from pathlib import Path

from .validation import COLOR_RE

# Тип JSON-блока в формате GLB
_JSON_CHUNK = 0x4E4F534A


# Преобразование HEX-цвета в RGB со значениями от 0 до 1
def _rgb(color: str) -> list[float]:
    if not isinstance(color, str) or not COLOR_RE.fullmatch(color):
        raise ValueError('Color must be a #RRGGBB value')
    return [int(color[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]


# Расчет яркости цвета
def _luma(rgb: list[float]) -> float:
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


# Создание модели с новым цветом
def make_color_variant(source: Path, color: str, cache_dir: Path, *, preserve_contrast: bool = False) -> Path:
    rgb = _rgb(color)
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / f'{source.stem}_{color[1:].lower()}.glb'
    # Проверка актуальности сохраненной модели
    if target.exists() and target.stat().st_mtime_ns >= source.stat().st_mtime_ns:
        return target

    # Чтение файла и проверка заголовка GLB
    data = source.read_bytes()
    if len(data) < 20:
        raise ValueError(f'Invalid GLB: {source}')
    magic, version, total_length = struct.unpack_from('<4sII', data, 0)
    if magic != b'glTF' or version != 2 or total_length != len(data):
        raise ValueError(f'Unsupported or damaged GLB: {source}')

    # Чтение блоков GLB
    chunks = []
    offset = 12
    json_found = False
    while offset < len(data):
        if offset + 8 > len(data):
            raise ValueError(f'Truncated GLB chunk: {source}')
        chunk_length, chunk_type = struct.unpack_from('<II', data, offset)
        offset += 8
        chunk = data[offset:offset + chunk_length]
        if len(chunk) != chunk_length:
            raise ValueError(f'Truncated GLB payload: {source}')
        offset += chunk_length
        # Изменение материалов в JSON-блоке
        if chunk_type == _JSON_CHUNK:
            doc = json.loads(chunk.decode('utf-8').rstrip(' \t\r\n\0'))
            materials = doc.setdefault('materials', [])
            # Создание материала при его отсутствии
            if not materials:
                materials.append({'name': 'TAPKI PLAZA recolorable rubber', 'pbrMetallicRoughness': {}})
                for mesh in doc.get('meshes', []):
                    for primitive in mesh.get('primitives', []):
                        primitive['material'] = 0
            default_color = [1, 1, 1, 1]
            # Яркость первого материала для сравнения
            base_color = materials[0].get('pbrMetallicRoughness', {}).get('baseColorFactor', default_color)
            base_luma = max(_luma(base_color), 0.015)
            for material in materials:
                pbr = material.setdefault('pbrMetallicRoughness', {})
                factor = pbr.get('baseColorFactor', default_color)
                multiplier = 1.0
                # Сохранение различий в яркости материалов
                if preserve_contrast:
                    ratio = _luma(factor) / base_luma
                    multiplier = max(0.38, min(1.0, ratio))
                # Новый цвет, прозрачность и свойства материала
                pbr['baseColorFactor'] = [c * multiplier for c in rgb] + [factor[3]]
                pbr['metallicFactor'] = 0.0
                pbr['roughnessFactor'] = max(float(pbr.get('roughnessFactor', 0.82)), 0.72)
            # Кодирование JSON и выравнивание до 4 байт
            encoded = json.dumps(doc, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
            encoded += b' ' * ((4 - len(encoded) % 4) % 4)
            chunk = encoded
            json_found = True
        chunks.append(struct.pack('<II', len(chunk), chunk_type) + chunk)
    if not json_found:
        raise ValueError(f'GLB JSON chunk missing: {source}')
    # Сборка GLB с обновленным заголовком
    body = b''.join(chunks)
    output = struct.pack('<4sII', b'glTF', 2, 12 + len(body)) + body
    # Запись через временный файл
    temp = target.with_suffix('.tmp')
    temp.write_bytes(output)
    os.replace(temp, target)
    return target
