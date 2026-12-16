"""SQLAlchemy database setup (SQLite for the prototype)."""
from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(settings.database_url, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_sqlite_columns() -> None:
    if not settings.database_url.startswith("sqlite"):
        return
    insp = inspect(engine)
    with engine.begin() as conn:
        if insp.has_table("gmail_accounts"):
            cols = {c["name"] for c in insp.get_columns("gmail_accounts")}
            ddl = []
            if "watch_label" not in cols:
                ddl.append("ALTER TABLE gmail_accounts ADD COLUMN watch_label VARCHAR(64) DEFAULT 'INBOX'")
            if "last_sync_at" not in cols:
                ddl.append("ALTER TABLE gmail_accounts ADD COLUMN last_sync_at DATETIME")
            if "last_sync_status" not in cols:
                ddl.append("ALTER TABLE gmail_accounts ADD COLUMN last_sync_status VARCHAR(50) DEFAULT 'never'")
            if "last_error" not in cols:
                ddl.append("ALTER TABLE gmail_accounts ADD COLUMN last_error TEXT DEFAULT ''")
            for stmt in ddl:
                conn.execute(text(stmt))
        if insp.has_table("messages"):
            msg_cols = {c["name"]: c for c in insp.get_columns("messages")}
            gmail_col = msg_cols.get("gmail_message_id")
            if gmail_col and not gmail_col.get("nullable", True):
                # SQLite cannot ALTER COLUMN nullability; rebuild table preserving data.
                cols = list(msg_cols.keys())
                select_cols = ", ".join(
                    "NULLIF(gmail_message_id, '')" if c == "gmail_message_id" else c for c in cols
                )
                col_defs = []
                for c in cols:
                    info = msg_cols[c]
                    col_type = str(info["type"]) or "TEXT"
                    if c == "id":
                        col_defs.append("id INTEGER NOT NULL PRIMARY KEY")
                    elif c == "gmail_message_id":
                        col_defs.append("gmail_message_id VARCHAR(128)")
                    elif c == "user_id":
                        col_defs.append("user_id INTEGER NOT NULL REFERENCES users(id)")
                    else:
                        default = info.get("default")
                        dflt = f" DEFAULT {default}" if default is not None else ""
                        notnull = " NOT NULL" if not info.get("nullable", True) else ""
                        col_defs.append(f"{c} {col_type}{notnull}{dflt}")
                conn.execute(text("DROP TABLE IF EXISTS messages__new"))
                conn.execute(text(f"CREATE TABLE messages__new ({', '.join(col_defs)})"))
                conn.execute(text(f"INSERT INTO messages__new ({', '.join(cols)}) SELECT {select_cols} FROM messages"))
                conn.execute(text("DROP TABLE messages"))
                conn.execute(text("ALTER TABLE messages__new RENAME TO messages"))
            else:
                try:
                    conn.execute(text("UPDATE messages SET gmail_message_id = NULL WHERE gmail_message_id = ''"))
                except Exception:
                    pass
            try:
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_messages_user_id ON messages(user_id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_messages_timestamp ON messages(timestamp)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_messages_prediction ON messages(prediction)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_messages_gmail_message_id ON messages(gmail_message_id)"))
                conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_messages_user_gmail_id ON messages(user_id, gmail_message_id)"))
            except Exception:
                pass


def init_db() -> None:
    """Create tables if they do not exist."""
    from app import models  # noqa: F401  (register mappers)

    Base.metadata.create_all(bind=engine)
    _ensure_sqlite_columns()

