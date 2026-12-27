from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, MetaData, String, Table, Text, Boolean, create_engine, inspect, text


def _upgrade(connection):
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


def test_migrations_bootstrap_empty_database_with_integrity_constraints():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        _upgrade(connection)
        inspector = inspect(connection)
        assert inspector.has_table("batches")
        assert inspector.has_table("ai_classifications")
        assert inspector.has_table("inspections")
        assert inspector.has_table("inspection_audit")
        assert {item["name"] for item in inspector.get_check_constraints("ai_classifications")} == {
            "ck_ai_defect_type", "ck_ai_confidence"
        }
        assert {item["name"] for item in inspector.get_check_constraints("inspections")} == {
            "ck_inspection_defect_type", "ck_inspection_version"
        }
    engine.dispose()


def test_migrations_upgrade_legacy_schema_preserving_inspections():
    engine = create_engine("sqlite://")
    metadata = MetaData()
    Table("batches", metadata,
        Column("id", Integer, primary_key=True), Column("batch_code", String(40), unique=True),
        Column("product_name", String(200), nullable=False), Column("production_line", String(80), nullable=False))
    Table("ai_classifications", metadata,
        Column("id", Integer, primary_key=True), Column("image_ref", String(500), nullable=False),
        Column("predicted_defect_type", String(40), nullable=False), Column("confidence", Float),
        Column("model_name", String(100), nullable=False), Column("inspector", String(120), nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False))
    Table("inspections", metadata,
        Column("id", Integer, primary_key=True), Column("batch_id", ForeignKey("batches.id"), nullable=False),
        Column("classification_id", ForeignKey("ai_classifications.id"), nullable=False, unique=True),
        Column("final_defect_type", String(40), nullable=False), Column("was_overridden", Boolean, nullable=False),
        Column("comments", Text), Column("inspector", String(120), nullable=False),
        Column("inspected_at", DateTime(timezone=True), nullable=False))

    with engine.begin() as connection:
        metadata.create_all(connection)
        connection.execute(text("INSERT INTO batches VALUES (1, 'BATCH-OLD', 'Widget', 'Line 1')"))
        connection.execute(text("INSERT INTO ai_classifications VALUES (1, '/uploads/old.png', 'Dent', 0.8, 'test', 'Priya', '2026-01-01 00:00:00')"))
        connection.execute(text("INSERT INTO inspections VALUES (1, 1, 1, 'Dent', 0, NULL, 'Priya', '2026-01-01 00:00:00')"))
        _upgrade(connection)
        row = connection.execute(text("SELECT inspection_id, inspector_user_id, version FROM inspections WHERE id = 1")).one()
        assert row.inspection_id == "INS-00001"
        assert row.inspector_user_id == "L040223"
        assert row.version == 1
        assert connection.execute(text("SELECT COUNT(*) FROM inspection_audit")).scalar_one() == 0
        assert {item["name"] for item in inspect(connection).get_check_constraints("inspections")} == {
            "ck_inspection_defect_type", "ck_inspection_version"
        }
    engine.dispose()
