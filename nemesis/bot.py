"""Discord bağlantısı ve özel komutların kaydı."""

import asyncio
import logging

import discord
from discord import app_commands

from . import __version__
from .access import private_access_allowed, profile_access_allowed
from .archive_commands import register_archive
from .briefing_commands import register_briefing
from .config import ConfigurationError, Settings
from .database import Database
from .profile_commands import register_profiles
from .welcome import welcome_member
from .backup_commands import register_backups

logger = logging.getLogger(__name__)


async def private_reply(interaction: discord.Interaction, message: str) -> None:
    options = {"ephemeral": True, "allowed_mentions": discord.AllowedMentions.none()}
    if interaction.response.is_done():
        await interaction.followup.send(message, **options)
    else:
        await interaction.response.send_message(message, **options)


class PrivateCommandTree(app_commands.CommandTree):
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        settings = self.client.settings
        root = (getattr(interaction, "data", None) or {}).get("name")
        if root == "profil":
            if (profile_access_allowed(settings, guild_id=interaction.guild_id, channel_id=interaction.channel_id)
                    and not interaction.user.bot):
                return True
            await private_reply(interaction, "Profil komutları yalnızca ayarlanmış ekip profil kanalında kullanılabilir.")
            return False
        if private_access_allowed(
            settings, user_id=interaction.user.id,
            guild_id=interaction.guild_id, channel_id=interaction.channel_id,
        ):
            return True
        await private_reply(interaction, "Bu komut burada veya bu kullanıcı için kullanılamaz.")
        return False

    async def on_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        # İçerik, token ve hata mesajlarını loga dökme.
        logger.error("Komut başarısız: %s", type(error).__name__)
        await private_reply(interaction, "İşlem tamamlanamadı. Tekrar denemeden önce sonucu kontrol et.")


class NemesisClient(discord.Client):
    def __init__(self, settings: Settings, database: Database):
        intents = discord.Intents.none()
        intents.guilds = True
        intents.members = settings.welcome_channel_id is not None
        super().__init__(intents=intents, allowed_mentions=discord.AllowedMentions.none())
        self.settings = settings
        self.database = database
        self.tree = PrivateCommandTree(self)
        self._register_system_commands()
        register_archive(self)
        register_briefing(self)
        register_profiles(self)
        register_backups(self)

    def _register_system_commands(self) -> None:
        system = app_commands.Group(name="sistem", description="Nemesis sistem bilgisi")

        @system.command(name="durum", description="Özel bağlantıyı ve veritabanını kontrol et")
        async def status(interaction: discord.Interaction) -> None:
            await interaction.response.defer(ephemeral=True)
            healthy = await asyncio.to_thread(self.database.healthcheck)
            await private_reply(
                interaction,
                f"Raymond, Nemesis v{__version__} çevrimiçi. "
                f"Veritabanı: {'hazır' if healthy else 'kontrol gerekli'}. "
                "Özel kullanıcı ve kanal kontrolü etkin. Arşiv ve kayıt yönetimi hazır. "
                + ("Paylaşım hedefi ayarlı; onay sırasında doğrulanır." if self.settings.team_channel_id
                   else "Paylaşım kapalı: ekip kanalı henüz ayarlanmadı."),
            )

        @system.command(name="yardim", description="Mevcut özellikleri göster")
        async def help_command(interaction: discord.Interaction) -> None:
            await private_reply(
                interaction,
                "Raymond, `/arsiv ekle`, `/arsiv listele`, `/arsiv ara`, `/arsiv goruntule` "
                "`/arsiv duzenle`, `/arsiv durum`, `/arsiv sil` ve `/sistem durum` hazır. "
                "`/arsiv paylas`, `/arsiv paylasimlar`, `/arsiv paylasim-kaldir` hazır. "
                "`/brifing` özel arşiv özetini gösterir. Arşiv özel; paylaşım için ekip kanalı ve açık onayın gerekir. "
                "`/yedek al` ve `/yedek listele` yerel yedekleri yönetir. "
                "Ekip kanalında `/profil duzenle`, `/profil goruntule` ve `/profil sil` kullanılabilir.",
            )

        self.tree.add_command(system, guild=discord.Object(id=self.settings.guild_id))

    async def setup_hook(self) -> None:
        await asyncio.to_thread(self.database.initialize)
        guild = await self.fetch_guild(self.settings.guild_id)
        channels = await guild.fetch_channels()
        channel = discord.utils.get(channels, id=self.settings.private_channel_id)
        if channel is None:
            raise ConfigurationError("Özel kanal bulunamadı veya Nemesis kanala erişemiyor. Kanal kimliğini ve Nemesis'in Kanalı Görüntüle iznini kontrol et.")
        if not isinstance(channel, discord.TextChannel):
            raise ConfigurationError("Özel kanal, belirtilen sunucuda bir metin kanalı olmalı.")
        if channel.permissions_for(guild.default_role).view_channel:
            raise ConfigurationError("Özel kanalda @everyone için Kanalı Görüntüle kapalı olmalı.")
        owner = await guild.fetch_member(self.settings.owner_id)
        if not channel.permissions_for(owner).view_channel:
            raise ConfigurationError("Raymond özel kanalı göremiyor; kanal izinlerini kontrol et.")
        bot_member = await guild.fetch_member(self.user.id)
        permissions = channel.permissions_for(bot_member)
        if not permissions.view_channel or not permissions.send_messages:
            raise ConfigurationError("Nemesis için Kanalı Görüntüle ve Mesaj Gönder izinleri gerekli.")
        for label, channel_id in (("Profil", self.settings.profile_channel_id),
                                  ("Karşılama", self.settings.welcome_channel_id)):
            if channel_id is None:
                continue
            team_channel = discord.utils.get(channels, id=channel_id)
            if not isinstance(team_channel, discord.TextChannel):
                raise ConfigurationError(f"{label} kanalı bulunamadı. Kanal kimliği, sunucu ve bot erişimini kontrol et.")
            team_permissions = team_channel.permissions_for(bot_member)
            if not team_permissions.view_channel or not team_permissions.send_messages:
                raise ConfigurationError(f"{label} kanalında Nemesis için görüntüleme ve gönderme izinleri gerekli.")
        # Yalnızca hedef sunucuya kaydet; başka sunuculara global komut yayımlama.
        await self.tree.sync(guild=discord.Object(id=self.settings.guild_id))
        logger.info("Özel kanal doğrulandı; sistem komutları senkronize edildi.")

    async def on_ready(self) -> None:
        logger.info("Nemesis çevrimiçi.")

    async def on_member_join(self, member: discord.Member):
        await welcome_member(self, member)
