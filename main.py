import os
from nicegui import app, ui
from app.config import ASSETS, HOST, PORT
from app.db import init_db
from app.instance_lock import acquire_instance_lock
from app.pages import register_pages

app.on_startup(init_db)
register_pages()

if __name__ == "__main__":
    acquire_instance_lock()
    ui.run(
        title="TAPKI PLAZA",
        favicon=str(ASSETS / "i1.png"),
        reload=False,
        host=HOST,
        port=PORT,
        storage_secret=os.getenv("TAPKI_STORAGE_SECRET", "local"),
    )
