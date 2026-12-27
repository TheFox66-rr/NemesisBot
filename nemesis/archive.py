"""Özel arşiv veri erişimi. Her sorgu açıkça bir sahip kimliğiyle sınırlıdır."""

from dataclasses import dataclass
from urllib.parse import urlsplit

from .database import Database

KINDS = {"not": "note", "fikir": "idea", "kaynak": "resource", "karar": "decision"}
LABELS = {value: key for key, value in KINDS.items()}
PAGE_SIZE = 10


def fold(value: str) -> str:
    return value.translate(str.maketrans({"I": "ı", "İ": "i"})).casefold().replace("\u0307", "")


@dataclass(frozen=True)
class Entry:
    id: int
    kind: str
    title: str
    content: str
    url: str | None
    status: str
    created_at: str
    tags: tuple[str, ...]
    updated_at: str


class EntryChanged(ValueError):
    pass


class Archive:
    def __init__(self, database: Database):
        self.database = database

    @staticmethod
    def validate(kind: str, title: str, content: str, tags: str, url: str):
        title, content, url = title.strip(), content.strip(), url.strip()
        if kind not in KINDS:
            raise ValueError("Kayıt türü geçerli değil.")
        if not 1 <= len(title) <= 200 or not 1 <= len(content) <= 4000:
            raise ValueError("Başlık 1–200, içerik 1–4000 karakter olmalı.")
        if len(tags) > 200:
            raise ValueError("Etiket metni en fazla 200 karakter olabilir.")
        normalized = sorted({fold(tag.strip()) for tag in tags.split(",") if tag.strip()})
        if len(normalized) > 10 or any(len(tag) > 40 for tag in normalized):
            raise ValueError("En fazla 10 etiket; her etiket en fazla 40 karakter olabilir.")
        if url:
            try:
                parsed = urlsplit(url)
                valid = parsed.scheme.lower() in {"http", "https"} and bool(parsed.hostname)
                valid = valid and not parsed.username and not parsed.password
            except ValueError:
                valid = False
            if not valid or len(url) > 500 or any(character.isspace() for character in url):
                raise ValueError("Bağlantı, kullanıcı bilgisi içermeyen geçerli bir HTTP/HTTPS adresi olmalı.")
        return title, content, normalized, url

    def add(self, owner_id: int, kind: str, title: str, content: str,
            tags: str = "", url: str = "") -> int:
        title, content, normalized, url = self.validate(kind, title, content, tags, url)
        with self.database.connect() as connection:
            cursor = connection.execute(
                "INSERT INTO archive_entries(owner_id,kind,title,content,url) VALUES(?,?,?,?,?)",
                (str(owner_id), KINDS[kind], title, content, url or None),
            )
            entry_id = cursor.lastrowid
            connection.executemany(
                "INSERT INTO archive_tags(entry_id,tag) VALUES(?,?)",
                [(entry_id, tag) for tag in normalized],
            )
            return entry_id

    @staticmethod
    def _entry(connection, row) -> Entry:
        tags = connection.execute(
            "SELECT tag FROM archive_tags WHERE entry_id=? ORDER BY tag", (row["id"],)
        ).fetchall()
        return Entry(row["id"], row["kind"], row["title"], row["content"],
                     row["url"], row["status"], row["created_at"], tuple(tag[0] for tag in tags), row["updated_at"])

    def _current(self, connection, owner_id: int, number: int, expected: Entry) -> bool:
        row = connection.execute("SELECT * FROM archive_entries WHERE owner_id=? AND id=?",
                                 (str(owner_id), number)).fetchone()
        if row is None:
            return False
        if self._entry(connection, row) != expected:
            raise EntryChanged("Kayıt bu sırada değişti. Yeniden açıp işlemi tekrar başlat.")
        return True

    def update(self, owner_id: int, number: int, expected: Entry, kind: str,
               title: str, content: str, tags: str = "", url: str = "") -> bool:
        title, content, normalized, url = self.validate(kind, title, content, tags, url)
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if not self._current(connection, owner_id, number, expected):
                return False
            connection.execute("""UPDATE archive_entries SET kind=?,title=?,content=?,url=?,
                updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE owner_id=? AND id=?""",
                (KINDS[kind], title, content, url or None, str(owner_id), number))
            connection.execute("DELETE FROM archive_tags WHERE entry_id=?", (number,))
            connection.executemany("INSERT INTO archive_tags(entry_id,tag) VALUES(?,?)",
                                   [(number, tag) for tag in normalized])
            return True

    def set_status(self, owner_id: int, number: int, status: str) -> bool:
        if status not in {"open", "closed"}:
            raise ValueError("Durum geçerli değil.")
        with self.database.connect() as connection:
            result = connection.execute("""UPDATE archive_entries SET status=?,
                updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE owner_id=? AND id=?""",
                (status, str(owner_id), number))
            return result.rowcount == 1

    def delete(self, owner_id: int, number: int, expected: Entry) -> bool:
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if not self._current(connection, owner_id, number, expected):
                return False
            connection.execute("DELETE FROM archive_entries WHERE owner_id=? AND id=?", (str(owner_id), number))
            return True

    def get(self, owner_id: int, number: int) -> Entry | None:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM archive_entries WHERE owner_id=? AND id=?", (str(owner_id), number)
            ).fetchone()
            return self._entry(connection, row) if row else None

    def list(self, owner_id: int, *, page: int = 1, kind: str | None = None,
             tag: str | None = None, status: str | None = None,
             query: str | None = None) -> tuple[list[Entry], bool]:
        if not 1 <= page <= 100000:
            raise ValueError("Sayfa numarası 1–100000 arasında olmalı.")
        conditions, values = ["e.owner_id=?"], [str(owner_id)]
        if kind is not None:
            if kind not in KINDS:
                raise ValueError("Kayıt türü geçerli değil.")
            conditions.append("e.kind=?")
            values.append(KINDS[kind])
        if status is not None:
            if status not in {"open", "closed"}:
                raise ValueError("Durum geçerli değil.")
            conditions.append("e.status=?")
            values.append(status)
        if tag is not None:
            conditions.append("EXISTS(SELECT 1 FROM archive_tags t WHERE t.entry_id=e.id AND t.tag=?)")
            values.append(fold(tag.strip()))
        if query is not None:
            query = fold(query.strip())
            if not 1 <= len(query) <= 200:
                raise ValueError("Arama metni 1–200 karakter olmalı.")
            conditions.append("""(instr(search_fold(e.title),?)>0 OR instr(search_fold(e.content),?)>0
                OR EXISTS(SELECT 1 FROM archive_tags t WHERE t.entry_id=e.id AND instr(t.tag,?)>0))""")
            values.extend([query, query, query])
        with self.database.connect() as connection:
            connection.create_function("search_fold", 1, fold, deterministic=True)
            rows = connection.execute(
                "SELECT e.* FROM archive_entries e WHERE " + " AND ".join(conditions)
                + " ORDER BY e.id DESC LIMIT ? OFFSET ?",
                [*values, PAGE_SIZE + 1, (page - 1) * PAGE_SIZE],
            ).fetchall()
            return [self._entry(connection, row) for row in rows[:PAGE_SIZE]], len(rows) > PAGE_SIZE
