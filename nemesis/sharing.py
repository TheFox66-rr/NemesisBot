"""Paylaşım günlüğü; Discord'a gönderilen kopyalar özel kayıttan bağımsızdır."""

from .archive import Archive, Entry, LABELS
from .database import Database


def snapshot_text(entry: Entry) -> str:
    text = (f"Nemesis — Kayıt #{entry.id:04d}\n{entry.title}\nTür: {LABELS[entry.kind]}\n"
            f"Durum: {'Açık' if entry.status == 'open' else 'Kapalı'}\n"
            f"Etiketler: {', '.join(entry.tags) or 'Yok'}\n\n{entry.content}")
    if entry.url:
        text += f"\n\nBağlantı: {entry.url}"
    return text


class Shares:
    def __init__(self, database: Database):
        self.database = database

    def create(self, owner_id: int, guild_id: int, channel_id: int, entry: Entry) -> int:
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if not Archive(self.database)._current(connection, owner_id, entry.id, entry):
                raise ValueError("Kayıt artık bulunamıyor. Paylaşım uygulanmadı.")
            cursor = connection.execute("""INSERT INTO archive_shares
                (owner_id,entry_id,guild_id,channel_id,snapshot) VALUES(?,?,?,?,?)""",
                (str(owner_id), entry.id, str(guild_id), str(channel_id), snapshot_text(entry)))
            return cursor.lastrowid

    def update(self, owner_id: int, share_id: int, status: str, message_id: int | None = None):
        if status not in {"active", "removed", "failed", "unknown"}:
            raise ValueError("Geçersiz paylaşım durumu.")
        with self.database.connect() as connection:
            connection.execute("""UPDATE archive_shares SET status=?,message_id=coalesce(?,message_id)
                WHERE owner_id=? AND id=?""", (status, str(message_id) if message_id else None, str(owner_id), share_id))

    def get(self, owner_id: int, share_id: int):
        with self.database.connect() as connection:
            row = connection.execute("SELECT * FROM archive_shares WHERE owner_id=? AND id=?",
                                     (str(owner_id), share_id)).fetchone()
            return dict(row) if row else None

    def list(self, owner_id: int, page: int = 1):
        if not 1 <= page <= 100000:
            raise ValueError("Geçersiz sayfa numarası.")
        with self.database.connect() as connection:
            rows = connection.execute("""SELECT id,entry_id,channel_id,message_id,status FROM archive_shares
                WHERE owner_id=? ORDER BY id DESC LIMIT 11 OFFSET ?""", (str(owner_id), (page - 1) * 10)).fetchall()
            return [dict(row) for row in rows[:10]], len(rows) > 10
