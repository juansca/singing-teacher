"""Modelo relacional: canciones, sesiones, intentos, intervenciones y memoria del alumno."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, ForeignKey, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Profile(Base):
    """Un solo alumno en el MVP (id=1)."""

    __tablename__ = "profile"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    goals: Mapped[list[str]] = mapped_column(JSON, default=list)
    teacher_indications: Mapped[list[str]] = mapped_column(JSON, default=list)
    preferences: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Song(Base):
    __tablename__ = "song"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    youtube_url: Mapped[str] = mapped_column(String(500), default="")
    video_id: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(default=now)
    fragments: Mapped[list["Fragment"]] = relationship(back_populates="song", cascade="all, delete-orphan")
    sessions: Mapped[list["PracticeSession"]] = relationship(back_populates="song", cascade="all, delete-orphan")


class Fragment(Base):
    __tablename__ = "fragment"
    id: Mapped[int] = mapped_column(primary_key=True)
    song_id: Mapped[int] = mapped_column(ForeignKey("song.id"))
    label: Mapped[str] = mapped_column(String(200))
    start_s: Mapped[float]
    end_s: Mapped[float]
    song: Mapped[Song] = relationship(back_populates="fragments")
    reference: Mapped[Optional["Reference"]] = relationship(back_populates="fragment", cascade="all, delete-orphan", uselist=False)
    attempts: Mapped[list["Attempt"]] = relationship(back_populates="fragment", cascade="all, delete-orphan")


class Reference(Base):
    """Melodía de referencia de un fragmento; tiempos relativos al inicio del fragmento."""

    __tablename__ = "reference"
    id: Mapped[int] = mapped_column(primary_key=True)
    fragment_id: Mapped[int] = mapped_column(ForeignKey("fragment.id"), unique=True)
    source: Mapped[str] = mapped_column(String(60))
    notes: Mapped[list[dict[str, float]]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(default=now)
    fragment: Mapped[Fragment] = relationship(back_populates="reference")


class PracticeSession(Base):
    __tablename__ = "practice_session"
    id: Mapped[int] = mapped_column(primary_key=True)
    song_id: Mapped[int] = mapped_column(ForeignKey("song.id"))
    goal: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime] = mapped_column(default=now)
    song: Mapped[Song] = relationship(back_populates="sessions")
    attempts: Mapped[list["Attempt"]] = relationship(back_populates="session", cascade="all, delete-orphan", order_by="Attempt.id")
    interventions: Mapped[list["Intervention"]] = relationship(back_populates="session", cascade="all, delete-orphan", order_by="Intervention.id")
    messages: Mapped[list["Message"]] = relationship(back_populates="session", cascade="all, delete-orphan", order_by="Message.id")


class Attempt(Base):
    __tablename__ = "attempt"
    __table_args__ = {"sqlite_autoincrement": True}  # los ids borrados no se reutilizan
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("practice_session.id"))
    fragment_id: Mapped[int] = mapped_column(ForeignKey("fragment.id"))
    created_at: Mapped[datetime] = mapped_column(default=now)
    # tiempo del fragmento que corresponde a t=0 de la grabación; None = se cantó sin reproducción
    playback_offset_s: Mapped[Optional[float]] = mapped_column(default=None)
    has_audio: Mapped[bool] = mapped_column(default=True)
    has_reference: Mapped[bool] = mapped_column(default=False)
    quality: Mapped[str] = mapped_column(String(10), default="")
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    event_counts: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    session: Mapped[PracticeSession] = relationship(back_populates="attempts")
    fragment: Mapped[Fragment] = relationship(back_populates="attempts")


class Intervention(Base):
    __tablename__ = "intervention"
    __table_args__ = {"sqlite_autoincrement": True}  # los ids borrados no se reutilizan
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("practice_session.id"))
    fragment_id: Mapped[int] = mapped_column(ForeignKey("fragment.id", ondelete="CASCADE"))
    source_attempt_id: Mapped[int]
    skill_id: Mapped[str] = mapped_column(String(60))
    catalog_id: Mapped[str] = mapped_column(String(80))
    event_type: Mapped[str] = mapped_column(String(40), default="")
    where: Mapped[str] = mapped_column(String(80), default="")
    instruction: Mapped[str] = mapped_column(Text)
    target: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | evaluated | abandoned
    verdict: Mapped[str] = mapped_column(String(20), default="")
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    evaluated_attempt_id: Mapped[Optional[int]] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=now)
    session: Mapped[PracticeSession] = relationship(back_populates="interventions")


class Message(Base):
    __tablename__ = "message"
    __table_args__ = {"sqlite_autoincrement": True}  # los ids borrados no se reutilizan
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("practice_session.id"))
    role: Mapped[str] = mapped_column(String(20))  # user | teacher
    content: Mapped[str] = mapped_column(Text)
    attempt_id: Mapped[Optional[int]] = mapped_column(default=None)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=now)
    session: Mapped[PracticeSession] = relationship(back_populates="messages")


_engines: dict[str, Any] = {}


def get_sessionmaker(url: str) -> sessionmaker[Session]:
    if url not in _engines:
        engine = create_engine(url, connect_args={"check_same_thread": False})
        Base.metadata.create_all(engine)
        _engines[url] = sessionmaker(engine, expire_on_commit=False)
    return _engines[url]


def get_profile(db: Session) -> Profile:
    p = db.get(Profile, 1)
    if p is None:
        p = Profile(id=1, goals=[], teacher_indications=[], preferences={})
        db.add(p)
        db.commit()
    return p
