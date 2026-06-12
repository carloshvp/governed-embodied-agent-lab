from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from .models import canonical_json


GENESIS_HASH = "0" * 64


class EvidenceLedger:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, event_type: str, payload: dict[str, Any]) -> str:
        previous = self._last_record()
        record = {
            "sequence": 1 if previous is None else previous["sequence"] + 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "payload": payload,
            "previous_hash": GENESIS_HASH if previous is None else previous["hash"],
        }
        record_hash = hashlib.sha256(
            canonical_json(record).encode("utf-8")
        ).hexdigest()
        record["hash"] = record_hash
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(canonical_json(record) + "\n")
        return record_hash

    def verify(self) -> tuple[bool, str]:
        previous_hash = GENESIS_HASH
        expected_sequence = 1
        for record in self.records():
            if record.get("sequence") != expected_sequence:
                return False, f"sequence mismatch at record {expected_sequence}"
            if record.get("previous_hash") != previous_hash:
                return False, f"previous hash mismatch at record {expected_sequence}"
            supplied_hash = record.get("hash")
            unsigned = {key: value for key, value in record.items() if key != "hash"}
            computed_hash = hashlib.sha256(
                canonical_json(unsigned).encode("utf-8")
            ).hexdigest()
            if supplied_hash != computed_hash:
                return False, f"record hash mismatch at record {expected_sequence}"
            previous_hash = supplied_hash
            expected_sequence += 1
        return True, f"verified {expected_sequence - 1} records"

    def records(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [
            json.loads(line)
            for line in self.path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def _last_record(self) -> dict[str, Any] | None:
        records = self.records()
        return records[-1] if records else None
