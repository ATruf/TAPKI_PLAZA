from nicegui import app, ui

from app.config import ASSETS, HOST, PORT
from app.db import init_db
from app.pages import register_pages

app.on_startup(init_db)
register_pages()

if __name__ == "__main__":
    ui.run(
        title="TAPKI PLAZA",
        favicon=str(ASSETS / "i1.png"),
        host=HOST,
        port=PORT,
        reload=False,
        storage_secret="local",
    )