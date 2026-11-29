"""Следит за чатом Telegram и проверяет, корректно ли выдано наказание.

Читает чат от имени вашего аккаунта (Telethon), потому что обычный бот НЕ видит сообщения других ботов.
Вердикт отправляет через вашего бота (BOT_TOKEN) в REPORT_CHAT_ID, а без бота - в «Избранное».

Запуск:  python watcher.py --list   (показать id чатов)
         python watcher.py          (работа)

Скрипт запоминает последнее проверенное сообщение каждого чата (state.json). При запуске он сначала проверяет всё,
что появилось, пока он был закрыт, а затем продолжает следить в реальном времени.
"""
from __future__ import annotations

import asyncio
import html
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from telethon import TelegramClient, events
from telethon.sessions import StringSession

from parser import parse
from rules import check


def load_env():
    p = Path(__file__).with_name(".env")
    if p.exists():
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
# Причины, содержащие эту фразу в любом месте («by Amper», «by Ampermetorka» и т.п., регистр не важен)
IGNORED_PHRASES = [x.lower() for x in csv("IGNORED_REASON_PHRASES", "by amper")]
IGNORED_MODERATORS = [x.lower() for x in csv("IGNORED_MODERATORS", "Console,BbIJABNPOBATEJb,Ampermetorka,xan1keo,FYNYX,n3rty_,slavabeta")]
# Сколько минут после некорректного наказания следить за разбаном/размутом
UNDO_WINDOW = int(float(os.environ.get("UNDO_WINDOW_MIN", "60") or 60) * 60)
# ник (в нижнем регистре) -> данные некорректного наказания, ждущего снятия
PENDING: dict = {}
# счётчики для лога (без ников, лог в публичном репозитории виден всем)
STATS = {"incorrect": 0, "undo": 0, "matched": 0}
# Файл с запомненной позицией: id последнего проверенного сообщения каждого чата и ожидающие снятия
STATE_FILE = Path(os.environ.get("STATE_FILE") or Path(__file__).with_name("state.json"))
# При самом первом запуске: 0 = проверять только новое, N = сначала проверить сообщения за последние N часов
FIRST_RUN_HOURS = float(os.environ.get("FIRST_RUN_HOURS", "0") or 0)
SEND_DELAY = float(os.environ.get("SEND_DELAY", "1.5") or 0)  # пауза между вердиктами (лимиты Telegram)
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
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                r.read()
            return
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:  # слишком часто - ждём, сколько просит Telegram
                try:
                    wait = int(json.loads(e.read().decode()).get("parameters", {}).get("retry_after", 5))
                except Exception:  # noqa: BLE001
                    wait = 5
                time.sleep(min(wait + 1, 60))
                continue
            raise


async def send(text: str):
    try:
        if BOT_TOKEN and REPORT_CHAT:
            await asyncio.to_thread(_bot_send, text)
        else:
            await client.send_message("me", text, parse_mode="html")
    except Exception as e:  # noqa: BLE001
        print("Не удалось отправить вердикт:", e)
    if SEND_DELAY:
        await asyncio.sleep(SEND_DELAY)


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


def undo_text(p, pend, ts):
    minutes = max(0, round((ts - pend["ts"]) / 60))
    was = html.escape(pend["title"])
    if pend["duration"]:
        was += ", срок " + html.escape(pend["duration"])
    if pend["reason"]:
        was += ", причина «" + html.escape(pend["reason"]) + "»"
    who = f", снял: <code>{html.escape(p.moderator)}</code>" if p.moderator else ""
    why = f"\nПричина снятия: {html.escape(p.reason)}" if p.reason else ""
    return "\n".join([
        "🔄 <b>Некорректное наказание снято</b>",
        f"Игрок: <code>{html.escape(p.player)}</code>",
        f"Было: {was} (выдал <code>{html.escape(pend['moderator'])}</code>)",
        f"{html.escape(p.title)} через {minutes} мин{who}.{why}",
        "Смотреть не нужно.",
    ])


