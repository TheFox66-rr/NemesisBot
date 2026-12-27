import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord

from nemesis.archive import Archive, EntryChanged
from nemesis.bot import NemesisClient
from nemesis.config import ConfigurationError, Settings
from nemesis.database import Database
from nemesis.share_commands import ApprovalView, ShareService, payload
from nemesis.sharing import Shares, snapshot_text


class SharingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.database = Database(Path(self.directory.name) / "test.sqlite3")
        self.database.initialize()
        self.archive = Archive(self.database)
        self.number = self.archive.add(200, "not", "Paylaşılacak", "@everyone seçilen içerik")
        self.entry = self.archive.get(200, self.number)
        self.settings = Settings("fake-token", 100, 200, 300, self.database.path, 400)
        self.client = SimpleNamespace(settings=self.settings, database=self.database, user=SimpleNamespace(id=999))
        self.service = ShareService(self.client)
        self.message = SimpleNamespace(id=900, delete=AsyncMock())
        self.channel = SimpleNamespace(id=400, send=AsyncMock(return_value=self.message),
                                       get_partial_message=Mock(return_value=self.message))
        self.service.resolve = AsyncMock(return_value=self.channel)

    async def asyncTearDown(self):
        self.directory.cleanup()

    def interaction(self, user=200, channel=300):
        response = SimpleNamespace(is_done=Mock(return_value=False), send_message=AsyncMock())
        async def defer(**kwargs):
            response.is_done.return_value = True
        response.defer = AsyncMock(side_effect=defer)
        return SimpleNamespace(user=SimpleNamespace(id=user), guild_id=100, channel_id=channel,
                               response=response, followup=SimpleNamespace(send=AsyncMock()),
                               edit_original_response=AsyncMock())

    async def test_publish_snapshot_is_single_record_and_mentions_disabled(self):
        self.archive.add(200, "not", "Diğer özel kayıt", "GÖNDERİLMEYECEK")
        await self.service.publish(self.entry, 400)
        options = self.channel.send.call_args.kwargs
        self.assertNotIn("GÖNDERİLMEYECEK", options["content"])
        self.assertFalse(options["allowed_mentions"].everyone)
        self.assertFalse(options["allowed_mentions"].users)
        self.assertTrue(options["suppress_embeds"])
        row = self.service.shares.get(200, 1)
        self.assertEqual((row["status"], row["message_id"]), ("active", "900"))
        self.assertIsNone(self.service.shares.get(201, 1))
        self.archive.update(200, self.number, self.entry, "not", "Düzenlendi", "YENİ ÖZEL METİN")
        self.assertNotIn("YENİ ÖZEL METİN", self.service.shares.get(200, 1)["snapshot"])

    async def test_stale_preview_never_sends(self):
        self.archive.set_status(200, self.number, "closed")
        with self.assertRaises(EntryChanged):
            await self.service.publish(self.entry, 400)
        self.channel.send.assert_not_awaited()
        self.assertEqual(self.service.shares.list(200)[0], [])

    async def test_unknown_delivery_not_retried(self):
        self.channel.send.side_effect = TimeoutError()
        with self.assertRaises(ValueError):
            await self.service.publish(self.entry, 400)
        self.assertEqual(self.channel.send.await_count, 1)
        self.assertEqual(self.service.shares.get(200, 1)["status"], "unknown")

    async def test_remove_after_private_record_deleted_and_restart(self):
        await self.service.publish(self.entry, 400)
        self.archive.delete(200, self.number, self.entry)
        self.service.shares = Shares(Database(self.database.path))
        await self.service.remove(1)
        self.message.delete.assert_awaited_once()
        self.assertEqual(self.service.shares.get(200, 1)["status"], "removed")
        await self.service.remove(1)
        self.assertEqual(self.message.delete.await_count, 1)

    async def test_cancel_timeout_and_wrong_identity_do_not_publish(self):
        action = AsyncMock(return_value="Tamam")
        unauthorized = ApprovalView(self.settings, action)
        await unauthorized.finish(self.interaction(user=201), True)
        await unauthorized.finish(self.interaction(channel=301), True)
        unauthorized.stop()
        cancel = ApprovalView(self.settings, action)
        await cancel.finish(self.interaction(), False)
        expired = ApprovalView(self.settings, action)
        await expired.on_timeout()
        await expired.finish(self.interaction(), True)
        action.assert_not_awaited()

    async def test_double_confirmation_calls_action_once(self):
        action = AsyncMock(return_value="Tamam")
        view = ApprovalView(self.settings, action)
        await asyncio.gather(view.finish(self.interaction(), True), view.finish(self.interaction(), True))
        action.assert_awaited_once()

    async def test_long_record_attachment_matches_preview_and_publish(self):
        number = self.archive.add(200, "not", "Uzun kayıt", "metin " * 600)
        entry = self.archive.get(200, number)
        preview, outgoing = payload(entry), payload(entry)
        self.assertEqual(preview["file"].fp.read(), outgoing["file"].fp.read())
        self.assertEqual(payload(entry)["file"].fp.read().decode("utf-8"), snapshot_text(entry))

    async def test_unconfigured_channel_keeps_archive_operational(self):
        settings = Settings("fake-token", 100, 200, 300, self.database.path)
        async with NemesisClient(settings, self.database) as client:
            group = client.tree.get_command("arsiv", guild=discord.Object(id=100))
            interaction = self.interaction()
            await group.get_command("paylas").callback(interaction, self.number)
            self.assertIn("Paylaşım kapalı", interaction.response.send_message.call_args.args[0])
            self.assertIsNotNone(self.archive.get(200, self.number))
            self.assertEqual(Shares(self.database).list(200)[0], [])

    async def test_resolve_rejects_private_channel_before_network(self):
        service = ShareService(self.client)
        with self.assertRaises(ValueError):
            await service.resolve(300)

    async def test_configuration_allows_blank_and_rejects_private_target(self):
        env = {"DISCORD_TOKEN": "fake", "DISCORD_GUILD_ID": "100", "NEMESIS_OWNER_ID": "200",
               "NEMESIS_PRIVATE_CHANNEL_ID": "300", "NEMESIS_TEAM_CHANNEL_ID": ""}
        self.assertIsNone(Settings.from_environment(env, Path(".")).team_channel_id)
        with self.assertRaises(ConfigurationError):
            Settings.from_environment(env | {"NEMESIS_TEAM_CHANNEL_ID": "300"}, Path("."))


class MigrationTests(unittest.TestCase):
    def test_version_one_upgrade_preserves_private_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Database(Path(directory) / "test.sqlite3")
            database.initialize()
            number = Archive(database).add(200, "not", "Eski kayıt", "Korunacak")
            # v1 aynı arşiv tablolarına sahipti; paylaşım tablosu yoktu.
            with database.connect() as connection:
                connection.execute("DROP TABLE archive_shares")
                connection.execute("DROP TABLE member_profiles")
                connection.execute("PRAGMA user_version = 1")
            database.initialize()
            database.initialize()
            self.assertEqual(Archive(database).get(200, number).content, "Korunacak")
            self.assertEqual(Shares(database).list(200)[0], [])
            with database.connect() as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 3)
