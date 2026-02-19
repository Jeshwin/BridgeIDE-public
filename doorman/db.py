"""Database access."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import settings
from models import User
from token_store import decrypt_refresh_token, encrypt_refresh_token

_db_url = settings.doorman_database_url.replace(
    "postgresql://", "postgresql+asyncpg://", 1
)
_engine = create_async_engine(_db_url, pool_size=5)
_session_factory = async_sessionmaker(
    _engine, class_=AsyncSession, expire_on_commit=False
)


async def get_or_create_user_by_canvas(
    canvas_id: int,
    email: str,
    name: str,
    avatar_url: str | None = None,
    refresh_token: str | None = None,
) -> dict:
    """Get user by canvas_id or create. Stores refresh_token for silent re-login. Returns user dict."""
    async with _session_factory() as session:
        result = await session.execute(select(User).where(User.canvas_id == canvas_id))
        user = result.scalar_one_or_none()
        if user:
            user.display_name = name or user.display_name
            user.avatar_url = avatar_url or user.avatar_url
            if refresh_token is not None:
                user.canvas_refresh_token = encrypt_refresh_token(refresh_token)
            await session.commit()
            await session.refresh(user)
            return user.to_dict()

        email_val = email or f"canvas_{canvas_id}@canvas.user"
        username_base = email_val.split("@")[0].replace(".", "_")[:90] or "user"
        for suffix in range(1000):
            username = username_base if suffix == 0 else f"{username_base}{suffix}"
            user = User(
                email=email_val,
                username=username,
                display_name=name or f"User {canvas_id}",
                avatar_url=avatar_url,
                canvas_id=canvas_id,
                canvas_refresh_token=encrypt_refresh_token(refresh_token)
                if refresh_token
                else None,
            )
            session.add(user)
            try:
                await session.commit()
                await session.refresh(user)
                return user.to_dict()
            except IntegrityError:
                await session.rollback()
                continue
        raise ValueError("Could not generate unique username")


async def get_or_create_user_by_email(
    email: str,
    display_name: str,
    user_id: UUID | None = None,
    is_teacher: bool = False,
) -> dict:
    async with _session_factory() as session:
        result = await session.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if user:
            user.display_name = display_name or user.display_name
            user.is_teacher = is_teacher
            await session.commit()
            await session.refresh(user)
            return user.to_dict()

        username_base = email.split("@")[0].replace(".", "_")[:90] or "devuser"
        for suffix in range(1000):
            username = username_base if suffix == 0 else f"{username_base}{suffix}"
            new_user = User(
                email=email,
                username=username,
                display_name=display_name or email.split("@")[0],
                avatar_url=None,
                canvas_id=None,
                canvas_refresh_token=None,
                is_teacher=is_teacher,
            )
            if user_id is not None:
                new_user.id = user_id
            session.add(new_user)
            try:
                await session.commit()
                await session.refresh(new_user)
                return new_user.to_dict()
            except IntegrityError:
                await session.rollback()
                user_id = None
                continue
        raise ValueError("Could not generate unique username for dev user")


async def get_user_by_id(user_id: UUID) -> dict | None:
    """Return user dict or None if not found."""
    async with _session_factory() as session:
        result = await session.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        return user.to_dict() if user else None


async def clear_user_refresh_token(user_id: UUID) -> None:
    """Clear stored refresh token (e.g. after Canvas returns 401/revoked). Per Canvas docs, re-auth required."""
    async with _session_factory() as session:
        result = await session.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user:
            user.canvas_refresh_token = None
            await session.commit()


async def get_user_refresh_token(user_id: UUID) -> tuple[dict, str] | None:
    """Return (user_dict, refresh_token) if user exists and has a stored refresh token."""
    async with _session_factory() as session:
        result = await session.execute(
            select(User).where(
                User.id == user_id,
                User.canvas_refresh_token.isnot(None),
            )
        )
        user = result.scalar_one_or_none()
        if not user or not user.canvas_refresh_token:
            return None
        return (user.to_dict(), decrypt_refresh_token(user.canvas_refresh_token))
