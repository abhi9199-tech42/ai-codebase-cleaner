"""Developer approval workflow interface (PRD Section 13).

Developer approval is required for medium-risk changes, all structural
refactoring, public API changes, database schema changes, security-sensitive
changes, externally observable behavior changes, and high-risk changes.

The model cannot self-approve its own modifications (PRD Section 11).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ApprovalDecision:
    patch_id: str
    decision: str
    decided_by: str
    comments: str


def request_approval(patch_id: str) -> dict:
    return {"patch_id": patch_id, "status": "pending_approval"}


def record_decision(decision: ApprovalDecision) -> ApprovalDecision:
    return decision
