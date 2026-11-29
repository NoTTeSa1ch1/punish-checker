from parser import parse
from rules import check

def run(text, ignored=("test", "by Amper", "by Ampermetorka", "by ampermetorka", "by amper", "тест")):
    p = parse(text)
    if p is None:
        return "NOT-PUNISHMENT"
    r = check(p.kind, p.duration, p.reason, ignored)
    return "SKIP" if r.skipped else ("BAD: " + " | ".join(r.problems) if r.incorrect else "OK")

cases = [
 ("Блокировка\n👤 Игрок: Chickenback\n🛡 Модератор: Aleksei1337\n⏳ Срок: 3 д\n📄 Причина: 2.2.1", "OK"),
 ("Блокировка\n👤 Игрок: acporn223\n🛡 Модератор: Aleksei1337\n⏳ Срок: 5 д\n📄 Причина: 4.1", "OK"),
 ("Кик\n👤 Игрок: zmtShnik\n🛡 Модератор: Console\n📄 Причина: §cАнтиЧит §7| §fПодозрение", "SKIP"),
 ("Блокировка\n👤 Игрок: x\n🛡 Модератор: a\n⏳ Срок: 7 д\n📄 Причина: 2.2.1", "BAD"),
 ("Блокировка\n👤 Игрок: x\n🛡 Модератор: a\n⏳ Срок: 3 д\n📄 Причина: читы", "BAD"),
 ("Блокировка\n👤 Игрок: x\n🛡 Модератор: a\n📄 Причина: 2.2.1", "BAD"),
 ("Блокировка\n👤 Игрок: x\n🛡 Модератор: a\n⏳ Срок: 3 д\n📄 Причина: 9.9", "BAD"),
 ("Мут чата\n👤 Игрок: x\n🛡 Модератор: a\n⏳ Срок: 4 ч\n📄 Причина: 2.2", "OK"),
 ("Блокировка\n👤 Игрок: x\n🛡 Модератор: a\n⏳ Срок: 15 д\n📄 Причина: 2.7+3.2", "OK"),
 ("Блокировка\n👤 Игрок: x\n🛡 Модератор: a\n⏳ Срок: 3 д\n📄 Причина: тест", "SKIP"),
 ("привет всем", "NOT-PUNISHMENT"),
]
bad = 0
for text, want in cases:
    got = run(text)
    ok = got.startswith(want)
    bad += not ok
    print("PASS" if ok else "FAIL", "|", text.splitlines()[0], "|", got)
raise SystemExit(bad)
