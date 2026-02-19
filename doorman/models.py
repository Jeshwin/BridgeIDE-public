"""Doorman schema."""

from uuid import UUID

from sqlalchemy import BigInteger, Boolean, String, Text, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("uuid_generate_v4()"),
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    canvas_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, nullable=True)
    canvas_refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_teacher: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    def to_dict(self) -> dict:
        return {
            "id": str(self.id) if self.id else "",
            "email": self.email,
            "username": self.username,
            "display_name": self.display_name,
            "avatar_url": self.avatar_url,
            "canvas_id": int(self.canvas_id) if self.canvas_id is not None else None,
            "is_teacher": bool(self.is_teacher),
        }
