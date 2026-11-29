"""Следит за чатом Telegram и проверяет, корректно ли выдано наказание.

Читает чат от имени вашего аккаунта (Telethon), потому что обычный бот НЕ видит сообщения других ботов.
Вердикт отправляет через вашего бота (BOT_TOKEN) в REPORT_CHAT_ID, а без бота - в «Избранное».

Запуск:  python watcher.py --list   (показать id чатов)
         python watcher.py          (работа)
"""
from __future__ import annotations

import asyncio
import html
import json
import os
import sys
import urllib.request
from pathlib import Path

from telethon import TelegramClient, events
from telethon.sessions import StringSession

from parser import parse
from rules import check


def load_env():
    p = Path(__file__).with_name(".env")
    if p.is_file():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def csv(name, default=""):
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


def chat_ref(s):
    return int(s) if s.lstrip("-").isdigit() else s


load_env()
API_ID = int(os.environ.get("API_ID", "0") or 0)
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
REPORT_CHAT = os.environ.get("REPORT_CHAT_ID", "")
WATCH = [chat_ref(x) for x in csv("WATCH_CHATS")]
IGNORED_REASONS = csv("IGNORED_REASONS", "test,тест")
IGNORED_MODERATORS = [x.lower() for x in csv("IGNORED_MODERATORS", "Console,BbIJABNPOBATEJb,Ampermetorka,xan1keo,FYNYX,n3rty_,slavabeta")]
REPORT_CORRECT = os.environ.get("REPORT_CORRECT", "false").lower() in ("1", "true", "yes")

# В GitHub Actions сессия приходит строкой (TG_SESSION), локально - файлом session.session
TG_SESSION = os.environ.get("TG_SESSION", "")
client = TelegramClient(StringSession(TG_SESSION) if TG_SESSION else str(Path(__file__).with_name("session")),
                        API_ID, API_HASH)


def _bot_send(text: str):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    data = json.dumps({"chat_id": chat_ref(REPORT_CHAT), "text": text, "parse_mode": "HTML",
                       "disable_web_page_preview": True}).encode()
    req = urllib.request.Request(url, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        r.read()


async def send(text: str):
    try:
        if BOT_TOKEN and REPORT_CHAT:
            await asyncio.to_thread(_bot_send, text)
        else:
            await client.send_message("me", text, parse_mode="html")
    except Exception as e:  # noqa: BLE001
        print("Не удалось отправить вердикт:", e)


def verdict(p, problems):
    head = "🚨 <b>НЕКОРРЕКТНОЕ НАКАЗАНИЕ</b>" if problems else "✅ <b>Наказание корректно</b>"
    out = [head,
           f"Игрок: <code>{html.escape(p.player)}</code>",
           f"Модератор: <code>{html.escape(p.moderator)}</code>",
           f"Выдано: {html.escape(p.title)}"
           + (f", срок {html.escape(p.duration)}" if p.duration else "")
           + (f", причина «{html.escape(p.reason)}»" if p.reason else "")]
    out += ["• " + html.escape(x) for x in problems]
    return "\n".join(out)


async def handle_text(text: str):
    p = parse(text or "")
    if p is None or p.moderator.lower() in IGNORED_MODERATORS:
        return
    r = check(p.kind, p.duration, p.reason, IGNORED_REASONS)
    if r.skipped:
        return
    if r.incorrect:
        await send(verdict(p, r.problems))
    elif REPORT_CORRECT:
        await send(verdict(p, []))


@client.on(events.NewMessage(chats=WATCH or None))
async def on_message(event):
    await handle_text(event.raw_text)


async def list_chats():
    async for d in client.iter_dialogs():
        if d.is_group or d.is_channel:
            print(f"{d.id:>16}  {d.name}")


def main():
    if not API_ID or not API_HASH:
        sys.exit("Заполните API_ID и API_HASH в .env (получить на https://my.telegram.org)")
    if "--list" in sys.argv:
        with client:
            client.loop.run_until_complete(list_chats())
        return
    if not WATCH:
        sys.exit("Укажите WATCH_CHATS в .env. Список id: python watcher.py --list")
    print("Слежу за чатами:", WATCH)
    with client:
        client.run_until_disconnected()


if __name__ == "__main__":
    main()
