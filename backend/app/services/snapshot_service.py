"""Immutable baseline snapshot service (PRD Section 3 / Phase 1).

Creates a content-addressed, immutable snapshot: commit hash, per-file SHA-256
hashes, dependency info, and analysis metadata. Snapshots are never mutated
after creation — they are the source of truth for "original source untouched".
"""

from __future__ import annotations

import uuid
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.snapshot import Snapshot
from app.services.scanner import ScannedFile


def create_snapshot(
    db: Session,
    project: Project,
    scanned_files: list[ScannedFile],
    commit_hash: Optional[str] = None,
    dependency_info: Optional[dict[str, Any]] = None,
    analysis_metadata: Optional[dict[str, Any]] = None,
) -> Snapshot:
    """Create an immutable baseline snapshot for a project.

    The snapshot records per-file SHA-256 hashes so the original source can be
    verified as unmodified at any later point (content-addressed immutability).
    """
    file_hashes = {sf.path: sf.sha256 for sf in scanned_files}
    snapshot = Snapshot(
        public_id=uuid.uuid4(),
        project_id=project.id,
        commit_hash=commit_hash,
        file_hashes=file_hashes,
        dependency_info=dependency_info or {},
        analysis_metadata=analysis_metadata or {},
        is_immutable=True,
    )
    db.add(snapshot)
    db.flush()

    project.baseline_snapshot_id = snapshot.id
    project.commit_hash = commit_hash
    db.add(project)
    db.commit()
    db.refresh(snapshot)
    return snapshot


def verify_snapshot_integrity(
    db: Session, project: Project, scanned_files: list[ScannedFile]
) -> bool:
    """Re-hash current scanned files and compare against the baseline snapshot.

    Returns True if every baseline file still matches (original untouched).
    """
    if not project.baseline_snapshot_id:
        return False
    snapshot = (
        db.query(Snapshot).filter(Snapshot.id == project.baseline_snapshot_id).first()
    )
    if snapshot is None:
        return False
    current_hashes = {sf.path: sf.sha256 for sf in scanned_files}
    baseline = snapshot.file_hashes if isinstance(snapshot.file_hashes, dict) else {}
    for path, expected_hash in baseline.items():
        if current_hashes.get(path) != expected_hash:
            return False
    return True
