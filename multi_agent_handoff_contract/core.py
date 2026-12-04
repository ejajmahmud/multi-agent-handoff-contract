"""Core typed JSON handoff contract validator for planner, implementer, and reviewer agents."""
import posixpath
from dataclasses import dataclass, field
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple


_ALLOWED_TRANSITIONS: Dict[str, FrozenSet[str]] = {
    "planner": frozenset({"implementer"}),
    "implementer": frozenset({"reviewer", "planner"}),
    "reviewer": frozenset({"implementer", "planner", "complete"}),
}
_VALID_SEVERITIES: FrozenSet[str] = frozenset({"blocker", "major", "minor"})
_VALID_STATUSES: FrozenSet[str] = frozenset({"planned", "ready_for_review", "approved", "rejected", "blocked"})


class ContractViolationError(ValueError):
    """Raised when a handoff envelope violates the multi-agent contract."""


@dataclass
class AcceptanceCriterion:
    id: str
    description: str
    passed: Optional[bool] = None


@dataclass
class BlockingIssue:
    severity: str
    file_path: str
    description: str


@dataclass
class HandoffEnvelope:
    handoff_id: str
    from_role: str
    to_role: str
    status: str
    task_summary: str
    artifacts: List[str] = field(default_factory=list)
    acceptance_criteria: List[AcceptanceCriterion] = field(default_factory=list)
    blocking_issues: List[BlockingIssue] = field(default_factory=list)


@dataclass
class HandoffValidationResult:
    valid: bool
    next_role: str
    violations: List[str] = field(default_factory=list)
    envelope: Optional[HandoffEnvelope] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "next_role": self.next_role,
            "violation_count": len(self.violations),
            "violations": self.violations,
        }


def _validate_artifact_path(raw_path: Any) -> Tuple[Optional[str], Optional[str]]:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None, "Artifact path must be a non-empty string"
    norm = raw_path.replace("\\", "/").strip()
    if norm.startswith("/") or (len(norm) >= 2 and norm[1] == ":"):
        return None, f"Artifact path '{raw_path}' must be workspace-relative, not absolute"
    cleaned = posixpath.normpath(norm)
    if cleaned == ".." or cleaned.startswith("../") or cleaned == ".":
        return None, f"Artifact path '{raw_path}' escapes workspace"
    return cleaned, None


class HandoffContractValidator:
    """Validates typed JSON handoff envelopes between planner, implementer, and reviewer."""

    def __init__(self, known_workspace_files: Optional[Set[str]] = None) -> None:
        self.known_workspace_files = known_workspace_files

    def validate(self, payload: Dict[str, Any], strict: bool = False) -> HandoffValidationResult:
        if not isinstance(payload, dict):
            raise ContractViolationError("Handoff envelope must be a JSON object")

        violations: List[str] = []
        handoff_id = str(payload.get("handoff_id", "")).strip()
        from_role = str(payload.get("from_role", "")).strip().lower()
        to_role = str(payload.get("to_role", "")).strip().lower()
        status = str(payload.get("status", "")).strip().lower()
        summary = str(payload.get("task_summary", "")).strip()

        if not handoff_id:
            violations.append("Missing non-empty 'handoff_id'")
        if not summary:
            violations.append("Missing non-empty 'task_summary'")
        if status not in _VALID_STATUSES:
            violations.append(f"Invalid status '{status}'; expected one of {sorted(_VALID_STATUSES)}")

        if from_role not in _ALLOWED_TRANSITIONS:
            violations.append(f"Unknown from_role '{from_role}'")
        elif to_role not in _ALLOWED_TRANSITIONS[from_role]:
            violations.append(f"Disallowed handoff transition '{from_role} -> {to_role}'")

        # Artifacts
        raw_artifacts = payload.get("artifacts")
        cleaned_artifacts: List[str] = []
        if not isinstance(raw_artifacts, list):
            violations.append("'artifacts' must be a list of relative file paths")
        else:
            for item in raw_artifacts:
                cpath, err = _validate_artifact_path(item)
                if err:
                    violations.append(err)
                elif cpath is not None:
                    if self.known_workspace_files is not None and cpath not in self.known_workspace_files:
                        violations.append(f"Artifact '{cpath}' not found in workspace")
                    cleaned_artifacts.append(cpath)

        if from_role == "implementer" and to_role == "reviewer" and not cleaned_artifacts:
            violations.append("Implementer-to-reviewer handoff requires at least one artifact")

        # Acceptance criteria
        raw_ac = payload.get("acceptance_criteria")
        criteria: List[AcceptanceCriterion] = []
        if not isinstance(raw_ac, list) or len(raw_ac) == 0:
            violations.append("'acceptance_criteria' must be a non-empty list")
        else:
            for idx, item in enumerate(raw_ac):
                if not isinstance(item, dict) or not str(item.get("id", "")).strip() or not str(item.get("description", "")).strip():
                    violations.append(f"acceptance_criteria[{idx}] requires 'id' and 'description'")
                    continue
                passed_val = item.get("passed")
                if passed_val is not None and not isinstance(passed_val, bool):
                    violations.append(f"acceptance_criteria[{idx}].passed must be boolean or null")
                    continue
                if from_role == "implementer" and to_role == "reviewer" and passed_val is not True:
                    violations.append(f"Criterion '{item['id']}' must be marked passed=true before review")
                criteria.append(AcceptanceCriterion(
                    id=str(item["id"]).strip(),
                    description=str(item["description"]).strip(),
                    passed=passed_val,
                ))

        # Blocking issues
        raw_issues = payload.get("blocking_issues", [])
        issues: List[BlockingIssue] = []
        if not isinstance(raw_issues, list):
            violations.append("'blocking_issues' must be a list")
        else:
            for idx, item in enumerate(raw_issues):
                if not isinstance(item, dict):
                    violations.append(f"blocking_issues[{idx}] must be an object")
                    continue
                sev = str(item.get("severity", "")).lower()
                fpath = str(item.get("file_path", "")).strip()
                desc = str(item.get("description", "")).strip()
                if sev not in _VALID_SEVERITIES:
                    violations.append(f"blocking_issues[{idx}] invalid severity '{sev}'")
                if not fpath or not desc:
                    violations.append(f"blocking_issues[{idx}] requires 'file_path' and 'description'")
                else:
                    _, perr = _validate_artifact_path(fpath)
                    if perr:
                        violations.append(perr)
                issues.append(BlockingIssue(severity=sev, file_path=fpath, description=desc))

        if from_role == "reviewer" and status == "rejected" and not issues:
            violations.append("Reviewer rejection must include at least one blocking_issue")
        if from_role == "reviewer" and status == "approved" and any(i.severity == "blocker" for i in issues):
            violations.append("Reviewer cannot approve while 'blocker' issues exist")

        if strict and violations:
            raise ContractViolationError("; ".join(violations))

        env = HandoffEnvelope(
            handoff_id=handoff_id,
            from_role=from_role,
            to_role=to_role,
            status=status,
            task_summary=summary,
            artifacts=cleaned_artifacts,
            acceptance_criteria=criteria,
            blocking_issues=issues,
        )
        return HandoffValidationResult(
            valid=len(violations) == 0,
            next_role=to_role,
            violations=violations,
            envelope=env,
        )
