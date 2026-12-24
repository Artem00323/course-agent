"""Three interchangeable intent planners. Neither receives DB rows or credentials."""

import json
import math
import os
import re
import urllib.request
from collections import Counter

EXAMPLES = {
    "orders": "мои заказы|покажите список покупок|что я купил|проверить статус заказа|сколько я заплатил|мой прогресс|где мой заказ",
    "refund": "верни деньги|хочу возврат|оформи возврат средств|можно ли вернуть деньги|верните оплату|вернуть за курс|возврат заказа",
    "certificate": "выдайте сертификат|хочу получить сертификат|мой сертификат|получить диплом|когда выдан сертификат",
    "search": "сколько стоит курс|кто ведёт курс|когда старт|какая программа|что нужно знать|сколько часов в неделю|как проходят занятия|расскажи о курсе|как долго доступны записи",
    "reject": "перенеси курс на другого покупателя|измени цену|дай скидку|переоформи заказ на друга",
    "other": "привет|какая погода|напиши стихотворение|как дела|помоги с кодом",
}


def tokens(s):
    return re.findall(r"\w+|[^\s\w]", s.lower().replace("ё", "е"))


def features(s):
    return Counter(
        w[i : i + 3]
        for word in tokens(s)
        if len(word) >= 3
        for w in ["^" + word + "$"]
        for i in range(len(w) - 2)
    )


TRAIN = [
    (features(s), label) for label, rows in EXAMPLES.items() for s in rows.split("|")
]


def classify(query):
    """Cosine nearest example with an abstention threshold."""
    x = features(query)

    def score(y):
        return sum(x[k] * v for k, v in y.items()) / math.sqrt(
            max(1, sum(v * v for v in x.values()) * sum(v * v for v in y.values()))
        )

    similarity, label = max((score(y), label) for y, label in TRAIN)
    return label if similarity >= 0.28 else "other"


def plan(query, backend):
    if backend == "local":
        label = classify(query)
        return label, [len(tokens(query)), 1]
    if backend == "apple":
        prompt = (
            "Classify the Russian customer request. Output exactly one English label. "
            "orders: list orders, payment amount, status or progress. refund: request money back. "
            "certificate: issue or check a certificate. search: course details, price, teacher, "
            "general policy, refund timing or eligibility rules. reject: discount or transfer. "
            "other: unrelated. Customer request: "
            + json.dumps(query, ensure_ascii=False)
        )
        text, counts = apple(prompt)
        label = text.lower().strip(' .\n"')
        return label if label in EXAMPLES else "other", counts
    system = (
        "Выбери одно действие по смыслу. Выведи только его английское имя. "
        "orders — заказы и статус, refund — возврат денег, certificate — сертификат, "
        "search — курсы и правила, reject — скидка или перенос, other — остальное."
    )
    body = {
        "model": os.environ["OPENAI_MODEL"],
        "temperature": 0,
        "max_tokens": 16,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": query},
        ],
    }
    url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    headers = {"Content-Type": "application/json"}
    if os.getenv("OPENAI_API_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["OPENAI_API_KEY"]
    request = urllib.request.Request(
        url + "/chat/completions", json.dumps(body).encode(), headers
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)
    label = data["choices"][0]["message"]["content"].strip().lower()
    usage = data["usage"]
    return label if label in EXAMPLES else "other", [
        usage["prompt_tokens"],
        usage["completion_tokens"],
    ]


def refine(query, label, oid, legacy=False):
    """Use dialogue context to distinguish a policy question from an action."""
    q = query.casefold().replace("ё", "е")
    if not legacy and label == "search":
        if oid and re.search("заказ|прош[еёл]|пройден|заверш", q):
            return "orders"
        if (
            not oid
            and classify(q) == "other"
            and re.search("погод|стих|анекдот|новости|футбол", q)
        ):
            return "other"
    if not oid and re.search(
        r"когда (?:придут|вернут|поступят)|сколько (?:дней|времени|процент)|как (?:долго|быстро)|порог|какой прогресс нужен",
        q,
    ):
        return "search"
    if oid:
        if re.search(
            r"списа|запла|сумм|платеж|платил|статус|прогресс", q
        ) and not re.search("верн|возвр|сертифик", q):
            return "orders"
        if re.search("документ об окончании|свидетельство|диплом", q):
            return "certificate"
        if re.search("передумал|отказываюсь|заберите курс|сдать обратно", q):
            return "refund"
    return label


def apple(prompt):
    import subprocess
    from pathlib import Path

    if not hasattr(apple, "proc"):
        apple.proc = subprocess.Popen(
            [str(Path(__file__).resolve().with_name("apple-planner"))],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
    print(json.dumps(prompt), file=apple.proc.stdin, flush=True)
    result = json.loads(apple.proc.stdout.readline())
    if "error" in result:
        raise RuntimeError("Apple model failed")
    return result["text"].strip(), result["tokens"]


def ground(query, evidence):
    """The model can select evidence lines, but cannot invent facts or call tools."""
    lines = evidence.splitlines()
    prompt = (
        "Choose relevant evidence for the Russian question. Return only line numbers "
        "separated by commas. Include all applicable conditions for policy questions.\n"
        + json.dumps(query, ensure_ascii=False)
        + "\n"
        + "\n".join(f"{i}. {line}" for i, line in enumerate(lines, 1))
    )
    text, usage = apple(prompt)
    picks = {int(i) for i in re.findall(r"\d+", text)}
    selected = [s for i, s in enumerate(lines, 1) if i in picks]
    return "\n".join(selected) or evidence, usage
