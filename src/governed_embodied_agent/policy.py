from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import Action, Decision, ExecutionContext, PolicyDecision


class PolicyError(RuntimeError):
    pass


class PolicyEngine:
    def __init__(self, policy_path: Path):
        self.policy_path = Path(policy_path)
        try:
            self.policy = json.loads(self.policy_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise PolicyError(f"policy unavailable: {exc}") from exc

        self.version = str(self.policy.get("version", "unknown"))
        self.rules = self.policy.get("rules")
        if not isinstance(self.rules, list):
            raise PolicyError("policy rules must be a list")

    def evaluate(self, action: Action, context: ExecutionContext) -> PolicyDecision:
        if not context.principal:
            return PolicyDecision(
                Decision.DENY,
                "identity-required",
                "missing principal identity; fail closed",
            )

        data = {
            "parameters": action.parameters,
            "facts": context.facts,
            "context": context.as_dict(),
        }
        for rule in self.rules:
            if rule.get("action") != action.name:
                continue
            if not self._conditions_match(rule.get("conditions", []), data):
                continue

            try:
                decision = Decision(rule["effect"])
            except (KeyError, ValueError) as exc:
                raise PolicyError(f"invalid effect in rule {rule.get('id')}") from exc

            return PolicyDecision(
                decision,
                str(rule.get("id", "unnamed-rule")),
                f"matched policy rule {rule.get('id', 'unnamed-rule')}",
            )

        default = self.policy.get("default", "deny")
        if default != "deny":
            raise PolicyError("only a fail-closed deny default is supported")
        return PolicyDecision(
            Decision.DENY,
            "default-deny",
            "no policy rule matched; fail closed",
        )

    def _conditions_match(
        self,
        conditions: list[dict[str, Any]],
        data: dict[str, Any],
    ) -> bool:
        return all(self._condition_matches(condition, data) for condition in conditions)

    def _condition_matches(
        self,
        condition: dict[str, Any],
        data: dict[str, Any],
    ) -> bool:
        actual = self._resolve(data, str(condition.get("field", "")))
        expected = condition.get("value")
        operator = condition.get("operator")

        if operator == "equals":
            return actual == expected
        if operator == "in":
            return isinstance(expected, list) and actual in expected
        if operator == "lte":
            return (
                isinstance(actual, (int, float))
                and isinstance(expected, (int, float))
                and actual <= expected
            )
        raise PolicyError(f"unsupported policy operator: {operator}")

    @staticmethod
    def _resolve(data: dict[str, Any], field: str) -> Any:
        current: Any = data
        for part in field.split("."):
            if not isinstance(current, dict) or part not in current:
                return None
            current = current[part]
        return current
