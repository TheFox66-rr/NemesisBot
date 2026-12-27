import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord

from nemesis.archive import Archive
from nemesis.bot import NemesisClient
from nemesis.config import Settings, ConfigurationError
from nemesis.database import Database
from nemesis.profiles import Profiles
from nemesis.profile_commands import ProfileModal, ProfileDeleteView
from nemesis.welcome import welcome_member


class ProfileTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.database = Database(Path(self.directory.name) / "test.sqlite3")
        self.database.initialize()
        self.profiles = Profiles(self.database)
        self.settings = Settings("fake-token", 100, 200, 300, self.database.path,
                                 profile_channel_id=500, welcome_channel_id=500)

    async def asyncTearDown(self):
        self.directory.cleanup()

    def interaction(self, user=201, channel=500, guild=100, root="profil"):
        response = SimpleNamespace(is_done=Mock(return_value=False), send_message=AsyncMock(), send_modal=AsyncMock())
        async def defer(**kwargs):
            response.is_done.return_value = True
        response.defer = AsyncMock(side_effect=defer)
        member = SimpleNamespace(id=user, bot=False, guild=SimpleNamespace(id=guild), display_name="Üye")
        return SimpleNamespace(user=member, guild_id=guild, channel_id=channel, data={"name": root},
                               response=response, followup=SimpleNamespace(send=AsyncMock()),
                               edit_original_response=AsyncMock())

    async def test_profile_persists_and_does_not_touch_archive(self):
        number = Archive(self.database).add(200, "not", "Özel arşiv", "Gizli")
        self.profiles.save(100, 201, None, "Python", "Tarih", "Araştırma")
        current = Profiles(Database(self.database.path)).get(100, 201)
        self.assertEqual(current.skills, "Python")
        self.assertIsNone(self.profiles.get(101, 201))
        self.assertIsNone(self.profiles.get(100, 202))
        self.profiles.delete(100, 201, current)
        self.assertIsNotNone(Archive(self.database).get(200, number))

    async def test_empty_invalid_and_stale_profiles_rejected(self):
        with self.assertRaises(ValueError):
            self.profiles.save(100, 201, None, " ", "", "")
        with self.assertRaises(ValueError):
            self.profiles.save(100, 201, None, "x" * 501, "", "")
        self.profiles.save(100, 201, None, "Python", "", "")
        before = self.profiles.get(100, 201)
        self.profiles.save(100, 201, before, "JavaScript", "", "")
        with self.assertRaises(ValueError):
            self.profiles.save(100, 201, before, "Eski form", "", "")
        with self.assertRaises(ValueError):
            self.profiles.delete(100, 201, before)

    async def test_member_profile_access_never_grants_private_commands(self):
        async with NemesisClient(self.settings, self.database) as client:
            self.assertTrue(await client.tree.interaction_check(self.interaction()))
            for root in ["arsiv", "brifing", "sistem", "yedek", "bilinmeyen"]:
                self.assertFalse(await client.tree.interaction_check(self.interaction(root=root)))
            self.assertFalse(await client.tree.interaction_check(self.interaction(channel=501)))
            self.assertFalse(await client.tree.interaction_check(self.interaction(guild=None)))
            self.assertFalse(await client.tree.interaction_check(self.interaction(channel=300)))

    async def test_disabled_profile_and_members_intent_are_optional(self):
        settings = Settings("fake-token", 100, 200, 300, self.database.path)
        async with NemesisClient(settings, self.database) as client:
            self.assertFalse(client.intents.members)
            self.assertFalse(await client.tree.interaction_check(self.interaction()))
        async with NemesisClient(self.settings, self.database) as client:
            self.assertTrue(client.intents.members)
            self.assertFalse(client.intents.message_content)

    async def test_profile_modal_cannot_be_submitted_by_someone_else_or_owner(self):
        modal = ProfileModal(self.settings, self.profiles, 201, None)
        modal.skills._value = "Python"
        for interaction in [self.interaction(user=202), self.interaction(user=200), self.interaction(channel=501)]:
            await modal.on_submit(interaction)
        self.assertIsNone(self.profiles.get(100, 201))
        interaction = self.interaction()
        await modal.on_submit(interaction)
        self.assertEqual(self.profiles.get(100, 201).skills, "Python")
        self.assertTrue(interaction.followup.send.call_args.kwargs["ephemeral"])

    async def test_delete_requires_same_member_and_confirm(self):
        self.profiles.save(100, 201, None, "Python", "", "")
        before = self.profiles.get(100, 201)
        foreign = ProfileDeleteView(self.settings, self.profiles, 201, before)
        await foreign.finish(self.interaction(user=202), True)
        self.assertIsNotNone(self.profiles.get(100, 201))
        foreign.stop()
        cancel = ProfileDeleteView(self.settings, self.profiles, 201, before)
        await cancel.finish(self.interaction(), False)
        self.assertIsNotNone(self.profiles.get(100, 201))
        timed = ProfileDeleteView(self.settings, self.profiles, 201, before)
        await timed.on_timeout()
        await timed.finish(self.interaction(), True)
        self.assertIsNotNone(self.profiles.get(100, 201))
        view = ProfileDeleteView(self.settings, self.profiles, 201, before)
        await asyncio.gather(view.finish(self.interaction(), True), view.finish(self.interaction(), True))
        self.assertIsNone(self.profiles.get(100, 201))

    async def test_profiles_can_be_read_but_edit_and_delete_have_no_target_argument(self):
        self.profiles.save(100, 202, None, "*" * 500, "*" * 500, "*" * 500)
        async with NemesisClient(self.settings, self.database) as client:
            group = client.tree.get_command("profil", guild=discord.Object(id=100))
            self.assertEqual(group.get_command("duzenle").parameters, [])
            self.assertEqual(group.get_command("sil").parameters, [])
            interaction = self.interaction()
            target = SimpleNamespace(id=202, guild=SimpleNamespace(id=100), display_name="@everyone üye")
            await group.get_command("goruntule").callback(interaction, target)
            calls = interaction.followup.send.call_args_list
            self.assertGreater(len(calls), 1)
            for call in calls:
                self.assertLessEqual(len(call.args[0]), 2000)
                self.assertTrue(call.kwargs["ephemeral"])
                self.assertFalse(call.kwargs["allowed_mentions"].everyone)

    async def test_welcome_only_human_members_in_target_guild_and_no_auto_profile(self):
        channel = Mock(spec=discord.TextChannel)
        channel.id, channel.guild = 500, SimpleNamespace(id=100)
        channel.send = AsyncMock()
        client = SimpleNamespace(settings=self.settings, fetch_channel=AsyncMock(return_value=channel))
        member = SimpleNamespace(id=201, bot=False, guild=SimpleNamespace(id=100), display_name="@everyone Yeni Üye")
        await welcome_member(client, member)
        channel.send.assert_awaited_once()
        self.assertFalse(channel.send.call_args.kwargs["allowed_mentions"].everyone)
        self.assertIn("isteğe bağlı", channel.send.call_args.args[0])
        self.assertIsNone(self.profiles.get(100, 201))
        member.bot = True
        await welcome_member(client, member)
        member.bot = False
        member.guild.id = 101
        await welcome_member(client, member)
        self.assertEqual(channel.send.await_count, 1)

    async def test_team_channels_cannot_be_private(self):
        env = {"DISCORD_TOKEN": "fake", "DISCORD_GUILD_ID": "100", "NEMESIS_OWNER_ID": "200",
               "NEMESIS_PRIVATE_CHANNEL_ID": "300"}
        for key in ["NEMESIS_PROFILE_CHANNEL_ID", "NEMESIS_WELCOME_CHANNEL_ID"]:
            with self.assertRaises(ConfigurationError):
                Settings.from_environment(env | {key: "300"}, Path("."))

    async def test_version_two_migration_keeps_archive_and_shares(self):
        number = Archive(self.database).add(200, "not", "Eski kayıt", "Metin")
        from nemesis.sharing import Shares
        share = Shares(self.database).create(200, 100, 400, Archive(self.database).get(200, number))
        with self.database.connect() as connection:
            connection.execute("DROP TABLE member_profiles")
            connection.execute("PRAGMA user_version=2")
        self.database.initialize()
        self.assertIsNotNone(Archive(self.database).get(200, number))
        self.assertIsNotNone(Shares(self.database).get(200, share))
        self.assertIsNone(self.profiles.get(100, 201))
