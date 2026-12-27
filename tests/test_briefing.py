import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord

from nemesis.archive import Archive
from nemesis.bot import NemesisClient
from nemesis.briefing import build_briefing
from nemesis.briefing_commands import render_briefing
from nemesis.config import Settings
from nemesis.database import Database
from nemesis.sharing import Shares


class BriefingTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.database = Database(Path(self.directory.name) / "test.sqlite3")
        self.database.initialize()
        self.archive = Archive(self.database)

    def tearDown(self):
        self.directory.cleanup()

    def test_empty_archive(self):
        result = build_briefing(self.database, 200)
        self.assertEqual((result.total, result.open_count, result.closed_count), (0, 0, 0))
        self.assertEqual(result.recent, ())
        self.assertIn("Henüz kayıt yok", render_briefing(result)[0])

    def test_counts_and_owner_isolation(self):
        self.archive.add(200, "not", "Not", "GİZLİ İÇERİK")
        closed = self.archive.add(200, "karar", "Karar", "GİZLİ KARAR")
        self.archive.set_status(200, closed, "closed")
        self.archive.add(201, "fikir", "BAŞKASININ BAŞLIĞI", "Başka içerik")
        result = build_briefing(self.database, 200)
        self.assertEqual((result.total, result.open_count, result.closed_count), (2, 1, 1))
        self.assertEqual(result.by_kind, {"note": 1, "idea": 0, "resource": 0, "decision": 1})
        text = "\n".join(render_briefing(result))
        for hidden in ["BAŞKASININ BAŞLIĞI", "GİZLİ İÇERİK", "GİZLİ KARAR"]:
            self.assertNotIn(hidden, text)
        self.assertNotIn(closed, [item.id for item in result.open_items])

    def test_tag_filter_counts_once_and_normalizes_turkish(self):
        wanted = self.archive.add(200, "fikir", "İş planı", "Metin", "iş, python")
        self.archive.add(200, "not", "Diğer", "Metin", "diger")
        result = build_briefing(self.database, 200, tag=" İŞ ")
        self.assertEqual(result.total, 1)
        self.assertEqual(result.recent[0].id, wanted)
        self.assertEqual(build_briefing(self.database, 200, tag="python").total, 1)
        absent = build_briefing(self.database, 200, tag="%_")
        self.assertEqual(absent.total, 0)
        self.assertIn("Bu etikette kayıt yok", render_briefing(absent)[0])

    def test_deleted_record_and_share_snapshots_are_excluded(self):
        number = self.archive.add(200, "not", "Silinecek", "İçerik")
        entry = self.archive.get(200, number)
        Shares(self.database).create(200, 100, 400, entry)
        self.archive.delete(200, number, entry)
        self.assertEqual(build_briefing(self.database, 200).total, 0)

    def test_limits_and_ordering(self):
        numbers = [self.archive.add(200, "not", f"Not {i}", "Metin") for i in range(8)]
        with self.database.connect() as connection:
            connection.execute("UPDATE archive_entries SET updated_at='2000-01-01T00:00:00Z'")
            connection.execute("UPDATE archive_entries SET updated_at='2099-01-01T00:00:00Z' WHERE id=?", (numbers[0],))
        result = build_briefing(self.database, 200, limit=3)
        self.assertEqual([item.id for item in result.recent], list(reversed(numbers[-3:])))
        self.assertEqual(result.open_items[0].id, numbers[0])
        self.assertEqual(len(result.open_items), 3)
        self.assertIn("5 açık kayıt daha var", "\n".join(render_briefing(result)))

    def test_all_closed_and_invalid_inputs(self):
        number = self.archive.add(200, "not", "Kapalı", "Metin")
        self.archive.set_status(200, number, "closed")
        self.assertIn("Açık kayıt yok", "\n".join(render_briefing(build_briefing(self.database, 200))))
        for options in [{"limit": 0}, {"limit": 11}, {"tag": " "}, {"tag": "x" * 41}]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                build_briefing(self.database, 200, **options)

    def test_long_titles_are_bounded_and_all_items_preserved(self):
        numbers = [self.archive.add(200, "not", "*" * 200, "Metin") for _ in range(10)]
        pages = render_briefing(build_briefing(self.database, 200, limit=10))
        self.assertGreater(len(pages), 1)
        self.assertTrue(all(len(page) <= 1800 for page in pages))
        for number in numbers:
            self.assertIn(f"#{number:04d}", "\n".join(pages))


class BriefingDiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_command_registered_and_sends_only_private_messages(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Database(Path(directory) / "test.sqlite3")
            database.initialize()
            Archive(database).add(200, "not", "@everyone özel başlık", "Metin")
            settings = Settings("fake-token", 100, 200, 300, database.path)
            async with NemesisClient(settings, database) as client:
                command = client.tree.get_command("brifing", guild=discord.Object(id=100))
                self.assertIsNotNone(command)
                self.assertIsNone(client.tree.get_command("brifing"))
                response = SimpleNamespace(is_done=Mock(return_value=False), send_message=AsyncMock())
                async def defer(**kwargs):
                    response.is_done.return_value = True
                response.defer = AsyncMock(side_effect=defer)
                interaction = SimpleNamespace(user=SimpleNamespace(id=200), guild_id=100, channel_id=300,
                                               response=response, followup=SimpleNamespace(send=AsyncMock()))
                self.assertTrue(await client.tree.interaction_check(interaction))
                await command.callback(interaction, None, 5)
                response.defer.assert_awaited_once_with(ephemeral=True)
                for call in interaction.followup.send.call_args_list:
                    self.assertTrue(call.kwargs["ephemeral"])
                    self.assertFalse(call.kwargs["allowed_mentions"].everyone)
                    self.assertTrue(call.kwargs["suppress_embeds"])
                interaction.channel_id = 400
                self.assertFalse(await client.tree.interaction_check(interaction))
