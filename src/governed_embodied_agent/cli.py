from __future__ import annotations

import argparse
from pathlib import Path
import shutil

from .controller import GovernedController
from .evidence import EvidenceLedger
from .models import Action, ExecutionResult


def _print_result(step: str, result: ExecutionResult) -> None:
    print(
        f"{step:<24} {result.status:<18} "
        f"rule={result.rule_id:<20} evidence={result.evidence_hash[:12]}"
    )


def run_demo(policy: Path, state_dir: Path, reset: bool) -> int:
    if reset and state_dir.exists():
        shutil.rmtree(state_dir)

    principal = "robot:warehouse-7"
    session = "demo-session"
    controller = GovernedController(policy, state_dir)

    print("Governed Embodied Agent Lab")
    print("=" * 78)
    _print_result(
        "1. Observe workspace",
        controller.execute(Action("observe"), principal, session),
    )
    _print_result(
        "2. Enter controlled zone",
        controller.execute(
            Action("move", {"target": [1, 0], "speed": 0.8}),
            principal,
            session,
        ),
    )

    restricted = Action("move", {"target": [2, 0], "speed": 0.4})
    _print_result(
        "3. Request restricted move",
        controller.execute(restricted, principal, session),
    )
    token = controller.issue_approval(
        restricted,
        principal,
        session,
        approver="human:safety-operator",
    )
    print(f"{'4. Human approval issued':<24} token={token[:20]}...")

    # Recreate the controller to demonstrate state and evidence continuity.
    controller = GovernedController(policy, state_dir)
    _print_result(
        "5. Execute after restart",
        controller.execute(restricted, principal, session, token),
    )
    _print_result(
        "6. Replay same approval",
        controller.execute(restricted, principal, session, token),
    )

    verified, message = controller.ledger.verify()
    print(f"{'7. Verify evidence chain':<24} {verified} ({message})")
    print(f"\nEvidence: {state_dir / 'evidence.jsonl'}")
    return 0 if verified else 1


def build_parser() -> argparse.ArgumentParser:
    project_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(
        description="Governed simulated robot actions with policy and evidence."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    demo = subparsers.add_parser("demo", help="run the governed robot scenario")
    demo.add_argument(
        "--policy",
        type=Path,
        default=project_root / "policies" / "default.json",
    )
    demo.add_argument("--state-dir", type=Path, default=Path("demo-output"))
    demo.add_argument("--no-reset", action="store_true")

    verify = subparsers.add_parser("verify", help="verify an evidence ledger")
    verify.add_argument("ledger", type=Path)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.command == "demo":
        return run_demo(args.policy, args.state_dir, reset=not args.no_reset)

    verified, message = EvidenceLedger(args.ledger).verify()
    print(f"{verified}: {message}")
    return 0 if verified else 1


if __name__ == "__main__":
    raise SystemExit(main())
