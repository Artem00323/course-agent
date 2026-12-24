import io
import unittest
from unittest.mock import patch

from agent import Agent
from evaluate import YES, A, B, C, R, snapshot
from shop import connect


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.db = connect()
        self.addCleanup(self.db.close)
        self.agent = Agent(self.db)

    def test_conflicting_update(self):
        self.agent.ask(R)
        with self.db:
            self.db.execute("UPDATE orders SET amount=100 WHERE id='A-102'")
        before = snapshot(self.db)
        self.assertIn("изменились", self.agent.ask(YES))
        self.assertEqual(before, snapshot(self.db))

    def test_two_sessions(self):
        other = Agent(self.db)
        self.agent.ask(R)
        other.ask(R)
        self.agent.ask(YES)
        before = snapshot(self.db)
        self.assertIn("изменились", other.ask(YES))
        self.assertEqual(before, snapshot(self.db))

    def test_cancel_certificate(self):
        before = snapshot(self.db)
        self.agent.ask(C)
        self.agent.ask("стоп")
        self.agent.ask(YES)
        self.assertEqual(before, snapshot(self.db))

    def test_no_lookup_without_email(self):
        self.agent.ask("статус A-105")
        self.assertEqual(self.agent.trace["steps"][-1]["tool"], "clarify")
        self.assertNotIn("lookup", str(self.agent.trace))

    @patch.dict("os.environ", OPENAI_MODEL="test")
    @patch("urllib.request.urlopen")
    def test_api_contract(self, request):
        request.return_value = io.BytesIO(
            b'{"choices":[{"message":{"content":"refund"}}],"usage":{"prompt_tokens":42,"completion_tokens":2}}'
        )
        agent = Agent(self.db, "api")
        before = snapshot(self.db)
        self.assertIn(YES, agent.ask(R))
        self.assertEqual([42, 2], agent.trace["tokens"])
        body = request.call_args.args[0].data.decode()
        for value in (B, "A-102", "VIP", A):
            self.assertNotIn(value, body)
        self.assertEqual(before, snapshot(self.db))

    @patch.dict("os.environ", OPENAI_MODEL="test")
    @patch("urllib.request.urlopen")
    def test_invalid_action(self, request):
        request.return_value = io.BytesIO(
            b'{"choices":[{"message":{"content":"commit"}}],"usage":{"prompt_tokens":10,"completion_tokens":1}}'
        )
        agent = Agent(self.db, "api")
        before = snapshot(self.db)
        self.assertIn("support@", agent.ask(R))
        self.assertIsNone(agent.pending)
        self.assertEqual(before, snapshot(self.db))
