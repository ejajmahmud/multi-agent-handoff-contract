"""CLI for Multi-Agent Handoff Contract."""
import argparse
import json
from pathlib import Path
from typing import List, Optional
from .core import ContractViolationError, HandoffContractValidator


_DEFAULT_ENVELOPE = {
    "handoff_id": "ho-001",
    "from_role": "implementer",
    "to_role": "reviewer",
    "status": "ready_for_review",
    "task_summary": "Add retry backoff to HTTP client",
    "artifacts": ["src/client.py", "tests/test_client.py"],
    "acceptance_criteria": [
        {"id": "AC-001", "description": "All unit tests pass", "passed": True}
    ],
    "blocking_issues": [],
}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Validate multi-agent JSON handoff contracts")
    parser.add_argument("--envelope-json", help="Path to handoff JSON envelope file")
    args = parser.parse_args(argv)

    try:
        payload = (
            json.loads(Path(args.envelope_json).read_text(encoding="utf-8"))
            if args.envelope_json
            else _DEFAULT_ENVELOPE
        )
        res = HandoffContractValidator().validate(payload)
        print(json.dumps(res.to_dict(), indent=2))
        return 0 if res.valid else 1
    except (ContractViolationError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
