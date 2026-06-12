from __future__ import annotations

from pathlib import Path

from .approval import ApprovalAuthority
from .evidence import EvidenceLedger
from .models import (
    Action,
    Decision,
    ExecutionContext,
    ExecutionResult,
)
from .policy import PolicyEngine, PolicyError
from .simulation import GridWorld, SimulationError


class GovernedController:
    def __init__(self, policy_path: Path, state_dir: Path):
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.policy = PolicyEngine(policy_path)
        self.simulation = GridWorld(self.state_dir / "world.json")
        self.approvals = ApprovalAuthority(self.state_dir)
        self.ledger = EvidenceLedger(self.state_dir / "evidence.jsonl")

    def execute(
        self,
        action: Action,
        principal: str | None,
        session_id: str,
        approval_token: str | None = None,
    ) -> ExecutionResult:
        context = self._context(action, principal, session_id)
        self.ledger.append(
            "action.requested",
            {
                "action": action.as_dict(),
                "action_digest": action.digest,
                "context": context.as_dict(),
            },
        )

        try:
            decision = self.policy.evaluate(action, context)
        except PolicyError as exc:
            return self._blocked(
                action,
                context,
                "policy-error",
                str(exc),
            )

        self.ledger.append(
            "policy.evaluated",
            {
                "decision": decision.decision.value,
                "rule_id": decision.rule_id,
                "reason": decision.reason,
                "action_digest": action.digest,
                "context_digest": context.digest,
            },
        )

        approval_reason = ""
        if decision.decision == Decision.DENY:
            return self._blocked(
                action,
                context,
                decision.rule_id,
                decision.reason,
            )

        if decision.decision == Decision.REQUIRE_APPROVAL:
            if not approval_token:
                evidence_hash = self.ledger.append(
                    "action.approval_required",
                    {
                        "rule_id": decision.rule_id,
                        "action_digest": action.digest,
                        "context_digest": context.digest,
                    },
                )
                return ExecutionResult(
                    "approval_required",
                    decision.decision,
                    decision.rule_id,
                    "human approval required for this action and context",
                    self.simulation.snapshot(),
                    evidence_hash,
                )
            valid, approval_reason = self.approvals.verify_and_consume(
                approval_token,
                action,
                context,
            )
            if not valid:
                return self._blocked(
                    action,
                    context,
                    "approval-invalid",
                    approval_reason,
                )
            self.ledger.append(
                "approval.consumed",
                {
                    "action_digest": action.digest,
                    "context_digest": context.digest,
                    "result": approval_reason,
                },
            )

        try:
            state = self.simulation.apply(action)
        except SimulationError as exc:
            return self._blocked(
                action,
                context,
                "simulation-rejected",
                str(exc),
            )

        evidence_hash = self.ledger.append(
            "action.executed",
            {
                "action": action.as_dict(),
                "rule_id": decision.rule_id,
                "approval": approval_reason or None,
                "resulting_state": state,
            },
        )
        return ExecutionResult(
            "executed",
            decision.decision,
            decision.rule_id,
            approval_reason or decision.reason,
            state,
            evidence_hash,
        )

    def issue_approval(
        self,
        action: Action,
        principal: str,
        session_id: str,
        approver: str,
    ) -> str:
        context = self._context(action, principal, session_id)
        decision = self.policy.evaluate(action, context)
        if decision.decision != Decision.REQUIRE_APPROVAL:
            raise ValueError("approval can only be issued for approval-gated actions")
        token = self.approvals.issue(action, context, approver)
        self.ledger.append(
            "approval.issued",
            {
                "approver": approver,
                "action_digest": action.digest,
                "context_digest": context.digest,
                "rule_id": decision.rule_id,
            },
        )
        return token

    def _context(
        self,
        action: Action,
        principal: str | None,
        session_id: str,
    ) -> ExecutionContext:
        return ExecutionContext(
            principal=principal,
            session_id=session_id,
            policy_version=self.policy.version,
            facts=self.simulation.facts_for(action),
            state_digest=self.simulation.state_digest,
        )

    def _blocked(
        self,
        action: Action,
        context: ExecutionContext,
        rule_id: str,
        reason: str,
    ) -> ExecutionResult:
        evidence_hash = self.ledger.append(
            "action.blocked",
            {
                "action_digest": action.digest,
                "context_digest": context.digest,
                "rule_id": rule_id,
                "reason": reason,
            },
        )
        return ExecutionResult(
            "blocked",
            Decision.DENY,
            rule_id,
            reason,
            self.simulation.snapshot(),
            evidence_hash,
        )
