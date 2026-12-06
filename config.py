import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'

_db_path = os.environ.get('TAPKI_DB_PATH', '').strip() or 'tapki_plazza.db'
DB_PATH = (ROOT / Path(_db_path).expanduser()).resolve()

HOST = os.environ.get('TAPKI_HOST', '127.0.0.1')
PORT = int(os.environ.get('TAPKI_PORT', '8080'))

PARTS = {
    'sole_idx': ['Подошва 1', 'Подошва 2', 'Подошва 3'],
    'insole_idx': ['Обычная стелька', 'МАЧО МЭН — рельеф'],
    'upper_idx': ['V-образный ремешок', 'Широкая союзка', 'Сабо с ремешком'],
}
COLORS = {'sole_color': '#35434d', 'bed_color': '#eadac5', 'upper_color': '#518e94'}
HEIGHTS = [.26, .42, .56]
