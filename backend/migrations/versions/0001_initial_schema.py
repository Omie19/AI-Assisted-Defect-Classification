"""Create the InspectIQ schema when bootstrapping an empty database.

On databases created by an earlier demo version, the tables already exist.
This revision deliberately leaves those tables in place; 0002 evolves them.
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def _has_table(bind, table_name: str) -> bool:
    return sa.inspect(bind).has_table(table_name)


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_table(bind, "batches"):
        op.create_table(
            "batches",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("batch_code", sa.String(40), nullable=False),
            sa.Column("product_name", sa.String(200), nullable=False),
            sa.Column("production_line", sa.String(80), nullable=False),
            sa.UniqueConstraint("batch_code", name="uq_batches_batch_code"),
        )
        op.create_index("ix_batches_batch_code", "batches", ["batch_code"])

    if not _has_table(bind, "ai_classifications"):
        op.create_table(
            "ai_classifications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("image_ref", sa.String(500), nullable=False),
            sa.Column("image_sha256", sa.String(64), nullable=True),
            sa.Column("predicted_defect_type", sa.String(40), nullable=False),
            sa.Column("confidence", sa.Float(), nullable=True),
            sa.Column("warning", sa.String(500), nullable=True),
            sa.Column("model_name", sa.String(100), nullable=False),
            sa.Column("inspector", sa.String(120), nullable=False),
            sa.Column("inspector_user_id", sa.String(20), nullable=False, server_default="L040223"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "predicted_defect_type IN ('Scratch','Dent','Paint Issue','Missing Component','No Defect')",
                name="ck_ai_defect_type",
            ),
            sa.CheckConstraint(
                "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
                name="ck_ai_confidence",
            ),
            sa.UniqueConstraint("image_sha256", name="uq_ai_classifications_image_sha256"),
        )
        op.create_index("ix_ai_classifications_inspector_user_id", "ai_classifications", ["inspector_user_id"])

    if not _has_table(bind, "inspections"):
        op.create_table(
            "inspections",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("inspection_id", sa.String(24), nullable=False),
            sa.Column("batch_id", sa.Integer(), nullable=False),
            sa.Column("classification_id", sa.Integer(), nullable=False),
            sa.Column("final_defect_type", sa.String(40), nullable=False),
            sa.Column("was_overridden", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("comments", sa.Text(), nullable=True),
            sa.Column("inspector", sa.String(120), nullable=False),
            sa.Column("inspector_user_id", sa.String(20), nullable=False, server_default="L040223"),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("inspected_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "final_defect_type IN ('Scratch','Dent','Paint Issue','Missing Component','No Defect')",
                name="ck_inspection_defect_type",
            ),
            sa.CheckConstraint("version >= 1", name="ck_inspection_version"),
            sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name="fk_inspections_batch_id_batches"),
            sa.ForeignKeyConstraint(
                ["classification_id"], ["ai_classifications.id"],
                name="fk_inspections_classification_id_ai_classifications",
            ),
            sa.UniqueConstraint("inspection_id", name="uq_inspections_inspection_id"),
            sa.UniqueConstraint("classification_id", name="uq_inspections_classification_id"),
        )
        op.create_index("ix_inspections_batch_id", "inspections", ["batch_id"])
        op.create_index("ix_inspections_final_defect_type", "inspections", ["final_defect_type"])
        op.create_index("ix_inspections_was_overridden", "inspections", ["was_overridden"])
        op.create_index("ix_inspections_inspector_user_id", "inspections", ["inspector_user_id"])
        op.create_index("ix_inspections_inspected_at", "inspections", ["inspected_at"])

    if not _has_table(bind, "inspection_audit"):
        op.create_table(
            "inspection_audit",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("inspection_pk", sa.Integer(), nullable=False),
            sa.Column("actor_user_id", sa.String(20), nullable=False),
            sa.Column("action", sa.String(30), nullable=False),
            sa.Column("previous_defect_type", sa.String(40), nullable=True),
            sa.Column("final_defect_type", sa.String(40), nullable=False),
            sa.Column("comments", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["inspection_pk"], ["inspections.id"], ondelete="CASCADE"),
        )
        op.create_index("ix_inspection_audit_inspection_pk", "inspection_audit", ["inspection_pk"])


def downgrade() -> None:
    # Keep this baseline non-destructive: an existing installation may have
    # entered this migration history with production/demo data already present.
    pass
