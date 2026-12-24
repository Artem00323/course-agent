"""Loopback-only demo. A single worker owns SQLite and the Swift subprocess."""

import argparse
import json
import secrets
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agent import Agent
from kev_client import PORTS, Unavailable, verify
from shop import ROOT, connect

sessions = OrderedDict()
worker = ThreadPoolExecutor(max_workers=1)


def respond(data, backend):
    key = data.get("session")
    if key is None:
        options = list(dict.fromkeys([backend, "local", *PORTS]))
        selected = data.get("backend", backend)
        if selected not in options:
            return {"error": "Модель не разрешена для этого сервера."}
        if selected in PORTS:
            verify(selected)
        key = secrets.token_urlsafe(24)
        if len(sessions) >= 32:
            sessions.popitem(last=False)[1].db.close()
        sessions[key] = Agent(connect(), selected)
        return {"session": key, "backend": selected, "options": options}
    if not isinstance(key, str) or key not in sessions:
        return {"error": "Сессия истекла. Начните новый чат."}
    agent = sessions[key]
    sessions.move_to_end(key)
    text = data.get("text")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 1500:
        return {"error": "Введите сообщение до 1500 символов."}
    answer = agent.ask(text)
    with (ROOT / "chat.jsonl").open("a", encoding="utf8") as log:
        print(json.dumps(agent.trace, ensure_ascii=False), file=log)
    return {"answer": answer, "trace": agent.trace, "pending": bool(agent.pending)}


class Handler(BaseHTTPRequestHandler):
    def send(self, body, mime):
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'"
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        files = {
            "/": ("index.html", "text/html"),
            "/ui.js": ("ui.js", "text/javascript"),
            "/ui.css": ("ui.css", "text/css"),
        }
        if self.path not in files:
            return self.send_error(404)
        name, mime = files[self.path]
        self.send((ROOT / "web" / name).read_bytes(), mime)

    def do_POST(self):
        hosts = {
            f"{host}:{self.server.server_port}" for host in ("127.0.0.1", "localhost")
        }
        host = self.headers.get("Host")
        if (
            self.path != "/chat"
            or host not in hosts
            or self.headers.get("Origin") != "http://" + host
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send_error(403)
        try:
            n = int(self.headers["Content-Length"])
            if not 0 < n <= 20000:
                raise ValueError()
            data = json.loads(self.rfile.read(n))
            if not isinstance(data, dict):
                raise TypeError()
        except (ValueError, TypeError):
            return self.send_error(400)
        try:
            result = worker.submit(respond, data, self.server.backend).result()
        except Unavailable as exc:
            result = {"error": str(exc)}
        except Exception as exc:  # noqa: BLE001 - isolate the HTTP request from backend failures
            print("Chat error", type(exc).__name__)
            result = {
                "error": "Ошибка обработки. Проверьте конфигурацию модели и статус заказа."
            }
        self.send(json.dumps(result).encode(), "application/json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--backend",
        choices=["local", "apple", "api", "kev-0.8b", "kev-4b"],
        default="local",
    )
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.backend = args.backend
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
