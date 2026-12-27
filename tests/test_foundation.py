import sqlite3
import tempfile
import unittest
from pathlib import Path

from nemesis.access import private_access_allowed
from nemesis.config import ConfigurationError, Settings
from nemesis.database import Database


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings("secret", 100, 200, 300, Path("unused"))

    def test_only_exact_owner_guild_channel_allowed(self):
        cases = [
            (200, 100, 300, True),
            (201, 100, 300, False),  # Yönetici olsa da kimlik eşleşmeli.
            (200, 101, 300, False),
            (200, 100, 301, False),  # Başka kanal veya thread.
            (200, None, 300, False),  # DM.
            (200, 100, None, False),
        ]
        for user, guild, channel, expected in cases:
            with self.subTest(user=user, guild=guild, channel=channel):
                self.assertEqual(private_access_allowed(
                    self.settings, user_id=user, guild_id=guild, channel_id=channel
                ), expected)

    def test_token_hidden_from_representation(self):
        self.assertNotIn("secret", repr(self.settings))


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.env = {"DISCORD_TOKEN": "test-token", "DISCORD_GUILD_ID": "100",
                    "NEMESIS_OWNER_ID": "200", "NEMESIS_PRIVATE_CHANNEL_ID": "300"}

    def test_rejects_invalid_config_without_echoing_values(self):
        for key, value in [("DISCORD_TOKEN", ""), ("NEMESIS_OWNER_ID", "-1"),
                           ("DISCORD_GUILD_ID", "not-an-id"), ("NEMESIS_PRIVATE_CHANNEL_ID", "0")]:
            with self.subTest(key=key), self.assertRaises(ConfigurationError):
                Settings.from_environment(self.env | {key: value}, Path("."))


class DatabaseTests(unittest.TestCase):
    def test_schema_persists_and_reinitialization_preserves_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data" / "test.sqlite3"
            database = Database(path)
            database.initialize()
            with database.connect() as connection:
                connection.execute(
                    "INSERT INTO archive_entries(owner_id,kind,title,content) VALUES(?,?,?,?)",
                    ("200", "note", "Deneme", "İçerik"),
                )
            reopened = Database(path)
            reopened.initialize()
            self.assertTrue(reopened.healthcheck())
            with reopened.connect() as connection:
                row = connection.execute("SELECT * FROM archive_entries").fetchone()
                self.assertEqual(row["title"], "Deneme")
                self.assertEqual(row["status"], "open")
                with self.assertRaises(sqlite3.IntegrityError):
                    connection.execute("UPDATE archive_entries SET kind='unknown'")

    def test_refuses_newer_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Database(Path(directory) / "test.sqlite3")
            with database.connect() as connection:
                connection.execute("PRAGMA user_version = 99")
            with self.assertRaises(RuntimeError):
                database.initialize()


if __name__ == "__main__":
    unittest.main()
