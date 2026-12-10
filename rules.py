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


_LETTER = re.compile(r"[^\W\d_]")


def _groups(token):
    """Группы цифр в токене без букв: '2,6' -> ['2','6'], '(2..6)' -> ['2','6'], '-' -> [].
    Для токена с буквами возвращает None."""
    t = _PREFIX.sub("", token, count=1)
    if _LETTER.search(t):
        return None
    return re.findall(r"\d+", t)


_JOIN = ".,:;-_"


def _shape(token):
    """(группы цифр, знак в начале, знак в конце) для токена без букв; None, если в токене есть буквы."""
    t = _PREFIX.sub("", token, count=1)
    if _LETTER.search(t):
        return None
    g = re.findall(r"\d+", t)
    if not g:
        return [], False, False
    return g, t[0] in _JOIN, t[-1] in _JOIN


def _extract_ids(words):
    """Номера пунктов в начале причины и «хвост» - всё, что после них.
    Между цифрами одного номера может стоять любой знак (точки, запятые, двоеточия, дефисы), в том числе со пробелами:
    2.6, 2,6, 2..6, 2:6, 2 . 6, 2. 6, 2,2,5, (2.6), п.2,6. Одни лишь пробелы соединяют только первые две цифры («2 6»).
    Возвращает (ids, rest): rest - слова, которые не удалось разобрать как номер."""
    # «2.7,3.2» (4 группы без пробелов) - это два номера через запятую
    exp = []
    for w in words:
        g = _groups(w)
        if g is not None and len(g) > 3 and re.search(r"[,;]", w):
            exp.extend(p for p in re.split(r"[,;]+", w) if p)
        else:
            exp.append(w)
    words = exp

    ids = []
    cur = []          # цифровые группы номера, который сейчас собираем
    start = 0         # индекс слова, с которого начался текущий номер
    joiner = False    # перед текущим токеном стоял знак (точка, запятая и т.п.)

    def flush():
        """Завершает текущий номер. False, если номер некорректный (например одиночная цифра)."""
        nonlocal cur
        if not cur:
            return True
        ok = 2 <= len(cur) <= 3 and all(len(g) <= 2 for g in cur)
        if ok:
            pid = ".".join(str(int(g)) for g in cur)
            if pid not in ids:
                ids.append(pid)
        cur = []
        return ok

    for i, w in enumerate(words):
        if not ids and not cur and _PREFIX_WORD.match(w):
            continue
        sh = _shape(w)
        if sh is not None:
            g, lead, trail = sh
            if not g:  # только знаки (например "-" или "."): значит, дальше число продолжает номер
                if cur:
                    joiner = True
                continue
            sep = joiner or lead
            if cur and len(cur) + len(g) <= 3 and (sep or len(cur) == 1):
                cur += g  # «2 . 6», «2. 6», «2 6»
            else:
                if not flush():
                    return ids, words[start:]
                cur = list(g)
                start = i
            joiner = trail
            continue
        if not flush():
            return ids, words[start:]
        if not ids:
            return ids, words[i:]
        nxt = _groups(words[i + 1]) if i + 1 < len(words) else None
        if w in ("и", "and") and nxt:  # «2.7 и 3.2»
            joiner = False
            continue
        return ids, words[i:]
    if not flush():
        return ids, words[start:]
    return ids, []


def _first_word(s):
    parts = s.strip().split()
    return re.sub(r"^[(\[]+|[.:;!?)\]]+$", "", parts[0]) if parts else ""


ERR_REASON = "Ошибка в причине"
ERR_DURATION = "Ошибка в сроке"
ERR_TYPE = "Ошибка в типе наказания"


def _type_name(kind, case="nom"):
    if case == "gen":
        return "бана" if kind == BAN else "мута"
    return "бан" if kind == BAN else "мут"


def fmt_seconds(s):
    """Секунды -> '3 д', '2 ч', '30 мин'."""
    for size, name in ((86400, "д"), (3600, "ч"), (60, "мин")):
        if s % size == 0:
            return f"{s // size} {name}"
    return f"{s} с"


def check(kind, duration, reason, ignored_reasons=(), ignored_phrases=(), allowed_tails=("by",)):
    """kind: 'ban' | 'mute'. Остальные типы пропускаются."""
    if kind not in (BAN, MUTE):
        return Result(True, [])

    reason_raw = (reason or "").strip()
    reason_l = re.sub(r"[+/;&]", " ", reason_raw.lower())
    reason_l = re.sub(r"(?<=\s),|,(?=\s)", " ", reason_l)  # «2.7, 3.2» - список; «2,2,5» - один номер

    if reason_raw:
        first = _first_word(reason_l)
        for ig in ignored_reasons:
            if ig and first == ig.strip().lower():
                return Result(True, [])
        norm = " ".join(reason_raw.lower().replace("ё", "е").split())
        for ph in ignored_phrases:  # фраза в любом месте причины, например «2.6 by Amper» (е и ё не различаются)
            if ph and ph.strip().lower().replace("ё", "е") in norm:
                return Result(True, [])

    problems = []  # пары (заголовок, текст), например ("Ошибка в сроке", "1 ч вместо 2 ч")
    ids = []  # порядок важен, дубликаты не нужны

    if not reason_raw:
        problems.append((ERR_REASON, "причина не указана"))
    else:
        found, rest = _extract_ids(reason_l.split())
        ids.extend(found)
        if not ids:
            problems.append((ERR_REASON, "нет номера пункта"))
        else:
            if any(i not in RULES for i in ids):
                problems.append((ERR_REASON, "несуществующая причина"))
            # Лишнее число сразу после номера («2.6 6») - ошибка, но только если за ним больше ничего нет.
            # Если дальше идёт слово (или «by ник»), причина считается корректной.
            tails = [t.strip().lower() for t in allowed_tails]
            extra = []
            followed = False
            for tok in rest:
                g = _groups(tok)
                if g is None or tok.strip(".,:;!?()[]") in tails:  # слово или «by»: после числа что-то идёт
                    followed = True
                    break
                if g:
                    extra.append(tok)
            if extra and not followed:
                problems.append((ERR_REASON, "лишнее число в причине: «" + " ".join(extra) + "»"))

    seconds = None
    dur = (duration or "").strip()
    if not dur:
        problems.append((ERR_DURATION, "не указан (перманентное наказание)"))
    else:
        seconds = parse_duration(dur)
        if seconds is None:
            problems.append((ERR_DURATION, f"«{dur}» не распознан или перманентный"))

    if ids and all(i in RULES for i in ids) and seconds is not None:
        e = None
        if len(ids) == 1:
            e = RULES[ids[0]]
        else:
            combos = [c for c in COMBOS if len(ids) == len(c.ids) and set(ids) == set(c.ids)]
            if combos:
                e = combos[0]
            else:
                problems.append((ERR_REASON, "недопустимое сочетание пунктов: " + " + ".join(ids)
                                 + " (плюс только с 2.7, 2.7.1, 2.7.2)"))
        if e is not None:
            if e.kind != kind:
                problems.append((ERR_TYPE, f"{_type_name(kind)} вместо {_type_name(e.kind, 'gen')}"))
            if seconds not in e.seconds:
                allowed = " или ".join(fmt_seconds(s) for s in sorted(e.seconds))
                problems.append((ERR_DURATION, f"{fmt_seconds(seconds)} вместо {allowed}"))

    return Result(False, problems)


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
            
