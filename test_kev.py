"""Contract tests with synthetic scores, never included in the benchmark."""

import unittest
from unittest.mock import patch

from agent import Agent
from kev_client import CRITERIA, Unavailable, decide
from shop import connect


def reply():
    scores = {k: 0.04 for k in CRITERIA}
    scores["refund"] = 0.80
    return {
        "answers": {
            "intent": {
                "type": "choice",
                "choice": "refund",
                "probabilities": scores,
                "confidence": 0.76,
            }
        },
        "usage": {"input_tokens": 85, "output_tokens": 46},
    }


class KevTest(unittest.TestCase):
    @patch("kev_client.call")
    def test_confirmation(self, call):
        for backend in ["kev-0.8b", "kev-4b"]:
            call.side_effect = [
                {"models": [{"run": "jaredpalmer/" + backend + "@v1.0"}]},
                reply(),
            ]
            agent = Agent(connect(), backend)
            self.addCleanup(agent.db.close)
            self.assertIn(
                "7920", agent.ask("anna.belova@example.com верни деньги A-107")
            )
            self.assertEqual(call.call_args.args[2]["state"], "верни деньги")
            self.assertEqual(agent.trace["tokens"], [85, 46])
            self.assertEqual(agent.trace["steps"][0]["confidence"], 0.76)
            self.assertEqual(agent.trace["steps"][-1]["tool"], "confirm")
            self.assertIn("Оформлен", agent.ask("подтверждаю"))

    @patch("kev_client.call")
    def test_wrong_size(self, call):
        call.return_value = {"models": [{"run": "kev-0.8b"}]}
        with self.assertRaises(Unavailable):
            decide("заказы", "kev-4b")
        self.assertEqual(call.call_count, 1)

    @patch("kev_client.call")
    def test_bad_output(self, call):
        bad = reply()
        bad["answers"]["intent"]["probabilities"]["refund"] = 1.1
        call.side_effect = [{"models": [{"run": "kev-4b"}]}, bad]
        with self.assertRaises(Unavailable):
            decide("заказы", "kev-4b")

    @patch("kev_client.call", side_effect=Unavailable("offline"))
    def test_no_fallback(self, call):
        agent = Agent(connect(), "kev-4b")
        self.addCleanup(agent.db.close)
        with self.assertRaises(Unavailable):
            agent.ask("anna.belova@example.com верни деньги A-107")
        self.assertIsNone(agent.pending)
