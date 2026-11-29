"""Проверка новых сообщений чатов для GitHub Actions.

LOOP_SECONDS=0   - один проход и выход (как раньше).
LOOP_SECONDS=280 - один запуск живёт ~280 секунд и каждые POLL_INTERVAL секунд (по умолчанию 20) проверяет чаты.
Состояние (id последнего сообщения и ожидающие снятия наказания) хранится в state.json, его между запусками
сохраняет actions/cache. При самом первом запуске старые сообщения НЕ проверяются.
"""
import asyncio
import json
import os
import sys
import time
from pathlib import Path

import watcher as w

STATE = Path(os.environ.get("STATE_FILE", "state.json"))
LOOP = int(float(os.environ.get("LOOP_SECONDS", "0") or 0))
INTERVAL = max(1, int(float(os.environ.get("POLL_INTERVAL", "20") or 20)))


async def poll_once(state) -> int:
    checked = 0
    for chat in w.WATCH:
        key = str(chat)
        if key not in state:
            last = await w.client.get_messages(chat, limit=1)
            state[key] = last[0].id if last else 0
            continue
        msgs = [m async for m in w.client.iter_messages(chat, min_id=state[key], reverse=True, limit=300)]
        for m in msgs:
            await w.handle_text(m.raw_text, m.date.timestamp())
            state[key] = max(state[key], m.id)
            checked += 1
    return checked


async def run():
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    w.PENDING.update(state.get("pending", {}))
    await w.client.connect()
    if not await w.client.is_user_authorized():
        sys.exit("TG_SESSION недействительна: создайте её заново (python make_session_qr.py)")
    await w.client.get_dialogs()  # нужно, чтобы Telethon узнал чаты по id
    checked = 0
    passes = 0
    deadline = time.monotonic() + LOOP
    try:
        while True:
            try:
                checked += await poll_once(state)
                passes += 1
            except Exception as e:  # noqa: BLE001  (сбой сети и т.п. - пробуем на следующем проходе)
                print("Ошибка прохода:", type(e).__name__)
            if time.monotonic() + INTERVAL >= deadline:
                break
            await asyncio.sleep(INTERVAL)
    finally:
        state["pending"] = w.PENDING
        STATE.write_text(json.dumps(state))
        await w.client.disconnect()
    print(f"Проходов: {passes}; проверено сообщений: {checked}; некорректных: {w.STATS['incorrect']}; "
          f"снятий: {w.STATS['undo']}; сопоставлено: {w.STATS['matched']}; ждут снятия: {len(w.PENDING)}")


if __name__ == "__main__":
    if not w.WATCH:
        sys.exit("Не задан WATCH_CHATS")
    asyncio.run(run())
