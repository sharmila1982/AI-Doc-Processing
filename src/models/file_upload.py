from sqlalchemy import (
    Column, String, Integer, DateTime, ForeignKey, Enum, JSON, Text
)
from sqlalchemy.orm import relationship
from datetime import datetime
from src.database import Base
import enum


# ---- ENUM DEFINITIONS ----

class DocumentUploadStatus(enum.Enum):
    Processing = "Processing"
    Completed = "Completed"
    Error = "Error"


class DocumentOrderStatus(enum.Enum):
    Unverified = "Unverified"
    Accepted = "Accepted"
    Rejected = "Rejected"
    Created = "Created"
    Discarded = "Discarded"
    Completed = "Completed"
    Processing = "Processing"
    Exception = "Exception" 
    Timeout = "Timeout"

class EmailRequestStatus(enum.Enum):
    Pending = "pending"
    Processed = "processed"
    Failed = "failed"

# ---- MODEL DEFINITIONS ----

class DocumentUpload(Base):
    __tablename__ = "document_uploads"

    id = Column(Integer, primary_key=True, index=True)
    document_url = Column(Text, nullable=False)
    document_filename = Column(Text, nullable=False)
    status = Column(Enum(DocumentUploadStatus), default=DocumentUploadStatus.Processing)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    organization_code = Column(Text, nullable=True) 
    account_code = Column(Text, nullable=True)       
    warehouse_code = Column(Text, nullable=True)
    channel = Column(String, nullable=True, default="ui")
    email_ref_id = Column(Integer, ForeignKey("email_requests.id", ondelete="SET NULL"), nullable=True)

    # Relationships
    orders = relationship("DocumentOrder", back_populates="document_upload", cascade="all, delete-orphan")


class DocumentOrder(Base):
    __tablename__ = "document_orders"

    id = Column(Integer, primary_key=True, index=True)
    document_upload_id = Column(Integer, ForeignKey("document_uploads.id", ondelete="CASCADE"))
    order_ref_document_url = Column(Text, nullable=True)
    status = Column(Enum(DocumentOrderStatus), default=DocumentOrderStatus.Unverified)
    ref_ack_id = Column(Text, nullable=True)
    customer_order_id = Column(Text, nullable=True)
    order_type = Column(Text, nullable=True)
    user_action = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    failure_reason = Column(Text, nullable=True)

    # Relationships
    document_upload = relationship("DocumentUpload", back_populates="orders")
    extracted_revisions = relationship("ExtractedDataRevision", back_populates="document_order", cascade="all, delete-orphan")


class ExtractedDataRevision(Base):
    __tablename__ = "extracted_data_revisions"

    id = Column(Integer, primary_key=True, index=True)
    document_order_id = Column(Integer, ForeignKey("document_orders.id", ondelete="CASCADE"))
    extracted_info = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    expired_at = Column(DateTime, nullable=True)

    # Relationships
    document_order = relationship("DocumentOrder", back_populates="extracted_revisions")

class EmailRequest(Base):
    __tablename__ = "email_requests"

    id = Column(Integer, primary_key=True, index=True)
    status = Column(Enum(EmailRequestStatus), default=EmailRequestStatus.Pending)
    from_email = Column(Text, nullable=False)
    subject = Column(Text, nullable=False)
    body = Column(Text, nullable=False)
    attachments = Column(JSON, nullable=True)
    shipper_domain = Column(Text, nullable=True)
    carrier_domain = Column(Text, nullable=True)
    gmail_message_id = Column(Text, nullable=True)  # Store original Gmail message ID for threading
    created_at = Column(DateTime, default=datetime.utcnow)
    processed_at = Column(DateTime, nullable=True)