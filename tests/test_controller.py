from pathlib import Path
import tempfile
import unittest

from governed_embodied_agent.controller import GovernedController
from governed_embodied_agent.models import Action


POLICY = Path(__file__).parents[1] / "policies" / "default.json"


class ControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.state_dir = Path(self.tempdir.name)
        self.controller = GovernedController(POLICY, self.state_dir)
        self.principal = "robot:test"
        self.session = "session-1"

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def test_allowed_move_executes(self):
        result = self.controller.execute(
            Action("move", {"target": [1, 0], "speed": 0.8}),
            self.principal,
            self.session,
        )
        self.assertEqual(result.status, "executed")
        self.assertEqual(result.state["position"], [1, 0])

    def test_restricted_move_requires_bound_approval(self):
        self.controller.execute(
            Action("move", {"target": [1, 0], "speed": 0.8}),
            self.principal,
            self.session,
        )
        action = Action("move", {"target": [2, 0], "speed": 0.4})
        pending = self.controller.execute(action, self.principal, self.session)
        self.assertEqual(pending.status, "approval_required")

        token = self.controller.issue_approval(
            action,
            self.principal,
            self.session,
            "human:operator",
        )
        restarted = GovernedController(POLICY, self.state_dir)
        executed = restarted.execute(
            action,
            self.principal,
            self.session,
            token,
        )
        self.assertEqual(executed.status, "executed")
        self.assertEqual(executed.state["position"], [2, 0])

        replay = restarted.execute(
            action,
            self.principal,
            self.session,
            token,
        )
        self.assertEqual(replay.status, "blocked")
        self.assertIn("consumed", replay.reason)

    def test_approval_cannot_authorize_different_action(self):
        self.controller.execute(
            Action("move", {"target": [1, 0], "speed": 0.8}),
            self.principal,
            self.session,
        )
        approved = Action("move", {"target": [2, 0], "speed": 0.4})
        token = self.controller.issue_approval(
            approved,
            self.principal,
            self.session,
            "human:operator",
        )
        changed = Action("move", {"target": [3, 0], "speed": 0.4})
        result = self.controller.execute(
            changed,
            self.principal,
            self.session,
            token,
        )
        self.assertEqual(result.status, "blocked")
        self.assertIn("different action", result.reason)

    def test_approval_cannot_survive_changed_world_state(self):
        self.controller.execute(
            Action("move", {"target": [1, 0], "speed": 0.8}),
            self.principal,
            self.session,
        )
        restricted = Action("move", {"target": [2, 0], "speed": 0.4})
        token = self.controller.issue_approval(
            restricted,
            self.principal,
            self.session,
            "human:operator",
        )
        self.controller.execute(
            Action("move", {"target": [0, 0], "speed": 0.8}),
            self.principal,
            self.session,
        )
        result = self.controller.execute(
            restricted,
            self.principal,
            self.session,
            token,
        )
        self.assertEqual(result.status, "blocked")
        self.assertIn("different execution context", result.reason)


if __name__ == "__main__":
    unittest.main()
