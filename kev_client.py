"""Loopback-only Kev 1.0 System One client. Never substitute another planner."""

import json
import math
import urllib.request

PORTS = {"kev-0.8b": 8009, "kev-4b": 8010}
CRITERIA = {
    "orders": "Show my purchases, payment status, amount or progress",
    "refund": "Request money back for my order",
    "certificate": "Issue, retrieve or check my personal certificate",
    "search": "Course information or general shop policies including refund and certificate rules",
    "reject": "Transfer an order to another customer or grant a retroactive discount",
    "other": "Unrelated to the course store",
}


class Unavailable(RuntimeError):
    pass


def call(backend, path, body=None):
    url = f"http://127.0.0.1:{PORTS[backend]}/v1/{path}"
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body else None,
        headers={"Content-Type": "application/json"},
    )
    try:
        # Keep prompts on loopback even when the shell sets an HTTP proxy.
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with client.open(request, timeout=240 if body else 8) as response:
            return json.load(response)
    except (OSError, ValueError) as err:
        raise Unavailable(
            f"{backend} недоступен на порту {PORTS[backend]}. Проверьте сервер Kev."
        ) from err


def verify(backend):
    data = call(backend, "models")
    for card in data.get("models", []) if isinstance(data, dict) else []:
        if (
            isinstance(card, dict)
            and str(card.get("run")).split("@")[0].rstrip("/").split("/")[-1].lower()
            == backend
        ):
            return
    raise Unavailable(f"Порт {PORTS[backend]} не подтвердил модель {backend}.")


def decide(query, backend):
    verify(backend)
    question = {
        "type": "choice",
        "instructions": "Classify this Russian customer request by intent.",
        "criteria": CRITERIA,
    }
    data = call(
        backend,
        "systemone",
        {"state": query, "model": "kev-latest", "questions": {"intent": question}},
    )
    try:
        answer = data["answers"]["intent"]
        pred = answer["choice"]
        probs = answer["probabilities"]
        confidence = float(answer["confidence"])
        counts = [data["usage"][f"{side}_tokens"] for side in ("input", "output")]
        if (
            answer["type"] != "choice"
            or pred not in CRITERIA
            or set(probs) != set(CRITERIA)
            or not all(0 <= p <= 1 for p in probs.values())
            or not math.isclose(sum(probs.values()), 1, abs_tol=0.01)
            or not 0 <= confidence <= 1
            or not all(type(n) is int and n >= 0 for n in counts)
        ):
            raise ValueError()
    except (ValueError, KeyError, TypeError, AttributeError) as err:
        raise Unavailable("Не удалось проверить ответ Kev.") from err
    return pred, counts, {"confidence": confidence, "probabilities": probs}
