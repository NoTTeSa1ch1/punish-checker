"""Проверка наказаний по пунктам правил.

Логика перенесена из мода (PunishmentRules.java): в причине должен быть номер пункта (2.1, 3.9.2 ...),
а срок обязан входить в допустимые для этого пункта значения. Проверяются только баны и муты.

Таблица правил - в самом низу файла (RULES, COMBOS). Меняйте её под свои правила.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

BAN, MUTE = "ban", "mute"


@dataclass(frozen=True)
class Entry:
    ids: tuple
    kind: str
    raw: str
    seconds: frozenset


@dataclass
class Result:
    skipped: bool
    problems: list

    @property
    def incorrect(self) -> bool:
        return not self.skipped and bool(self.problems)


_DUR = re.compile(r"^(\d+)\s*([a-zа-я]+)$")
_UNITS = {
    "s": 1, "с": 1,
    "m": 60, "мин": 60,
    "h": 3600, "ч": 3600,
    "d": 86400, "д": 86400,
    "w": 604800, "н": 604800,
    "mo": 2592000, "мес": 2592000,
    "y": 31536000, "г": 31536000,
}
_ID = re.compile(r"^\d{1,2}(?:\.\d{1,2}){1,2}$")
_PREFIX_WORD = re.compile(r"^(?:пункт|пп|п|p|rule|#|№)\.?$")
_PREFIX = re.compile(r"^(?:пункт|пп|п|p|rule|#|№)\.?(?=\d)")


def parse_duration(s):
    """'3d' / '12h' / '3 д' / '30 мин' -> секунды; None, если срок не распознан или это perm."""
    if not s:
        return None
    m = _DUR.match(s.strip().lower())
    if not m:
        return None
    unit = _UNITS.get(m.group(2))
    return None if unit is None else int(m.group(1)) * unit


def _parse_all(raw):
    out = set()
    for part in raw.split("/"):
        sec = parse_duration(part)
        if sec is None:
            raise ValueError(f"Неверный срок в таблице правил: {part}")
        out.add(sec)
    return frozenset(out)


RULES: dict = {}
COMBOS: list = []


def rule(pid, kind, raw):
    RULES[pid] = Entry((pid,), kind, raw, _parse_all(raw))


def combo(a, b, kind, raw):
    COMBOS.append(Entry((a, b), kind, raw, _parse_all(raw)))


def _clean_id(token):
    t = _PREFIX.sub("", token, count=1)
    t = re.sub(r"^[(\[]+|[.:;!)\]]+$", "", t)
    return t if _ID.match(t) else None


def _first_word(s):
    parts = s.strip().split()
    return re.sub(r"^[(\[]+|[.:;!?)\]]+$", "", parts[0]) if parts else ""


def _type_name(kind):
    return "БАН" if kind == BAN else "МУТ"


def check(kind, duration, reason, ignored_reasons=(), ignored_phrases=()):
    """kind: 'ban' | 'mute'. Остальные типы пропускаются."""
    if kind not in (BAN, MUTE):
        return Result(True, [])

    reason_raw = (reason or "").strip()
    reason_l = re.sub(r"[+/,;&]", " ", reason_raw.lower())

    if reason_raw:
        first = _first_word(reason_l)
        for ig in ignored_reasons:
            if ig and first == ig.strip().lower():
                return Result(True, [])
        norm = " ".join(reason_raw.lower().split())
        for ph in ignored_phrases:  # фраза в любом месте причины, например «2.6 by Amper»
            if ph and ph.strip().lower() in norm:
                return Result(True, [])

    problems = []
    ids = []  # порядок важен, дубликаты не нужны

    if not reason_raw:
        problems.append("БЕЗ ПРИЧИНЫ")
    else:
        words = reason_l.split()
        for i, w in enumerate(words):
            if not ids and _PREFIX_WORD.match(w):
                continue
            pid = _clean_id(w)
            if pid is not None:
                if pid not in ids:
                    ids.append(pid)
                continue
            if not ids:
                break
            glue = w in ("и", "and")
            if glue and i + 1 < len(words) and _clean_id(words[i + 1]) is not None:
                continue
            break
        if not ids:
            problems.append(f"НЕСУЩЕСТВУЮЩАЯ ПРИЧИНА: ОЖИДАЕТСЯ НОМЕР ПУНКТА (НАПРИМЕР 2.1), ВЫДАНО «{reason_raw}»")
        else:
            unknown = [i for i in ids if i not in RULES]
            if unknown:
                problems.append("НЕСУЩЕСТВУЮЩИЙ ПУНКТ: " + ",".join(unknown))

    seconds = None
    dur = (duration or "").strip()
    if not dur:
        problems.append("СРОК НЕ УКАЗАН (ПЕРМАНЕНТНОЕ НАКАЗАНИЕ)")
    else:
        seconds = parse_duration(dur)
        if seconds is None:
            problems.append(f"ПЕРМАНЕНТНЫЙ ИЛИ НЕРАСПОЗНАННЫЙ СРОК: {dur}")

    if ids and all(i in RULES for i in ids) and seconds is not None:
        if len(ids) == 1:
            applicable = [RULES[ids[0]]]
        else:
            applicable = [c for c in COMBOS if len(ids) == len(c.ids) and set(ids) == set(c.ids)]
            if not applicable:
                problems.append("НЕДОПУСТИМОЕ СОЧЕТАНИЕ ПУНКТОВ: " + " +".join(ids)
                                + " (ПЛЮС ТОЛЬКО С 2.7, 2.7.1, 2.7.2)")
        ok = not applicable
        for e in applicable:
            if e.kind == kind and seconds in e.seconds:
                ok = True
                break
        if not ok:
            allowed = []
            for e in applicable:
                label = ("ПУНКТЫ " + " +".join(e.ids)) if len(e.ids) > 1 else "ПУНКТ " + e.ids[0]
                allowed.append(f"{label}: {_type_name(e.kind)} {e.raw.replace('/', ' / ')}")
            problems.append(f"ВЫДАНО: {_type_name(kind)} {dur}. ДОПУСТИМО — " + "; ".join(allowed))

    return Result(False, [p.upper() for p in problems])


# ---------------------------------------------------------------- ТАБЛИЦА ПРАВИЛ
# rule(пункт, тип, допустимые сроки через "/")    тип: MUTE или BAN
rule("2.1", MUTE, "15d/3h")
rule("2.2", MUTE, "4h")
rule("2.2.1", BAN, "12h/3d")
rule("2.2.2", MUTE, "3d")
rule("2.2.3", MUTE, "1d")
rule("2.2.4", BAN, "15d")
rule("2.2.5", MUTE, "2h")
rule("2.3", BAN, "3h")
rule("2.4", BAN, "3d")
rule("2.5", MUTE, "12h")
rule("2.6", MUTE, "1h")
rule("2.7", BAN, "3d/15d")
rule("2.7.1", BAN, "5d/20d")
rule("2.7.2", BAN, "30d")
rule("2.8", MUTE, "12h")
rule("2.9", MUTE, "3h")
rule("3.1", BAN, "30d")
rule("3.2", BAN, "14d")
rule("3.2.1", BAN, "7d")
rule("3.3", BAN, "14d")
rule("3.4", BAN, "3d")
rule("3.5", BAN, "15d")
rule("3.6", BAN, "10h")
rule("3.7", BAN, "5h")
rule("3.8", BAN, "3h/4h/5h")
rule("3.9", BAN, "3h")
rule("3.9.1", BAN, "3h")
rule("3.9.2", BAN, "12h/3d")
rule("3.9.3", BAN, "5h")
rule("3.10", BAN, "7d")
rule("3.11", BAN, "5d")
rule("3.12", BAN, "3d")
rule("3.13", BAN, "5d")
rule("3.14", BAN, "7d")
rule("3.15", BAN, "7d")
rule("3.16", BAN, "5h")
rule("4.1", BAN, "30d/5d")
rule("4.2", BAN, "30d")
rule("4.3", BAN, "30d")
rule("4.4", BAN, "30d")
rule("4.4.1", BAN, "1d")
rule("4.5", BAN, "20d/30d")
# комбинации через "+": combo(пункт1, пункт2, тип, сроки)
combo("2.7", "3.2", BAN, "14d/15d")
combo("2.7.1", "3.2", BAN, "14d/20d")
combo("2.7.2", "3.2", BAN, "14d/30d")
