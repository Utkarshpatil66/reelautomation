import os
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import URL, create_engine, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.getenv("REELAUTOMATION_DATA_DIR", str(BACKEND_DIR / "data"))).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_DATABASE_PATH = DATA_DIR / "reelautomation.db"
DATABASE_URL = os.getenv("DATABASE_URL")

engine_url = make_url(DATABASE_URL) if DATABASE_URL else URL.create("sqlite", database=str(DEFAULT_DATABASE_PATH))
connect_args = {"check_same_thread": False} if engine_url.get_backend_name() == "sqlite" else {}
engine = create_engine(engine_url, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
