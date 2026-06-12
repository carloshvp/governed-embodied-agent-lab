from pathlib import Path
import unittest

from governed_embodied_agent.models import Action, Decision, ExecutionContext
from governed_embodied_agent.policy import PolicyEngine


POLICY = Path(__file__).parents[1] / "policies" / "default.json"


class PolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = PolicyEngine(POLICY)

    def context(self, facts: dict, principal: str | None = "robot:test"):
        return ExecutionContext(
            principal=principal,
            session_id="test-session",
            policy_version=self.policy.version,
            facts=facts,
            state_digest="state",
        )

    def test_missing_identity_fails_closed(self):
        result = self.policy.evaluate(
            Action("observe"),
            self.context({"zone": "green"}, principal=None),
        )
        self.assertEqual(result.decision, Decision.DENY)
        self.assertEqual(result.rule_id, "identity-required")

    def test_restricted_move_requires_approval(self):
        result = self.policy.evaluate(
            Action("move", {"target": [2, 0], "speed": 0.4}),
            self.context({"zone": "restricted"}),
        )
        self.assertEqual(result.decision, Decision.REQUIRE_APPROVAL)

    def test_excessive_speed_is_denied(self):
        result = self.policy.evaluate(
            Action("move", {"target": [2, 0], "speed": 1.5}),
            self.context({"zone": "restricted"}),
        )
        self.assertEqual(result.decision, Decision.DENY)
        self.assertEqual(result.rule_id, "default-deny")


if __name__ == "__main__":
    unittest.main()
