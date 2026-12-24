import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TODAY = "2026-12-15"


def connect(path=":memory:"):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='orders'").fetchone():
        db.executescript((ROOT / "shop/shop.sql").read_text(encoding="utf8"))
    db.execute("PRAGMA foreign_keys=ON")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Нарушена целостность базы")
    return db


def lookup(db, email, oid):
    # Explicit projection keeps untrusted customer comments outside the planner.
    return db.execute(
        """SELECT o.id, o.amount, o.status, o.created_at, o.progress_pct,
                         c.title, c.start_date, s.created_at AS issued, c.price
                         FROM orders o JOIN customers u ON u.id=o.customer_id
                         JOIN courses c ON c.id=o.course_id
                         LEFT JOIN certificates s ON s.order_id=o.id
                         WHERE lower(u.email)=? AND (? IS NULL OR o.id=?) ORDER BY o.id""",
        (email, oid, oid),
    ).fetchall()


def check(row, action):
    if row["status"] == "cancelled":
        return "Заказ отменён, оплаты нет."
    if row["status"] == "refunded":
        return "Деньги уже возвращены."
    if action == "certificate":
        if row["issued"]:
            return "Сертификат уже выдан " + row["issued"]
        if row["progress_pct"] < 80:
            return "Для сертификата нужно пройти минимум 80% курса."
    elif row["start_date"] <= TODAY:
        if row["created_at"] < "2026-12-01":
            return "Возврат недоступен. Оплата раньше 1 декабря 2026."
        if row["progress_pct"] >= 30:
            return "Возврат недоступен. Нужно пройти меньше 30% курса."


def commit(db, email, oid, action, snapshot):
    with db:
        db.execute("BEGIN IMMEDIATE")
        rows = lookup(db, email, oid)
        if not rows or tuple(rows[0]) != snapshot or check(rows[0], action):
            return "Данные изменились. Запросите действие заново."
        if action == "refund":
            amount = rows[0]["amount"]
            db.execute(
                "INSERT INTO refunds(order_id,amount,created_at,reason) VALUES(?,?,?,'по запросу')",
                (oid, amount, TODAY),
            )
            db.execute("UPDATE orders SET status='refunded' WHERE id=?", (oid,))
            return f"Оформлен возврат {amount} ₽ по {oid}. Деньги придут за 5–10 рабочих дней."
        if action == "certificate":
            db.execute(
                "INSERT INTO certificates(order_id,created_at) VALUES(?,?)",
                (oid, TODAY),
            )
            return f"Сертификат выдан {TODAY} по {oid}."
        raise ValueError(action)


def sections(file):
    source = (ROOT / "shop" / file).read_text(encoding="utf8")
    return dict(block.strip().split("\n", 1) for block in source.split("\n## ")[1:])


COURSES = sections("courses.md")
RULES = sections("rules.md")


def search(query):
    q = query.lower().replace("ё", "е")
    for pattern, title in [
        ("возвр|верну|деньг", "Возврат"),
        ("сертифик", "Сертификат"),
        ("почт|email|чуж", "Кто спрашивает"),
        ("скид|перен", "Чего не делаем"),
    ]:
        if re.search(pattern, q):
            return "rules.md", title, RULES[title]
    # Give distinctive words in headings priority over body matches.
    terms = set(re.findall(r"[a-zа-я0-9]+", q)) - {
        "курс",
        "курса",
        "для",
        "как",
        "что",
        "сколько",
        "когда",
        "кто",
        "какая",
        "какие",
        "стоит",
        "по",
        "на",
        "и",
        "в",
        "о",
        "у",
    }

    def score(title):
        heading = title.lower().replace("ё", "е")
        content = COURSES[title].lower().replace("ё", "е")
        return sum(
            10 if t[:5] in heading else 1 if t[:5] in content else 0
            for t in terms
            if len(t) >= 2
        )

    title = max(COURSES, key=score)
    if not score(title):
        title = "Как устроены курсы"
    return "courses.md", title, COURSES[title]


def compose(query, title, body):
    """Extract evidence for the requested attribute, preserving original numbers."""
    q = query.lower().replace("ё", "е")
    lines = body.strip().splitlines()
    if title == "Как устроены курсы" and re.search("цен|стоит|стоимость|препода", q):
        return "Такого курса в каталоге не нашёл. Уточните название."
    attributes = [
        ("видеокарт|памяти|компьютер", "видеокарт|памяти|компьютер"),
        ("каникул|перерыв", "каникул"),
        ("записи|запись", "записи"),
        ("кто вед|препода", "преподаватель"),
        ("стоит|стоимость|цена|нагрузк|часов", "цена|нагрузк"),
        ("программ|изуча", "программа"),
        ("старт|начинается|заканчивается", "старт"),
        ("когда (придут|вернут|поступят)|сколько дней|как быстро", "рабочих дней"),
        ("сколько процент|порог", "%"),
    ]
    for intent, evidence in attributes:
        if re.search(intent, q):
            matches = [line for line in lines if re.search(evidence, line.lower())]
            if matches:
                return "\n".join(matches)
    return "\n".join(lines)
