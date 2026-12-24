import unittest
from unittest.mock import patch

from server import respond, sessions


class WebSessionTest(unittest.TestCase):
    def tearDown(self):
        for agent in sessions.values():
            agent.db.close()
        sessions.clear()

    def test_isolation(self):
        first, second = [respond({}, "local")["session"] for _ in range(2)]

        def send(key, message):
            return respond({"session": key, "text": message}, "local")

        with patch("pathlib.Path.open"):
            proposal = send(first, "anna.belova@example.com верни деньги A-107")
            self.assertTrue(proposal["pending"])
            self.assertIn("7920", send(first, "подтверждаю")["answer"])
            self.assertIn("возвращён", send(first, "статус A-107")["answer"])
            other = send(second, "anna.belova@example.com статус A-107")
            self.assertIn("оплачен", other["answer"])
            self.assertIn("error", send("missing", "статус A-107"))