async def handle_text(text: str, ts=None):
    ts = ts or time.time()
    p = parse(text or "")
    if p is None:
        return
    for k in [k for k, v in PENDING.items() if ts - v["ts"] > UNDO_WINDOW]:
        del PENDING[k]  # окно истекло

    if p.kind == "undo":  # разбан/размут: исключения модераторов тут не действуют
        STATS["undo"] += 1
        pend = PENDING.get(p.player.lower())
        if pend and p.undo_of in ("", pend["kind"]):
            del PENDING[p.player.lower()]
            STATS["matched"] += 1
            await send(undo_text(p, pend, ts))
        return

    if p.moderator.lower() in IGNORED_MODERATORS:
        return
    r = check(p.kind, p.duration, p.reason, IGNORED_REASONS, IGNORED_PHRASES)
    if r.skipped:
        return
    if r.incorrect:
        STATS["incorrect"] += 1
        PENDING[p.player.lower()] = {"ts": ts, "kind": p.kind, "title": p.title, "duration": p.duration,
                                     "reason": p.reason, "moderator": p.moderator}
        await send(verdict(p, r.problems))
    elif REPORT_CORRECT:
        await send(verdict(p, []))


# ------------------------------------------------------------------ состояние и «догон»
STATE: dict = {}
_LOCK = None


def load_state() -> dict:
    try:
        s = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        s = {}
    PENDING.clear()
    PENDING.update(s.get("pending", {}))
    return s


def save_state(state: dict):
    state["pending"] = PENDING
    tmp = STATE_FILE.with_name(STATE_FILE.name + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    tmp.replace(STATE_FILE)


async def _baseline(chat) -> int:
    """С какого сообщения начинать, если этот чат раньше не проверялся."""
    if FIRST_RUN_HOURS > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=FIRST_RUN_HOURS)
        old = await client.get_messages(chat, limit=1, offset_date=cutoff)
        return old[0].id if old else 0
    last = await client.get_messages(chat, limit=1)
    return last[0].id if last else 0


async def catch_up(state: dict) -> int:
    """Проверяет все сообщения, появившиеся после последнего проверенного. Возвращает их число."""
    total = 0
    for chat in WATCH:
        key = str(chat)
        if key not in state:
            state[key] = await _baseline(chat)
            save_state(state)
            if not (FIRST_RUN_HOURS > 0):
                continue
        while True:
            msgs = [m async for m in client.iter_messages(chat, min_id=state[key], reverse=True, limit=300)]
            for m in msgs:
                await handle_text(m.raw_text, m.date.timestamp())
                state[key] = max(state[key], m.id)
                total += 1
            save_state(state)
            if len(msgs) < 300:
                break
    return total


async def catch_up_locked(state: dict) -> int:
    global _LOCK
    if _LOCK is None:
        _LOCK = asyncio.Lock()
    async with _LOCK:
        try:
            return await catch_up(state)
        except Exception as e:  # noqa: BLE001
            print("Ошибка проверки:", type(e).__name__, e)
            return 0


@client.on(events.NewMessage(chats=WATCH or None))
async def on_message(event):
    # Любое новое сообщение = «догнать» всё после последнего проверенного: порядок и пропуски исключены
    await catch_up_locked(STATE)


async def periodic():
    while True:  # подстраховка: вдруг Telegram не доставил событие
        await asyncio.sleep(120)
        await catch_up_locked(STATE)


async def list_chats():
    async for d in client.iter_dialogs():
        if d.is_group or d.is_channel:
            print(f"{d.id:>16}  {d.name}")


async def amain():
    global STATE
    await client.start()  # при первом входе локально спросит телефон и код
    if "--list" in sys.argv:
        await list_chats()
        await client.disconnect()
        return
    await client.get_dialogs()  # чтобы Telegram-библиотека знала чаты по id
    STATE = load_state()
    n = await catch_up_locked(STATE)
    print(f"Проверено сообщений за время простоя: {n}; некорректных: {STATS['incorrect']}")
    print("Слежу за чатами:", WATCH, "(Ctrl+C - выход)")
    asyncio.create_task(periodic())
    await client.run_until_disconnected()


def main():
    if not API_ID or not API_HASH:
        sys.exit("Заполните API_ID и API_HASH в .env (получить на https://my.telegram.org)")
    if "--list" not in sys.argv and not WATCH:
        sys.exit("Укажите WATCH_CHATS в .env. Список id: python watcher.py --list")
    try:
        asyncio.run(amain())
    except KeyboardInterrupt:
        print("Остановлено")


if __name__ == "__main__":
    main()
