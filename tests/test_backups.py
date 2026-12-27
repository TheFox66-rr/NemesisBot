import contextlib
import io
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nemesis.archive import Archive
from nemesis.backups import Backups, BackupError, validate_backup
from nemesis.database import Database
from nemesis.profiles import Profiles
from nemesis.runtime import RuntimeLock, RuntimeBusy
from nemesis.sharing import Shares


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.database = Database(self.root / "data" / "nemesis.sqlite3")
        self.database.initialize()
        self.archive = Archive(self.database)
        self.number = self.archive.add(200, "not", "Korunacak", "İlk metin", "etiket")
        self.entry = self.archive.get(200, self.number)
        self.share_id = Shares(self.database).create(200, 100, 400, self.entry)
        Profiles(self.database).save(100, 201, None, "Python", "Tarih", "Araştırma")
        self.backups = Backups(self.database.path)

    def tearDown(self):
        self.directory.cleanup()

    def test_roundtrip_all_modules_and_safety_snapshot(self):
        backup = self.backups.create()
        validate_backup(backup)
        self.archive.update(200, self.number, self.entry, "not", "Daha yeni", "İkinci metin")
        safety = self.backups.restore(backup.name, confirmed=True)
        self.assertIsNotNone(safety)
        restored = self.archive.get(200, self.number)
        self.assertEqual((restored.title, restored.tags), ("Korunacak", ("etiket",)))
        self.assertIsNotNone(Shares(self.database).get(200, self.share_id))
        self.assertEqual(Profiles(self.database).get(100, 201).skills, "Python")
        self.assertEqual(Archive(Database(safety)).get(200, self.number).title, "Daha yeni")

    def test_no_confirmation_does_not_modify_current_database(self):
        backup = self.backups.create()
        self.archive.set_status(200, self.number, "closed")
        with self.assertRaises(BackupError):
            self.backups.restore(backup.name)
        self.assertEqual(self.archive.get(200, self.number).status, "closed")
        self.assertEqual(len(self.backups.list()), 1)

    def test_running_bot_blocks_restore_but_allows_backup(self):
        with RuntimeLock(self.database.path):
            backup = self.backups.create()
            with self.assertRaises(RuntimeBusy):
                self.backups.restore(backup.name, confirmed=True)
            with self.assertRaises(RuntimeBusy):
                with RuntimeLock(self.database.path):
                    pass
        with RuntimeLock(self.database.path):
            pass  # Kilit serbest bırakıldı.

    def test_invalid_or_external_filename_is_rejected(self):
        for name in ["../nemesis-abc.sqlite3", str(self.database.path), "missing.sqlite3", "nemesis-missing.sqlite3"]:
            with self.subTest(name=name), self.assertRaises(BackupError):
                self.backups.restore(name, confirmed=True)
        self.assertIsNotNone(self.archive.get(200, self.number))

    def test_corrupt_backup_keeps_current_data(self):
        self.backups.directory.mkdir(parents=True)
        bad = self.backups.directory / "nemesis-corrupt.sqlite3"
        bad.write_bytes(b"not sqlite")
        with self.assertRaises(BackupError):
            self.backups.restore(bad.name, confirmed=True)
        self.assertEqual(self.archive.get(200, self.number).title, "Korunacak")

    def test_future_or_wrong_schema_is_rejected(self):
        self.backups.directory.mkdir(parents=True)
        bad = self.backups.directory / "nemesis-future.sqlite3"
        with contextlib.closing(sqlite3.connect(bad)) as connection:
            connection.execute("PRAGMA user_version=999")
        with self.assertRaises(BackupError):
            self.backups.restore(bad.name, confirmed=True)
        self.assertIsNotNone(self.archive.get(200, self.number))

    def test_backup_missing_database_does_not_create_empty_database(self):
        path = self.root / "absent.sqlite3"
        with self.assertRaises(BackupError):
            Backups(path).create()
        self.assertFalse(path.exists())

    def test_unique_backups_no_token_and_restore_after_database_removed(self):
        (self.root / ".env").write_text("DISCORD_TOKEN=not-in-backup", encoding="utf-8")
        first, second = self.backups.create(), self.backups.create()
        self.assertNotEqual(first.name, second.name)
        self.assertNotIn(b"not-in-backup", first.read_bytes())
        self.assertEqual(len(self.backups.list()), 2)
        self.database.path.unlink()
        self.assertIsNone(self.backups.restore(first.name, confirmed=True))
        self.assertIsNotNone(self.archive.get(200, self.number))

    def test_wal_mode_backup_includes_committed_wal_data(self):
        with contextlib.closing(sqlite3.connect(self.database.path)) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            number = self.archive.add(200, "fikir", "WAL kaydı", "Metin")
            backup = self.backups.create()
            self.assertIsNotNone(Archive(Database(backup)).get(200, number))

    def test_cli_works_without_token_and_does_not_start_bot(self):
        from nemesis import __main__ as cli
        with patch.object(cli, "PROJECT_DIR", self.root), patch.dict(os.environ, {}, clear=True), \
             patch("sys.argv", ["nemesis", "--backup"]), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(cli.main(), 0)
            self.assertIn("Yedek oluşturuldu", output.getvalue())
        self.assertEqual(len(self.backups.list()), 1)

    def test_legacy_version_two_backup_restores_and_migrates(self):
        with self.database.connect() as connection:
            connection.execute("DROP TABLE member_profiles")
            connection.execute("PRAGMA user_version=2")
        legacy = self.backups.create()
        self.database.initialize()
        self.backups.restore(legacy.name, confirmed=True)
        self.database.initialize()
        self.assertIsNotNone(self.archive.get(200, self.number))
        self.assertIsNotNone(Shares(self.database).get(200, self.share_id))
        self.assertIsNone(Profiles(self.database).get(100, 201))


class BackupCommandTests(unittest.IsolatedAsyncioTestCase):
    async def test_commands_create_local_file_and_never_upload_it(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, Mock
        import discord
        from nemesis.bot import NemesisClient
        from nemesis.config import Settings
        with tempfile.TemporaryDirectory() as directory:
            database = Database(Path(directory) / "data" / "nemesis.sqlite3")
            database.initialize()
            Archive(database).add(200, "not", "Özel", "YÜKLENMEYECEK ÖZEL METİN")
            settings = Settings("fake-token", 100, 200, 300, database.path)
            async with NemesisClient(settings, database) as client:
                group = client.tree.get_command("yedek", guild=discord.Object(id=100))
                self.assertEqual({command.name for command in group.commands}, {"al", "listele"})
                response = SimpleNamespace(is_done=Mock(return_value=False), send_message=AsyncMock())
                async def defer(**kwargs):
                    response.is_done.return_value = True
                response.defer = AsyncMock(side_effect=defer)
                interaction = SimpleNamespace(user=SimpleNamespace(id=200), guild_id=100, channel_id=300,
                                               response=response, followup=SimpleNamespace(send=AsyncMock()))
                self.assertTrue(await client.tree.interaction_check(interaction))
                await group.get_command("al").callback(interaction)
                self.assertEqual(len(Backups(database.path).list()), 1)
                for call in interaction.followup.send.call_args_list:
                    self.assertTrue(call.kwargs["ephemeral"])
                    self.assertNotIn("file", call.kwargs)
                    self.assertNotIn("files", call.kwargs)
                    self.assertNotIn("YÜKLENMEYECEK", call.args[0])
