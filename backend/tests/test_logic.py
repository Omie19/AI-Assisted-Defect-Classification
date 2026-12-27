from app.ai_service import normalize_prediction
from app.schemas import DefectType


def test_supported_prediction_and_confidence():
    defect, confidence, warning = normalize_prediction('{"predicted_defect_type":"Dent","confidence":0.83}')
    assert defect == DefectType.DENT
    assert confidence == 0.83
    assert warning is None


def test_no_defect_alias():
    defect, confidence, _ = normalize_prediction('{"predicted_defect_type":"no defect","confidence":0.9}')
    assert defect == DefectType.NO_DEFECT
    assert confidence == 0.9


def test_unsupported_category_is_rejected_instead_of_saved_as_no_defect():
    import pytest

    with pytest.raises(ValueError, match="unsupported defect category"):
        normalize_prediction('{"predicted_defect_type":"Crack","confidence":0.8}')


def test_unrecognizable_product_is_marked_uncertain_for_human_review():
    defect, confidence, warning = normalize_prediction('{"uncertain":true}')
    assert defect == DefectType.NO_DEFECT
    assert confidence is None
    assert "Review the result manually" in warning


def test_malformed_output_is_rejected_instead_of_being_treated_as_a_clean_product():
    import pytest

    with pytest.raises(ValueError, match="malformed JSON"):
        normalize_prediction("not json")


def test_product_match_false_does_not_reject_household_object_test_images():
    defect, confidence, warning = normalize_prediction(
        '{"product_match":false,"predicted_defect_type":"Scratch","confidence":0.76}'
    )
    assert defect == DefectType.SCRATCH
    assert confidence == 0.76
    assert warning is None


def test_missing_product_match_is_accepted_for_generic_product_images():
    defect, confidence, warning = normalize_prediction(
        '{"predicted_defect_type":"Paint Issue","confidence":0.81}'
    )
    assert defect == DefectType.PAINT_ISSUE
    assert confidence == 0.81
    assert warning is None


def test_invalid_confidence_is_discarded():
    defect, confidence, _ = normalize_prediction('{"product_match":true,"predicted_defect_type":"Scratch","confidence":8}')
    assert defect == DefectType.SCRATCH
    assert confidence is None


def test_dashboard_metrics_use_total_as_denominator():
    from types import SimpleNamespace
    from app.metrics import calculate_metrics

    rows = [
        SimpleNamespace(final_defect_type="No Defect", was_overridden=False),
        SimpleNamespace(final_defect_type="Dent", was_overridden=False),
        SimpleNamespace(final_defect_type="Scratch", was_overridden=True),
        SimpleNamespace(final_defect_type="Dent", was_overridden=False),
        SimpleNamespace(final_defect_type="Paint Issue", was_overridden=True),
    ]
    result = calculate_metrics(rows)
    assert result["total_inspected"] == 5
    assert result["passed"] == 1
    assert result["rejected"] == 4
    assert result["defect_rate"] == 80.0
    assert result["ai_acceptance_rate"] == 60.0
    assert result["defect_breakdown"] == {"Scratch": 1, "Dent": 2, "Paint Issue": 1, "Missing Component": 0}


def test_empty_dashboard_metrics_are_zero():
    from app.metrics import calculate_metrics
    result = calculate_metrics([])
    assert result["total_inspected"] == 0
    assert result["defect_rate"] == 0
    assert result["ai_acceptance_rate"] == 0


def test_production_supervisor_is_rejected_by_write_dependency():
    import pytest
    from fastapi import HTTPException
    from app.main import require_engineer

    with pytest.raises(HTTPException) as error:
        require_engineer({"role": "Production Supervisor", "name": "Alex Morgan"})
    assert error.value.status_code == 403


def test_engineer_write_dependency_allows_quality_engineer():
    from app.main import require_engineer

    user = {"role": "Quality Engineer", "name": "Priya Singh"}
    assert require_engineer(user) == user


