import json
from pathlib import Path
import tempfile
import unittest

from governed_embodied_agent.evidence import EvidenceLedger


class EvidenceTests(unittest.TestCase):
    def test_chain_verifies_and_detects_tampering(self):
        with tempfile.TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "evidence.jsonl"
            ledger = EvidenceLedger(path)
            ledger.append("test.one", {"value": 1})
            ledger.append("test.two", {"value": 2})
            self.assertTrue(ledger.verify()[0])

            records = ledger.records()
            records[0]["payload"]["value"] = 999
            path.write_text(
                "\n".join(json.dumps(record) for record in records) + "\n",
                encoding="utf-8",
            )
            verified, message = ledger.verify()
            self.assertFalse(verified)
            self.assertIn("hash mismatch", message)


if __name__ == "__main__":
    unittest.main()
