from datetime import datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Batch(Base):
    __tablename__ = "batches"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    product_name: Mapped[str] = mapped_column(String(200))
    production_line: Mapped[str] = mapped_column(String(80))
    inspections: Mapped[list["Inspection"]] = relationship(back_populates="batch")


class AIClassification(Base):
    __tablename__ = "ai_classifications"
    __table_args__ = (CheckConstraint("predicted_defect_type IN ('Scratch','Dent','Paint Issue','Missing Component','No Defect')", name="ck_ai_defect_type"),
                      CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="ck_ai_confidence"),
                      UniqueConstraint("image_sha256", name="uq_ai_classifications_image_sha256"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    image_ref: Mapped[str] = mapped_column(String(500))
    image_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    predicted_defect_type: Mapped[str] = mapped_column(String(40))
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    warning: Mapped[str | None] = mapped_column(String(500), nullable=True)
    model_name: Mapped[str] = mapped_column(String(100))
    inspector: Mapped[str] = mapped_column(String(120))
    inspector_user_id: Mapped[str] = mapped_column(String(20), default="L040223", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    inspection: Mapped["Inspection | None"] = relationship(back_populates="classification", uselist=False)


class Inspection(Base):
    __tablename__ = "inspections"
    __table_args__ = (
        CheckConstraint("final_defect_type IN ('Scratch','Dent','Paint Issue','Missing Component','No Defect')", name="ck_inspection_defect_type"),
        CheckConstraint("version >= 1", name="ck_inspection_version"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inspection_id: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"), index=True)
    classification_id: Mapped[int] = mapped_column(ForeignKey("ai_classifications.id"), unique=True)
    final_defect_type: Mapped[str] = mapped_column(String(40), index=True)
    was_overridden: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    inspector: Mapped[str] = mapped_column(String(120))
    inspector_user_id: Mapped[str] = mapped_column(String(20), default="L040223", index=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    inspected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    batch: Mapped[Batch] = relationship(back_populates="inspections")
    classification: Mapped[AIClassification] = relationship(back_populates="inspection", lazy="joined")
    audit_events: Mapped[list["InspectionAudit"]] = relationship(back_populates="inspection", cascade="all, delete-orphan")

    @property
    def image_ref(self):
        return self.classification.image_ref

    @property
    def ai_predicted_defect_type(self):
        return self.classification.predicted_defect_type

    @property
    def ai_confidence(self):
        return self.classification.confidence


class InspectionAudit(Base):
    __tablename__ = "inspection_audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inspection_pk: Mapped[int] = mapped_column(ForeignKey("inspections.id", ondelete="CASCADE"), index=True)
    actor_user_id: Mapped[str] = mapped_column(String(20), nullable=False)
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    previous_defect_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    final_defect_type: Mapped[str] = mapped_column(String(40), nullable=False)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    inspection: Mapped[Inspection] = relationship(back_populates="audit_events")
