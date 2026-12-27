"""Add integrity fields and constraints to databases from earlier demo versions."""

from alembic import op
import sqlalchemy as sa

revision = "0002_integrity_audit"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None

DEFECTS = ("Scratch", "Dent", "Paint Issue", "Missing Component", "No Defect")


def _columns(bind, table_name: str) -> set[str]:
    return {column["name"] for column in sa.inspect(bind).get_columns(table_name)}


def _validate_existing_data(bind) -> None:
    allowed = ",".join(f"'{defect}'" for defect in DEFECTS)
    invalid_ai = bind.execute(sa.text(
        f"SELECT id FROM ai_classifications WHERE predicted_defect_type IS NULL "
        f"OR predicted_defect_type NOT IN ({allowed}) "
        "OR (confidence IS NOT NULL AND (confidence < 0 OR confidence > 1)) LIMIT 1"
    )).first()
    if invalid_ai:
        raise RuntimeError(
            f"Cannot add AI classification checks: row {invalid_ai.id} has an invalid defect or confidence. "
            "Review and correct this row, then rerun `alembic upgrade head`."
        )
    invalid_final = bind.execute(sa.text(
        f"SELECT id FROM inspections WHERE final_defect_type IS NULL "
        f"OR final_defect_type NOT IN ({allowed}) OR version IS NULL OR version < 1 LIMIT 1"
    )).first()
    if invalid_final:
        raise RuntimeError(
            f"Cannot add inspection checks: row {invalid_final.id} has an invalid defect or version. "
            "Review and correct this row, then rerun `alembic upgrade head`."
        )


def _create_index_if_missing(bind, table_name: str, name: str, columns: list[str], unique: bool = False) -> None:
    indexes = sa.inspect(bind).get_indexes(table_name)
    if not any(index["name"] == name for index in indexes):
        op.create_index(name, table_name, columns, unique=unique)


def upgrade() -> None:
    bind = op.get_bind()

    ai_columns = _columns(bind, "ai_classifications")
    if "inspector_user_id" not in ai_columns:
        op.add_column("ai_classifications", sa.Column(
            "inspector_user_id", sa.String(20), nullable=False, server_default="L040223"))
    if "image_sha256" not in ai_columns:
        op.add_column("ai_classifications", sa.Column("image_sha256", sa.String(64), nullable=True))
    if "warning" not in ai_columns:
        op.add_column("ai_classifications", sa.Column("warning", sa.String(500), nullable=True))

    inspection_columns = _columns(bind, "inspections")
    if "inspector_user_id" not in inspection_columns:
        op.add_column("inspections", sa.Column(
            "inspector_user_id", sa.String(20), nullable=False, server_default="L040223"))
    if "version" not in inspection_columns:
        op.add_column("inspections", sa.Column(
            "version", sa.Integer(), nullable=False, server_default="1"))
    if "inspection_id" not in inspection_columns:
        op.add_column("inspections", sa.Column("inspection_id", sa.String(24), nullable=True))

    # Fill IDs for legacy records deterministically; primary keys make them stable and unique.
    for row in bind.execute(sa.text("SELECT id FROM inspections WHERE inspection_id IS NULL")):
        bind.execute(sa.text("UPDATE inspections SET inspection_id = :value WHERE id = :id"),
            {"value": f"INS-{row.id:05d}", "id": row.id})

    _validate_existing_data(bind)

    inspector = sa.inspect(bind)
    ai_checks = {item["name"] for item in inspector.get_check_constraints("ai_classifications")}
    ai_missing = []
    if "ck_ai_defect_type" not in ai_checks:
        ai_missing.append(("ck_ai_defect_type", "predicted_defect_type IN ('Scratch','Dent','Paint Issue','Missing Component','No Defect')"))
    if "ck_ai_confidence" not in ai_checks:
        ai_missing.append(("ck_ai_confidence", "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)"))
    if ai_missing:
        with op.batch_alter_table("ai_classifications", recreate="always" if bind.dialect.name == "sqlite" else "auto") as batch:
            for name, condition in ai_missing:
                batch.create_check_constraint(name, condition)

    inspector = sa.inspect(bind)
    inspection_checks = {item["name"] for item in inspector.get_check_constraints("inspections")}
    inspection_missing = []
    if "ck_inspection_defect_type" not in inspection_checks:
        inspection_missing.append(("ck_inspection_defect_type", "final_defect_type IN ('Scratch','Dent','Paint Issue','Missing Component','No Defect')"))
    if "ck_inspection_version" not in inspection_checks:
        inspection_missing.append(("ck_inspection_version", "version >= 1"))
    needs_not_null_id = next(column for column in inspector.get_columns("inspections")
        if column["name"] == "inspection_id")["nullable"]
    if inspection_missing or needs_not_null_id:
        with op.batch_alter_table("inspections", recreate="always" if bind.dialect.name == "sqlite" else "auto") as batch:
            for name, condition in inspection_missing:
                batch.create_check_constraint(name, condition)
            if needs_not_null_id:
                batch.alter_column("inspection_id", existing_type=sa.String(24), nullable=False)

    _create_index_if_missing(bind, "ai_classifications", "ix_ai_classifications_inspector_user_id", ["inspector_user_id"])
    _create_index_if_missing(bind, "ai_classifications", "uq_ai_classifications_image_sha256", ["image_sha256"], unique=True)
    _create_index_if_missing(bind, "inspections", "uq_inspections_inspection_id", ["inspection_id"], unique=True)
    _create_index_if_missing(bind, "inspections", "ix_inspections_batch_id", ["batch_id"])
    _create_index_if_missing(bind, "inspections", "ix_inspections_final_defect_type", ["final_defect_type"])
    _create_index_if_missing(bind, "inspections", "ix_inspections_was_overridden", ["was_overridden"])
    _create_index_if_missing(bind, "inspections", "ix_inspections_inspector_user_id", ["inspector_user_id"])
    _create_index_if_missing(bind, "inspections", "ix_inspections_inspected_at", ["inspected_at"])
    _create_index_if_missing(bind, "inspection_audit", "ix_inspection_audit_inspection_pk", ["inspection_pk"])


def downgrade() -> None:
    # Constraints and columns protect persisted decisions. Removing them would make
    # downgrade destructive and could discard valid audit/history data.
    raise RuntimeError("This integrity migration is intentionally irreversible; restore a database backup instead.")
