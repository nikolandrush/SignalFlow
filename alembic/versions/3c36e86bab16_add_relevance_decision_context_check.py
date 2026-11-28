"""add relevance decision context check

Revision ID: 3c36e86bab16
Revises: ad30db626a2e
Create Date: 2026-11-28 03:36:34.968085

Phase 1 data model review (docs/DATA_MODEL.md, "Amendments"): a
RelevanceDecision with both domain_id and topic_id null has no decision
context at all, contradicting spec 5.2 ("decision scoped to a domain/topic
context"). Alembic's autogenerate does not detect CheckConstraint changes,
so this migration is written by hand rather than generated.
"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3c36e86bab16"
down_revision: str | Sequence[str] | None = "ad30db626a2e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_relevance_decision_has_context",
        "relevance_decisions",
        "domain_id IS NOT NULL OR topic_id IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_relevance_decision_has_context",
        "relevance_decisions",
        type_="check",
    )
