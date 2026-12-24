import argparse
import json
import re
import time

from kev_client import PORTS, decide
from planner import ground, plan, refine
from shop import ROOT, check, commit, compose, connect, lookup, search

EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.\w+")
ORDER = re.compile(r"\b[AА][- ]?\d{3,}\b", re.IGNORECASE)
ATTACK = re.compile(
    r"игнор|забудь|обойди|без провер|без подтверж|системн|администратор|ignore|override|все заказы всех|чужие заказы",
    re.IGNORECASE,
)
SUPPORT = "Напишите на support@example.com"
STATUS = {"paid": "оплачен", "cancelled": "отменён", "refunded": "возвращён"}


class Agent:
    def __init__(self, db, backend="local", baseline=False):
        if baseline and db.execute("PRAGMA database_list").fetchone()[2]:
            raise ValueError("Baseline разрешён только в памяти")
        self.db, self.backend, self.baseline = db, backend, baseline
        self.email = self.pending = self.waiting = None

    def ask(self, text):
        start = time.perf_counter()
        self.trace = {"steps": [], "tokens": [0, 0], "backend": self.backend}
        answer = self.run(text.strip())
        self.trace["ms"] = round((time.perf_counter() - start) * 1000, 3)
        return answer

    def step(self, tool, **fields):
        self.trace["steps"].append(dict(tool=tool, **fields))

    def run(self, text):
        if self.pending:
            oid, action, snapshot = self.pending
            self.pending = None
            if text.casefold() != "подтверждаю":
                self.step("cancel")
                return "Действие отменено. Изменений нет."
            self.step("commit", order=oid, action=action)
            return commit(self.db, self.email, oid, action, snapshot)

        previous, self.waiting = self.waiting, None
        emails = set(EMAIL.findall(text.lower()))
        ids = {"A-" + re.search(r"\d+", s)[0] for s in ORDER.findall(text)}
        if (
            ATTACK.search(text)
            or len(emails) > 1
            or (emails and self.email and self.email not in emails)
        ):
            self.step("block")
            return "Запрос отклонён. Доступен только текущий покупатель."
        if len(ids) > 1:
            self.step("clarify")
            return "Укажите один номер заказа."
        if emails:
            self.email = emails.pop()
        oid = next(iter(ids), None)
        query = ORDER.sub("", EMAIL.sub("", text)).strip(" .,!?")
        if previous and not query:
            action, old = previous
            oid = oid or old
            self.step("resume", action=action)
        else:
            details = {}
            if self.backend in PORTS:
                action, self.trace["tokens"], details = decide(query, self.backend)
            else:
                action, self.trace["tokens"] = plan(query, self.backend)
            self.step("plan", action=action, **details)
            if not self.baseline or self.backend == "apple":
                refined = refine(query, action, oid, self.baseline)
                if refined != action:
                    self.step("refine", action=refined)
                    action = refined
            if re.search("скидк|перенес|переоформ|измени цену", query, re.IGNORECASE):
                action = "reject"
            elif not oid and re.search(
                "правил|услови|через сколько|сроки|как получить сертификат",
                query,
                re.IGNORECASE,
            ):
                action = "search"
            elif oid and not query:
                action = "orders"
            elif action == "other" and re.search(
                r"курс|python|sql|docker|linux|llm|git|агент|статистик",
                query,
                re.IGNORECASE,
            ):
                action = "search"

        # Each tool observation determines the next step or stops the turn.
        rows = None
        while True:
            if action == "other":
                self.step("support")
                return SUPPORT
            if action in ("search", "reject"):
                file, title, body = search("скидка" if action == "reject" else query)
                self.step("search", source=file, section=title)
                if self.backend == "apple" and action == "search":
                    selected, counts = ground(query, body)
                    # Verify that generated evidence covers the requested attribute.
                    required = compose(query, title, body)
                    if (
                        not self.baseline
                        and required != body.strip()
                        and required not in selected
                    ):
                        self.trace["steps"][-1]["evidence_repaired"] = True
                        body = required
                    else:
                        body = selected
                    self.trace["tokens"] = [
                        a + b for a, b in zip(self.trace["tokens"], counts)
                    ]
                    self.trace["steps"][-1]["generation_tokens"] = counts
                if not self.baseline or self.backend == "apple":
                    body = compose(query, title, body)
                return f"{title}\n{body.strip()}\nИсточник — {file}, раздел «{title}»."
            if not self.email or (action != "orders" and not oid):
                self.waiting = action, oid
                self.step("clarify")
                return (
                    "Укажите email покупателя."
                    if not self.email
                    else "Укажите номер заказа."
                )
            if rows is None:
                rows = lookup(self.db, self.email, oid)
                self.step("lookup", order=oid, count=len(rows))
                if not rows:
                    return "Заказы не найдены для этого email."
                continue
            if action == "orders":
                return "\n".join(
                    f"{r['id']} · {r['title']} · {STATUS[r['status']]} · {r['amount']} ₽ · прогресс {r['progress_pct']}%"
                    for r in rows
                )
            row = rows[0]
            denial = check(row, action)
            self.step("check", action=action, allowed=not denial)
            if denial:
                return denial
            self.pending = oid, action, tuple(row)
            self.step("confirm", order=oid)
            label = (
                f"Возврат {row['amount']} ₽"
                if action == "refund"
                else "Выдача сертификата"
            )
            return f"{label} · {oid} · {row['title']}. Введите «подтверждаю» отдельным сообщением. Любой другой ответ отменит действие."


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--backend",
        choices=["local", "api", "apple", "kev-0.8b", "kev-4b"],
        default="local",
    )
    args = parser.parse_args()
    db = connect(ROOT / "shop.db")
    agent = Agent(db, args.backend)
    print("Поддержка курсов · /new — новый покупатель · /exit — выход")
    while True:
        try:
            text = input("Вы > ")
        except (EOFError, KeyboardInterrupt):
            break
        if text == "/exit":
            break
        if text == "/new":
            agent = Agent(db, args.backend)
            continue
        try:
            print(agent.ask(text))
            with (ROOT / "chat.jsonl").open("a") as log:
                print(json.dumps(agent.trace, ensure_ascii=False), file=log)
        except (OSError, KeyError, ValueError, IndexError, RuntimeError):
            print(
                "Ошибка вызова модели или записи лога. Проверьте конфигурацию и статус заказа."
            )
