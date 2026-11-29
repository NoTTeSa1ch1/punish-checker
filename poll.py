"""Разовая проверка для GitHub Actions: проверяет все новые сообщения после последнего проверенного.
Позиция хранится в state.json, его между запусками сохраняет actions/cache (см. check.yml).
При самом первом запуске старые сообщения НЕ проверяются (если не задан FIRST_RUN_HOURS).
"""
import asyncio
import sys

import watcher as w


async def run():
    state = w.load_state()
    await w.client.connect()
    if not await w.client.is_user_authorized():
        sys.exit("TG_SESSION недействительна: создайте её заново (python make_session_qr.py)")
    await w.client.get_dialogs()  # нужно, чтобы Telethon узнал чаты по id
    checked = 0
    try:
        checked = await w.catch_up(state)
    finally:
        w.save_state(state)  # позиция сохраняется даже при ошибке
        await w.client.disconnect()
    print(f"Проверено сообщений: {checked}; некорректных: {w.STATS['incorrect']}; "
          f"снятий: {w.STATS['undo']}; сопоставлено: {w.STATS['matched']}; ждут снятия: {len(w.PENDING)}")


if __name__ == "__main__":
    if not w.WATCH:
        sys.exit("Не задан WATCH_CHATS")
    asyncio.run(run())
