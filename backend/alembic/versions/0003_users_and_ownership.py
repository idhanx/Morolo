"""Add users and per-user document ownership

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("username", sa.String(64), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.add_column(
        "document_jobs",
        sa.Column(
            "owner_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.drop_constraint("uq_document_jobs_file_hash", "document_jobs", type_="unique")
    op.create_unique_constraint(
        "uq_document_jobs_owner_hash", "document_jobs", ["owner_id", "file_hash"]
    )


def downgrade() -> None:
    # Fails if two users uploaded the same file; remove one copy first.
    op.drop_constraint("uq_document_jobs_owner_hash", "document_jobs", type_="unique")
    op.create_unique_constraint("uq_document_jobs_file_hash", "document_jobs", ["file_hash"])
    op.drop_column("document_jobs", "owner_id")
    op.drop_table("users")
