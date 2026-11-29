"""Создаёт TG_SESSION входом по QR-коду (без кода из SMS). Запускать у себя на компьютере.

Перед запуском:  pip install "qrcode[pil]"
"""
import asyncio
import getpass
import os

import qrcode
from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError
from telethon.sessions import StringSession


async def main():
    api_id = int(os.environ.get("API_ID") or input("API_ID: "))
    api_hash = os.environ.get("API_HASH") or input("API_HASH: ")
    client = TelegramClient(StringSession(), api_id, api_hash)
    await client.connect()
    qr = await client.qr_login()
    while True:
        qrcode.make(qr.url).save("qr.png")
        try:
            os.startfile("qr.png")  # Windows: откроет картинку
        except Exception:  # noqa: BLE001
            print("Откройте файл qr.png из этой папки")
        print("Telegram на телефоне -> Настройки -> Устройства -> Подключить устройство -> наведите камеру на qr.png")
        try:
            await qr.wait(60)
            break
        except asyncio.TimeoutError:
            await qr.recreate()  # QR живёт ~30-60 с, делаем новый
            print("QR обновлён, отсканируйте новый")
        except SessionPasswordNeededError:
            await client.sign_in(password=getpass.getpass("Пароль двухфакторной защиты (символы не видны): "))
            break
    print("\nTG_SESSION (храните как пароль, никому не показывайте):\n")
    print(client.session.save())
    await client.disconnect()
    try:
        os.remove("qr.png")
    except OSError:
        pass


asyncio.run(main())
