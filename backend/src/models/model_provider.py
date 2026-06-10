"""ModelProvider and Model ORM models."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.crypto import decrypt_value, encrypt_value
from src.database import Base


class ModelProvider(Base):
    __tablename__ = "model_providers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    provider_type: Mapped[str] = mapped_column(String(30), nullable=False)
    # provider_type: openai/anthropic/gemini/tongyi/wenxin/zhipu/deepseek/minimax/custom
    api_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    base_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    # config: extra provider-specific settings (e.g. {"api_version": "2024-01-01"})
    status: Mapped[str] = mapped_column(String(20), default="active")  # active/inactive/error
    priority: Mapped[int] = mapped_column(Integer, default=0)  # higher = preferred
    last_validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # ── api_key property (auto-encrypt / auto-decrypt) ────────
    @property
    def api_key(self) -> str | None:
        """Return the decrypted API key (or None)."""
        if not self.api_key_encrypted:
            return None
        return decrypt_value(self.api_key_encrypted)

    @api_key.setter
    def api_key(self, value: str | None) -> None:
        """Encrypt and store the API key."""
        if value is None:
            self.api_key_encrypted = None
        else:
            self.api_key_encrypted = encrypt_value(value)

    # Relationships
    models: Mapped[list["Model"]] = relationship(back_populates="provider", cascade="all, delete-orphan")


class Model(Base):
    __tablename__ = "models"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("model_providers.id", ondelete="CASCADE"), nullable=False, index=True)
    model_id: Mapped[str] = mapped_column(String(100), nullable=False)  # e.g. "gpt-4o", "claude-sonnet-4-6"
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)  # e.g. "GPT-4o", "Claude Sonnet 4"
    capabilities: Mapped[dict] = mapped_column(JSONB, default=dict)
    # capabilities: {"text": true, "code": true, "vision": true, "function_calling": true, "streaming": true}
    pricing: Mapped[dict] = mapped_column(JSONB, default=dict)
    # pricing: {"input_per_1k_tokens": 0.005, "output_per_1k_tokens": 0.015, "currency": "USD"}
    max_tokens: Mapped[int] = mapped_column(Integer, default=4096)
    context_window: Mapped[int] = mapped_column(Integer, default=8192)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active/deprecated/hidden
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    provider: Mapped["ModelProvider"] = relationship(back_populates="models")