def test_inspection_creation_is_atomic_and_duplicate_classification_is_rejected():
    import pytest
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool
    from app.database import Base
    from app.main import create_inspection
    from app.models import AIClassification, Batch
    from app.schemas import InspectionCreate

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    user = {"user_id": "L040223", "name": "Priya Singh", "role": "Quality Engineer"}
    with Session(engine) as db:
        batch = Batch(batch_code="BATCH-TEST", product_name="Test product", production_line="Test line")
        classification = AIClassification(image_ref="/uploads/test.jpg", predicted_defect_type="Dent",
            confidence=0.83, model_name="test-model", inspector="Priya Singh", inspector_user_id="L040223")
        db.add_all([batch, classification])
        db.commit()
        payload = InspectionCreate(batch_id=batch.id, classification_id=classification.id,
            final_defect_type=DefectType.PAINT_ISSUE, comments="Human override")

        saved = create_inspection(payload, db, user)
        assert saved.inspection_id.startswith("INS-")
        assert saved.ai_predicted_defect_type == "Dent"
        assert saved.final_defect_type == "Paint Issue"
        assert len(saved.audit_events) == 1

        with pytest.raises(HTTPException) as error:
            create_inspection(payload, db, user)
        assert error.value.status_code == 409


def test_optimistic_decision_update_rejects_stale_version():
    import pytest
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool
    from app.database import Base
    from app.main import create_inspection, update_inspection_decision
    from app.models import AIClassification, Batch
    from app.schemas import InspectionCreate, InspectionDecisionUpdate

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    user = {"user_id": "L040223", "name": "Priya Singh", "role": "Quality Engineer"}
    with Session(engine) as db:
        batch = Batch(batch_code="BATCH-LOCK", product_name="Test product", production_line="Test line")
        classification = AIClassification(image_ref="/uploads/lock.jpg", predicted_defect_type="Dent",
            confidence=0.83, model_name="test-model", inspector="Priya Singh", inspector_user_id="L040223")
        db.add_all([batch, classification])
        db.commit()
        record = create_inspection(InspectionCreate(batch_id=batch.id, classification_id=classification.id,
            final_defect_type=DefectType.DENT), db, user)

        changed = update_inspection_decision(record.inspection_id,
            InspectionDecisionUpdate(expected_version=1, final_defect_type=DefectType.PAINT_ISSUE), db, user)
        assert changed.version == 2
        assert changed.ai_predicted_defect_type == "Dent"
        with pytest.raises(HTTPException) as error:
            update_inspection_decision(record.inspection_id,
                InspectionDecisionUpdate(expected_version=1, final_defect_type=DefectType.SCRATCH), db, user)
        assert error.value.status_code == 409


def test_duplicate_image_bytes_reuse_classification_then_conflict_after_inspection(tmp_path, monkeypatch):
    import pytest
    from fastapi import HTTPException
    from sqlalchemy import create_engine, select, func
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool
    from app.database import Base
    from app import main
    from app.models import AIClassification, Batch
    from app.schemas import InspectionCreate

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(main.settings, "upload_dir", str(tmp_path))
    (tmp_path / "first.png").write_bytes(b"identical image bytes")
    (tmp_path / "second.png").write_bytes(b"identical image bytes")
    calls = []

    def fake_classifier(_path):
        calls.append(1)
        return DefectType.DENT, 0.8, None

    monkeypatch.setattr(main, "classify_image", fake_classifier)
    user = {"user_id": "L040223", "name": "Priya Singh", "role": "Quality Engineer"}
    with Session(engine) as db:
        first = main.classify("/uploads/first.png", db, user)
        repeated = main.classify("/uploads/second.png", db, user)
        assert repeated.classification_id == first.classification_id
        assert len(calls) == 1
        assert db.scalar(select(func.count()).select_from(AIClassification)) == 1

        batch = Batch(batch_code="BATCH-HASH", product_name="Test product", production_line="Test line")
        db.add(batch)
        db.commit()
        main.create_inspection(InspectionCreate(batch_id=batch.id, classification_id=first.classification_id,
            final_defect_type=DefectType.DENT), db, user)

        with pytest.raises(HTTPException) as error:
            main.classify("/uploads/second.png", db, user)
        assert error.value.status_code == 409
