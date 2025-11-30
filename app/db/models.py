from sqlalchemy import Column, Integer, String, Boolean, DateTime, Float
from sqlalchemy.sql import func
from app.db.database import Base

class Claim(Base):
    __tablename__ = "claims"

    id = Column(Integer, primary_key=True, index=True)
    serial_number = Column(String, unique=True, index=True)
    claim_id = Column(String, nullable=True, index=True)

    # Device Info
    item_name = Column(String, nullable=True)
    brand = Column(String, nullable=True)
    model = Column(String, nullable=True)
    category = Column(String, nullable=True)
    description = Column(String, nullable=True)

    # Assignment & Value
    assigned_provider = Column(String, nullable=True)
    assigned_profile_id = Column(String, nullable=True)
    carrier = Column(String, nullable=True)
    estimated_value = Column(Float, default=0.0)

    # State
    status = Column(String, default="Detected")
    is_locked = Column(Boolean, default=False)
    pdf_generated = Column(Boolean, default=False)
    pdf_path = Column(String, nullable=True)
    retries = Column(Integer, default=0)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    uploaded_at = Column(DateTime(timezone=True), nullable=True)

    failure_date = Column(String, nullable=True)
    filing_date = Column(String, nullable=True)

    def __repr__(self):
        return f"<Claim(serial={self.serial_number}, status={self.status})>"

class PriceCache(Base):
    __tablename__ = "price_cache"

    id = Column(Integer, primary_key=True, index=True)
    brand = Column(String, index=True)
    model = Column(String, index=True)
    estimated_value = Column(Float)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def __repr__(self):
        return f"<PriceCache(brand={self.brand}, model={self.model}, val={self.estimated_value})>"
