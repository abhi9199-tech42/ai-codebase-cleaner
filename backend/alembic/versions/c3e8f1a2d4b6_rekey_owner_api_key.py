"""Re-key stored owner_api_key values after API key rotation.

Revision ID: c3e8f1a2d4b6
Revises: a594b4707aee
Create Date: 2026-12-21 18:30:00.000000

Existing projects, patches, organizations, and team memberships store the API
key that owned/created them. After rotating away from a compromised key those
rows are unreachable (the old key is rejected and the new key does not match).
This data migration transfers rows still owned by a rejected/leaked API key to
the currently configured API_KEY. Values are matched by SHA-256 so no rejected
key is embedded in source.
"""
from __future__ import annotations

import hashlib
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "c3e8f1a2d4b6"
down_revision: Union[str, Sequence[str], None] = "a594b4707aee"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# SHA-256 hashes of rejected/leaked API keys (mirrors app.core.config).
_REJECTED_KEY_SHA256 = frozenset(
    {"40ba1b0f97661131193fcac514cd96c88a6b0e55055d405ee338e54b751f3925"}
)


def _is_rejected_key(value: object) -> bool:
    if not isinstance(value, str):
        return False
    digest = hashlib.sha256(value.strip().encode("utf-8")).hexdigest()
    return digest in _REJECTED_KEY_SHA256


def upgrade() -> None:
    from app.core.config import settings

    new_key = (settings.API_KEY or "").strip()
    if not new_key:
        raise RuntimeError("API_KEY must be set to migrate rotated owner keys")
    if _is_rejected_key(new_key):
        raise RuntimeError("API_KEY is a rejected leaked key; generate a new key first")

    bind = op.get_bind()
    targets = (
        ("projects", "owner_api_key"),
        ("patches", "owner_api_key"),
        ("organizations", "owner_api_key"),
        ("team_memberships", "api_key"),
    )
    for table, column in targets:
        rows = bind.execute(
            sa.text(f"SELECT id, {column} FROM {table} WHERE {column} IS NOT NULL")
        ).fetchall()
        stale_ids = [row[0] for row in rows if _is_rejected_key(row[1])]
        for row_id in stale_ids:
            bind.execute(
                sa.text(
                    f"UPDATE {table} SET {column} = :new_key WHERE id = :row_id"
                ),
                {"new_key": new_key, "row_id": row_id},
            )


def downgrade() -> None:
    # The previous key is compromised/unknown; never restore leaked ownership.
    pass
