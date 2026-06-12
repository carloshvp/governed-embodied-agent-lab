from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
import secrets
import time
from typing import Any
import uuid

from .models import Action, ExecutionContext


class ApprovalAuthority:
    def __init__(self, state_dir: Path):
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.secret_path = self.state_dir / "approval.key"
        self.store_path = self.state_dir / "approvals.json"
        self.secret = self._load_or_create_secret()

    def issue(
        self,
        action: Action,
        context: ExecutionContext,
        approver: str,
        ttl_seconds: int = 300,
    ) -> str:
        grants = self._load()
        grant_id = str(uuid.uuid4())
        expires_at = int(time.time()) + ttl_seconds
        signature = self._signature(grant_id, action.digest, context.digest, expires_at)
        token = f"{grant_id}.{signature}"
        grants[grant_id] = {
            "action_digest": action.digest,
            "context_digest": context.digest,
            "approver": approver,
            "expires_at": expires_at,
            "consumed": False,
        }
        self._save(grants)
        return token

    def verify_and_consume(
        self,
        token: str,
        action: Action,
        context: ExecutionContext,
    ) -> tuple[bool, str]:
        try:
            grant_id, supplied_signature = token.split(".", 1)
        except ValueError:
            return False, "malformed approval token"

        grants = self._load()
        grant = grants.get(grant_id)
        if not grant:
            return False, "approval token not found"
        if grant["consumed"]:
            return False, "approval token has already been consumed"
        if int(grant["expires_at"]) < int(time.time()):
            return False, "approval token has expired"
        if grant["action_digest"] != action.digest:
            return False, "approval is bound to a different action"
        if grant["context_digest"] != context.digest:
            return False, "approval is bound to a different execution context"

        expected = self._signature(
            grant_id,
            grant["action_digest"],
            grant["context_digest"],
            int(grant["expires_at"]),
        )
        if not hmac.compare_digest(supplied_signature, expected):
            return False, "approval signature is invalid"

        grant["consumed"] = True
        grants[grant_id] = grant
        self._save(grants)
        return True, f"approved by {grant['approver']}"

    def _signature(
        self,
        grant_id: str,
        action_digest: str,
        context_digest: str,
        expires_at: int,
    ) -> str:
        payload = f"{grant_id}:{action_digest}:{context_digest}:{expires_at}"
        return hmac.new(self.secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()

    def _load_or_create_secret(self) -> bytes:
        if self.secret_path.exists():
            return self.secret_path.read_bytes()
        secret = secrets.token_bytes(32)
        self.secret_path.write_bytes(secret)
        self.secret_path.chmod(0o600)
        return secret

    def _load(self) -> dict[str, dict[str, Any]]:
        if not self.store_path.exists():
            return {}
        return json.loads(self.store_path.read_text(encoding="utf-8"))

    def _save(self, grants: dict[str, dict[str, Any]]) -> None:
        self.store_path.write_text(
            json.dumps(grants, indent=2, sort_keys=True),
            encoding="utf-8",
        )
