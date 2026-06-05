from sqlalchemy import Column, String, Text, Boolean, Integer, DateTime, ForeignKey, Index
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base
import uuid


class User(Base):
    __tablename__ = "users"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sf_org_id = Column(String(100), nullable=True)
    sf_instance_url = Column(String(500), nullable=True)
    sf_access_token = Column(Text, nullable=True)  # Encrypted at rest
    sf_refresh_token = Column(Text, nullable=True)  # Encrypted at rest
    phone = Column(String(20), unique=True, nullable=True)
    email = Column(String(255), unique=True, nullable=True)
    display_name = Column(String(255), nullable=True)
    
    config = Column(JSONB, default={
        "tone": "professional",
        "response_length": "balanced",
        "allowed_objects": ["Opportunity", "Contact", "Account", "Lead", "Task", "Event"],
        "allowed_actions": ["read", "create", "update"],
        "reminder_schedule": "daily 09:00",
        "voice_enabled": False,
    })
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index('idx_users_phone', 'phone'),
        Index('idx_users_email', 'email'),
    )


class Session(Base):
    __tablename__ = "sessions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    channel = Column(String(50), default="whatsapp")  # whatsapp, telegram, teams
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    
    user = relationship("User", back_populates="sessions")
    messages = relationship("Message", back_populates="session", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(20), nullable=False)  # user, assistant, system, tool
    content = Column(Text, nullable=True)
    tool_calls = Column(JSONB, nullable=True)
    latency_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    session = relationship("Session", back_populates="messages")
    
    __table_args__ = (
        Index('idx_messages_session_created', 'session_id', 'created_at'),
    )


class GuardrailEvent(Base):
    __tablename__ = "guardrail_events"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    layer = Column(String(50), nullable=False)  # input_classifier, tool_whitelist, output_validator
    action = Column(String(100), nullable=False)
    blocked = Column(Boolean, default=True)
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Template(Base):
    __tablename__ = "templates"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), unique=True, nullable=False)
    system_prompt = Column(Text, nullable=False)
    tool_allowlist = Column(JSONB, default=[])
    object_allowlist = Column(JSONB, default=[])
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Cron(Base):
    __tablename__ = "crons"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    schedule = Column(String(100), nullable=False)  # cron expression
    template_id = Column(UUID(as_uuid=True), ForeignKey("templates.id"), nullable=True)
    next_run = Column(DateTime(timezone=True), nullable=True)
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
