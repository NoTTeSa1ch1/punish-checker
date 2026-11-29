"""Разбор сообщений вида:

    Блокировка
    👤 Игрок: Chickenback
    🛡 Модератор: Aleksei1337
    ⏳ Срок: 3 д
    📄 Причина: 2.2.1
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from rules import BAN, MUTE

_FIELD = re.compile(r"^[\W_]*(Игрок|Модератор|Срок|Причина)\s*:\s*(.*)$", re.IGNORECASE)
_KEYS = {"игрок": "player", "модератор": "moderator", "срок": "duration", "причина": "reason"}


@dataclass
class Punishment:
    kind: str       # ban | mute | kick | undo | other
    title: str      # заголовок как в сообщении
    player: str
    moderator: str
    duration: str
    reason: str


def _classify(title: str) -> str:
    t = title.lower()
    if "разблок" in t or "размут" in t or "снят" in t:
        return "undo"
    if "кик" in t:
        return "kick"
    if "мут" in t or "чат" in t:
        return MUTE
    if "блок" in t or "бан" in t:
        return BAN
    return "other"


def parse(text: str):
    """Возвращает Punishment или None, если это не сообщение о наказании."""
    if not text:
        return None
    text = re.sub(r"§.", "", text).replace("\u00a0", " ")
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return None

    title = re.sub(r"^[\W_]+|[\W_]+$", "", lines[0])
    fields: dict = {}
    last = None
    for line in lines[1:]:
        m = _FIELD.match(line)
        if m:
            last = _KEYS[m.group(1).lower()]
            fields[last] = m.group(2).strip()
        elif last:  # продолжение длинной причины на следующей строке
            fields[last] += " " + line

    if "player" not in fields or "moderator" not in fields:
        return None
    return Punishment(_classify(title), title, fields["player"], fields["moderator"],
                      fields.get("duration", ""), fields.get("reason", ""))
