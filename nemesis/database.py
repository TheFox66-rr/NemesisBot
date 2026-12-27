"""SQLite bağlantıları ve şema yönetimi. Veri erişimi archive.py içindedir."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


SCHEMA_VERSION = 3


class Database:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError("Veritabanı bu uygulamadan daha yeni; başlatma durduruldu.")
            if version == 0:
                connection.execute("""
                    CREATE TABLE archive_entries (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        owner_id TEXT NOT NULL,
                        kind TEXT NOT NULL CHECK(kind IN ('note','idea','resource','decision')),
                        title TEXT NOT NULL CHECK(length(trim(title)) BETWEEN 1 AND 200),
                        content TEXT NOT NULL CHECK(length(trim(content)) BETWEEN 1 AND 10000),
                        url TEXT,
                        status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','closed')),
                        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                        updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                    )
                """)
                connection.execute("""
                    CREATE TABLE archive_tags (
                        entry_id INTEGER NOT NULL REFERENCES archive_entries(id) ON DELETE CASCADE,
                        tag TEXT NOT NULL CHECK(length(trim(tag)) BETWEEN 1 AND 40),
                        PRIMARY KEY (entry_id, tag)
                    )
                """)
                connection.execute("CREATE INDEX entries_owner_status ON archive_entries(owner_id,status)")
            if version < 2:
                # Kayıt silinse bile paylaşım mesajını kaldırabilmek için FK yok.
                connection.execute("""CREATE TABLE archive_shares (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id TEXT NOT NULL,
                    entry_id INTEGER NOT NULL,
                    guild_id TEXT NOT NULL,
                    channel_id TEXT NOT NULL,
                    snapshot TEXT NOT NULL,
                    message_id TEXT,
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK(status IN ('pending','active','removed','failed','unknown')),
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                )""")
                connection.execute("CREATE INDEX shares_owner_entry ON archive_shares(owner_id,entry_id,id)")
            if version < 3:
                connection.execute("""CREATE TABLE member_profiles (
                    guild_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    skills TEXT NOT NULL,
                    interests TEXT NOT NULL,
                    contribution TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    PRIMARY KEY(guild_id,user_id),
                    CHECK(length(skills)<=500 AND length(interests)<=500 AND length(contribution)<=500)
                )""")
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def healthcheck(self) -> bool:
        with self.connect() as connection:
            return connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
