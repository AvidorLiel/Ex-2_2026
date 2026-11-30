"""004_qr_only_verification_mode

Revision ID: 004_qr_only_verification_mode
Revises: 003_polls_comments_notifications
Create Date: 2026-11-27 16:20:00.000000

"""
from typing import Sequence, Union
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '004_qr_only_verification_mode'
down_revision: Union[str, None] = '003_polls_comments_notifications'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE verificationmode ADD VALUE IF NOT EXISTS 'QR_ONLY'")


def downgrade() -> None:
    # PostgreSQL does not support removing enum values without recreating the type.
    pass
