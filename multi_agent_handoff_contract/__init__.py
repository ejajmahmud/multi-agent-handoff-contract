"""Multi-Agent Handoff Contract: typed JSON envelope validation across agent roles."""
from .core import (
    AcceptanceCriterion,
    BlockingIssue,
    ContractViolationError,
    HandoffContractValidator,
    HandoffEnvelope,
    HandoffValidationResult,
)
__version__ = "0.1.0"
