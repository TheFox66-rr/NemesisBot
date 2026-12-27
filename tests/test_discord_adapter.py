"""Discord'a bağlanmadan gerçek komut ağacını ve erişim kapısını test eder."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord

from nemesis.bot import NemesisClient
from nemesis.config import Settings
from nemesis.database import Database


class DiscordAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.database = Database(Path(self.directory.name) / "test.sqlite3")
        self.database.initialize()
        self.client = NemesisClient(Settings("not-a-real-token", 100, 200, 300, self.database.path), self.database)

    async def asyncTearDown(self):
        await self.client.close()
        self.directory.cleanup()

    def interaction(self, user=200, guild=100, channel=300):
        return SimpleNamespace(
            user=SimpleNamespace(id=user), guild_id=guild, channel_id=channel,
            response=SimpleNamespace(
                is_done=Mock(return_value=False), send_message=AsyncMock(), defer=AsyncMock(),
            ),
            followup=SimpleNamespace(send=AsyncMock()),
        )

    async def test_tree_rejects_other_user_with_private_response(self):
        interaction = self.interaction(user=201)
        self.assertFalse(await self.client.tree.interaction_check(interaction))
        options = interaction.response.send_message.call_args.kwargs
        self.assertTrue(options["ephemeral"])
        self.assertFalse(options["allowed_mentions"].everyone)

    async def test_authorized_owner_passes_and_commands_are_guild_only(self):
        self.assertTrue(await self.client.tree.interaction_check(self.interaction()))
        self.assertEqual(self.client.tree.get_commands(), [])
        system = self.client.tree.get_commands(guild=discord.Object(id=100))[0]
        self.assertEqual(system.name, "sistem")
        self.assertEqual({command.name for command in system.commands}, {"durum", "yardim"})
        archive = self.client.tree.get_command("arsiv", guild=discord.Object(id=100))
        self.assertEqual({command.name for command in archive.commands},
                         {"ekle", "listele", "ara", "goruntule", "duzenle", "durum", "sil",
                          "paylas", "paylasimlar", "paylasim-kaldir"})

    async def test_full_record_is_split_privately_without_losing_content(self):
        from nemesis.archive import Archive
        from nemesis.archive_commands import display
        content = "*" * 4000
        number = Archive(self.database).add(200, "not", "Uzun not", content)
        interaction = self.interaction()
        async def mark_deferred(**kwargs):
            interaction.response.is_done.return_value = True
        interaction.response.defer.side_effect = mark_deferred
        archive = self.client.tree.get_command("arsiv", guild=discord.Object(id=100))
        await archive.get_command("goruntule").callback(interaction, number)
        messages = interaction.followup.send.call_args_list
        self.assertGreater(len(messages), 1)
        for call in messages:
            self.assertLessEqual(len(call.args[0]), 2000)
            self.assertTrue(call.kwargs["ephemeral"])
        self.assertIn(display(content), "".join(call.args[0] for call in messages))

    async def test_status_reads_database_and_replies_privately(self):
        interaction = self.interaction()
        async def mark_deferred(**kwargs):
            interaction.response.is_done.return_value = True
        interaction.response.defer.side_effect = mark_deferred
        system = self.client.tree.get_commands(guild=discord.Object(id=100))[0]
        await system.get_command("durum").callback(interaction)
        interaction.response.defer.assert_awaited_once_with(ephemeral=True)
        self.assertTrue(interaction.followup.send.call_args.kwargs["ephemeral"])
        self.assertIn("hazır", interaction.followup.send.call_args.args[0])
