"""Üyelerin yalnızca isteyerek yazdıkları profil alanları."""

from dataclasses import dataclass

from .database import Database


@dataclass(frozen=True)
class Profile:
    skills: str
    interests: str
    contribution: str
    updated_at: str


class Profiles:
    def __init__(self, database: Database):
        self.database = database

    @staticmethod
    def _get(connection, guild_id: int, user_id: int) -> Profile | None:
        row = connection.execute("SELECT skills,interests,contribution,updated_at FROM member_profiles WHERE guild_id=? AND user_id=?",
                                 (str(guild_id), str(user_id))).fetchone()
        return Profile(*row) if row else None

    def get(self, guild_id: int, user_id: int) -> Profile | None:
        with self.database.connect() as connection:
            return self._get(connection, guild_id, user_id)

    def save(self, guild_id: int, user_id: int, expected: Profile | None,
             skills: str, interests: str, contribution: str):
        fields = [value.strip() for value in (skills, interests, contribution)]
        if any(len(value) > 500 for value in fields) or not any(fields):
            raise ValueError("En az bir alanı doldur; her alan en fazla 500 karakter olabilir.")
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if self._get(connection, guild_id, user_id) != expected:
                raise ValueError("Profil bu sırada değişti. Düzenleme formunu yeniden aç.")
            connection.execute("""INSERT INTO member_profiles(guild_id,user_id,skills,interests,contribution)
                VALUES(?,?,?,?,?) ON CONFLICT(guild_id,user_id) DO UPDATE SET
                skills=excluded.skills,interests=excluded.interests,contribution=excluded.contribution,
                updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')""", (str(guild_id), str(user_id), *fields))

    def delete(self, guild_id: int, user_id: int, expected: Profile) -> bool:
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = self._get(connection, guild_id, user_id)
            if current is None:
                return False
            if current != expected:
                raise ValueError("Profil bu sırada değişti. Silme işlemini yeniden başlat.")
            connection.execute("DELETE FROM member_profiles WHERE guild_id=? AND user_id=?",
                               (str(guild_id), str(user_id)))
            return True
