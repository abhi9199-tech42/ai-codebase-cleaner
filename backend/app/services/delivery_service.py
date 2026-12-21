"""Controlled delivery interface (PRD Section 13 / BUILD_PLAN Phase 4).

All accepted modifications are delivered through a dedicated Git branch or a
pull request. The original branch remains untouched. No automatic merges into
protected branches.

NOTE: Phase 4 deliverable; stubbed here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class Delivery:
    project_id: str
    branch: str
    pull_request_url: Optional[str] = None


def create_delivery_branch(project_id: str, patch_ids: list[str]) -> Delivery:
    return Delivery(project_id=project_id, branch=f"ai-cleaner/{project_id}")
