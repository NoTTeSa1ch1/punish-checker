"""Разовая проверка для GitHub Actions: берёт новые сообщения чатов с прошлого запуска и проверяет их.
Состояние (id последнего сообщения) хранится в state.json, его между запусками сохраняет actions/cache.
При самом первом запуске старые сообщения НЕ проверяются, отсчёт идёт с текущего момента.
"""
import asyncio
import json
import os
import sys
from pathlib import Path

import watcher as w

STATE = Path(os.environ.get("STATE_FILE", "state.json"))


async def run():
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    w.PENDING.update(state.get("pending", {}))
    await w.client.connect()
    if not await w.client.is_user_authorized():
        sys.exit("TG_SESSION недействительна: создайте её заново (python make_session.py)")
    await w.client.get_dialogs()  # нужно, чтобы Telethon узнал чаты по id
    checked = 0
    try:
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
    finally:
        state["pending"] = w.PENDING
        STATE.write_text(json.dumps(state))
        await w.client.disconnect()
    print(f"Проверено сообщений: {checked}; некорректных: {w.STATS['incorrect']}; "
          f"снятий: {w.STATS['undo']}; сопоставлено: {w.STATS['matched']}; ждут снятия: {len(w.PENDING)}")


if __name__ == "__main__":
    if not w.WATCH:
        sys.exit("Не задан WATCH_CHATS")
    asyncio.run(run())
