"""Yapay zekâ kullanmadan, özel arşiv kayıtlarından tutarlı brifing üretir."""

from dataclasses import dataclass

from .archive import fold
from .database import Database

TYPE_LABELS = {"note": "Not", "idea": "Fikir", "resource": "Kaynak", "decision": "Karar"}


@dataclass(frozen=True)
class BriefItem:
    id: int
    title: str
    kind: str
    status: str


@dataclass(frozen=True)
class Briefing:
    total: int
    open_count: int
    closed_count: int
    by_kind: dict[str, int]
    recent: tuple[BriefItem, ...]
    open_items: tuple[BriefItem, ...]
    tag: str | None


def build_briefing(database: Database, owner_id: int, *, tag: str | None = None, limit: int = 5) -> Briefing:
    if not 1 <= limit <= 10:
        raise ValueError("Liste adedi 1–10 arasında olmalı.")
    conditions, parameters = ["e.owner_id=?"], [str(owner_id)]
    if tag is not None:
        tag = fold(tag.strip())
        if not 1 <= len(tag) <= 40:
            raise ValueError("Etiket 1–40 karakter olmalı.")
        conditions.append("EXISTS(SELECT 1 FROM archive_tags t WHERE t.entry_id=e.id AND t.tag=?)")
        parameters.append(tag)
    where = " AND ".join(conditions)
    with database.connect() as connection:
        # Tüm sayılar ve listeler aynı okuma anına aittir.
        connection.execute("BEGIN")
        counts = connection.execute(
            "SELECT e.kind,e.status,count(*) AS n FROM archive_entries e WHERE " + where
            + " GROUP BY e.kind,e.status", parameters,
        ).fetchall()
        recent = connection.execute(
            "SELECT e.id,e.title,e.kind,e.status FROM archive_entries e WHERE " + where
            + " ORDER BY e.id DESC LIMIT ?", [*parameters, limit],
        ).fetchall()
        open_rows = connection.execute(
            "SELECT e.id,e.title,e.kind,e.status FROM archive_entries e WHERE " + where
            + " AND e.status='open' ORDER BY e.updated_at DESC,e.id DESC LIMIT ?", [*parameters, limit],
        ).fetchall()
    by_kind = dict.fromkeys(TYPE_LABELS, 0)
    open_count, closed_count = 0, 0
    for row in counts:
        by_kind[row["kind"]] += row["n"]
        if row["status"] == "open":
            open_count += row["n"]
        else:
            closed_count += row["n"]
    def items(rows):
        return tuple(BriefItem(row["id"], row["title"], row["kind"], row["status"]) for row in rows)
    return Briefing(open_count + closed_count, open_count, closed_count, by_kind,
                    items(recent), items(open_rows), tag)
