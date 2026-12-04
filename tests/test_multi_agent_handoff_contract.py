import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from multi_agent_handoff_contract import ContractViolationError, HandoffContractValidator
from multi_agent_handoff_contract.cli import main


class TestMultiAgentHandoffContract(unittest.TestCase):
    def test_valid_implementer_to_reviewer_with_known_files(self):
        env = {
            "handoff_id": "ho-42",
            "from_role": "implementer",
            "to_role": "reviewer",
            "status": "ready_for_review",
            "task_summary": "Add schema check",
            "artifacts": ["pkg/core.py"],
            "acceptance_criteria": [{"id": "AC-1", "description": "Passes unit tests", "passed": True}],
            "blocking_issues": [],
        }
        v = HandoffContractValidator(known_workspace_files={"pkg/core.py"})
        res = v.validate(env)
        self.assertTrue(res.valid)
        self.assertEqual(res.next_role, "reviewer")

    def test_blocks_path_traversal_and_disallowed_transition(self):
        env = {
            "handoff_id": "ho-43",
            "from_role": "planner",
            "to_role": "complete",
            "status": "planned",
            "task_summary": "Bad skip",
            "artifacts": ["../../etc/passwd"],
            "acceptance_criteria": [{"id": "AC-1", "description": "Done", "passed": None}],
        }
        res = HandoffContractValidator().validate(env)
        self.assertFalse(res.valid)
        self.assertTrue(any("Disallowed handoff transition" in x for x in res.violations))
        self.assertTrue(any("escapes workspace" in x for x in res.violations))

    def test_reviewer_rejection_and_approval_rules(self):
        rej = {
            "handoff_id": "ho-44",
            "from_role": "reviewer",
            "to_role": "implementer",
            "status": "rejected",
            "task_summary": "Needs fix",
            "artifacts": ["pkg/core.py"],
            "acceptance_criteria": [{"id": "AC-1", "description": "Edge case", "passed": False}],
            "blocking_issues": [],
        }
        res = HandoffContractValidator().validate(rej)
        self.assertFalse(res.valid)
        self.assertTrue(any("at least one blocking_issue" in x for x in res.violations))

        with self.assertRaises(ContractViolationError):
            HandoffContractValidator().validate(rej, strict=True)

    def test_cli_main_valid_and_invalid_file(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main([])
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(buf.getvalue())["valid"])

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.json"
            p.write_text(json.dumps({"handoff_id": "x", "from_role": "planner", "to_role": "planner"}), encoding="utf-8")
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = main(["--envelope-json", str(p)])
            self.assertEqual(rc2, 1)
            self.assertFalse(json.loads(buf2.getvalue())["valid"])


if __name__ == "__main__":
    unittest.main()
