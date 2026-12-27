"""SQLite backup API ile özel yerel yedekler; token dosyası dahil edilmez."""

import os
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .database import SCHEMA_VERSION
from .runtime import RuntimeLock


class BackupError(ValueError):
    pass


REQUIRED_COLUMNS = {
    "archive_entries": {"id", "owner_id", "kind", "title", "content", "url", "status", "created_at", "updated_at"},
    "archive_tags": {"entry_id", "tag"},
    "archive_shares": {"id", "owner_id", "entry_id", "guild_id", "channel_id", "snapshot", "message_id", "status", "created_at"},
    "member_profiles": {"guild_id", "user_id", "skills", "interests", "contribution", "updated_at"},
}


def read_only(path: Path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)


def validate_backup(path: Path):
    try:
        with closing(read_only(path)) as connection:
            if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise BackupError("Yedek bütünlük kontrolünü geçemedi.")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if not 1 <= version <= SCHEMA_VERSION:
                raise BackupError("Yedek desteklenen bir Nemesis şema sürümünde değil.")
            required = ["archive_entries", "archive_tags"]
            if version >= 2:
                required.append("archive_shares")
            if version >= 3:
                required.append("member_profiles")
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables.intersection(REQUIRED_COLUMNS) != set(required):
                raise BackupError("Yedek tabloları belirtilen şema sürümüyle eşleşmiyor.")
            for table in required:
                if table not in tables:
                    raise BackupError("Yedekte gerekli Nemesis tabloları eksik.")
                columns = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
                if not REQUIRED_COLUMNS[table].issubset(columns):
                    raise BackupError("Yedek tablo yapısı Nemesis ile uyumlu değil.")
            if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise BackupError("Yedekte ilişkili kayıt bütünlüğü bozuk.")
    except sqlite3.Error:
        raise BackupError("Yedek okunamıyor veya geçerli bir SQLite dosyası değil.") from None


class Backups:
    def __init__(self, database_path: Path):
        self.database_path = database_path
        self.directory = database_path.parent / "backups"

    def _copy_snapshot(self, source: Path, target: Path):
        # Kaynağı salt okunur aç; yanlış yolda boş bir DB oluşturma.
        deadline = time.monotonic() + 30
        def progress(status, remaining, total):
            if time.monotonic() > deadline:
                raise BackupError("Yedek işlemi zaman aşımına uğradı; veritabanı kullanımını kontrol et.")
        with closing(read_only(source)) as origin, closing(sqlite3.connect(target, timeout=10)) as destination:
            origin.backup(destination, pages=128, progress=progress)

    def create(self) -> Path:
        if not self.database_path.is_file():
            raise BackupError("Yedeklenecek veritabanı bulunamadı. Önce botu en az bir kez başlat.")
        self.directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        name = f"nemesis-{stamp}-{uuid4().hex[:8]}.sqlite3"
        target = self.directory / name
        temporary = self.directory / (".tmp-" + uuid4().hex + ".sqlite3")
        try:
            self._copy_snapshot(self.database_path, temporary)
            validate_backup(temporary)
            os.replace(temporary, target)
            return target
        except sqlite3.Error:
            raise BackupError("Yedek oluşturulamadı; veritabanı erişimini ve disk alanını kontrol et.") from None
        finally:
            temporary.unlink(missing_ok=True)

    def list(self) -> list[Path]:
        if not self.directory.exists():
            return []
        return sorted((path for path in self.directory.glob("nemesis-*.sqlite3")
                       if path.is_file() and not path.is_symlink()), key=lambda path: path.name, reverse=True)

    def restore(self, filename: str, *, confirmed: bool = False) -> Path | None:
        if not confirmed:
            raise BackupError("Geri yükleme mevcut verilerin yerini alır. Açık onay için --confirm-restore eklenmeli.")
        if not re.fullmatch(r"nemesis-[A-Za-z0-9-]+\.sqlite3", filename):
            raise BackupError("Yalnızca --list-backups çıktısındaki dosya adını kullan; klasör yolu verme.")
        source = self.directory / filename
        if source.is_symlink() or not source.is_file():
            raise BackupError("Yedek dosyası data/backups içinde bulunamadı.")
        temporary = self.directory / (".restore-" + uuid4().hex + ".sqlite3")
        with RuntimeLock(self.database_path):
            try:
                self._copy_snapshot(source, temporary)
                validate_backup(temporary)
                # Güncel durum, üzerine yazmadan önce ayrıca korunur.
                safety = self.create() if self.database_path.exists() else None
                self._copy_snapshot(temporary, self.database_path)
                return safety
            except sqlite3.Error:
                raise BackupError("Geri yükleme tamamlanamadı; işlem öncesi güvenlik yedeğini koru ve botu başlatmadan kontrol et.") from None
            finally:
                temporary.unlink(missing_ok=True)
