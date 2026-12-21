"""Make reviews.provenance_json write-once"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        create function reject_write_once_update() returns trigger language plpgsql as $$
        begin
            raise exception '%.% is write-once', tg_table_name, tg_argv[0]
                using errcode = 'restrict_violation';
        end
        $$
    """)
    # The column is NOT NULL, so it is always set and no later update is legitimate.
    op.execute("""
        create trigger reviews_provenance_write_once
        before update of provenance_json on reviews
        for each row execute function reject_write_once_update('provenance_json')
    """)


def downgrade() -> None:
    op.execute("drop trigger reviews_provenance_write_once on reviews")
    op.execute("drop function reject_write_once_update()")
