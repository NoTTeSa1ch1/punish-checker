"""Создаёт строку сессии для GitHub Actions (секрет TG_SESSION). Запускать у себя на компьютере."""
import os

from telethon.sessions import StringSession
from telethon.sync import TelegramClient

api_id = int(os.environ.get("API_ID") or input("API_ID: "))
api_hash = os.environ.get("API_HASH") or input("API_HASH: ")
with TelegramClient(StringSession(), api_id, api_hash) as c:  # спросит телефон и код
    print("\nTG_SESSION (храните как пароль, никому не показывайте):\n")
    print(c.session.save())
