"""Ayrı erişim politikasıyla isteğe bağlı ekip profilleri."""

import asyncio
import logging

import discord
from discord import app_commands

from .access import profile_access_allowed
from .archive_commands import display, reply
from .profiles import Profiles

logger = logging.getLogger(__name__)


async def check_profile_actor(settings, author_id, interaction):
    if (interaction.user.id == author_id and not interaction.user.bot
            and profile_access_allowed(settings, guild_id=interaction.guild_id, channel_id=interaction.channel_id)):
        return True
    await reply(interaction, "Bu profil işlemi burada veya bu kullanıcı için kullanılamaz.")
    return False


class ProfileModal(discord.ui.Modal, title="Nemesis — Ekip profilim"):
    skills = discord.ui.TextInput(label="Beceriler", style=discord.TextStyle.paragraph, required=False, max_length=500)
    interests = discord.ui.TextInput(label="İlgi alanları", style=discord.TextStyle.paragraph, required=False, max_length=500)
    contribution = discord.ui.TextInput(label="Katkı vermek istediğim işler", style=discord.TextStyle.paragraph, required=False, max_length=500)

    def __init__(self, settings, profiles, author_id, expected):
        super().__init__(timeout=600)
        self.settings, self.profiles, self.author_id, self.expected = settings, profiles, author_id, expected
        if expected:
            self.skills.default, self.interests.default = expected.skills, expected.interests
            self.contribution.default = expected.contribution

    async def interaction_check(self, interaction):
        return await check_profile_actor(self.settings, self.author_id, interaction)

    async def on_submit(self, interaction):
        if not await self.interaction_check(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        try:
            await asyncio.to_thread(self.profiles.save, self.settings.guild_id, self.author_id, self.expected,
                                    str(self.skills), str(self.interests), str(self.contribution))
        except ValueError as error:
            await reply(interaction, str(error))
            return
        await reply(interaction, "Profilin kaydedildi. Ekip üyeleri /profil goruntule ile okuyabilir; /profil sil ile kaldırabilirsin.")

    async def on_error(self, interaction, error):
        logger.error("Profil formu başarısız: %s", type(error).__name__)
        await reply(interaction, "Profil kaydı doğrulanamadı; tekrar denemeden önce profilini kontrol et.")


class ProfileDeleteView(discord.ui.View):
    def __init__(self, settings, profiles, author_id, expected):
        super().__init__(timeout=120)
        self.settings, self.profiles, self.author_id, self.expected = settings, profiles, author_id, expected
        self.finished = False
        self.lock = asyncio.Lock()

    async def interaction_check(self, interaction):
        return await check_profile_actor(self.settings, self.author_id, interaction)

    async def on_timeout(self):
        async with self.lock:
            self.finished = True

    async def finish(self, interaction, confirm):
        if not await self.interaction_check(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        async with self.lock:
            if self.finished:
                await reply(interaction, "Bu onay tamamlandı veya süresi doldu. Komutu yeniden kullan.")
                return
            self.finished = True
            for item in self.children:
                item.disabled = True
            self.stop()
            try:
                if confirm:
                    removed = await asyncio.to_thread(self.profiles.delete, self.settings.guild_id, self.author_id, self.expected)
                    text = "Profilin silindi." if removed else "Profil zaten silinmiş."
                else:
                    text = "Silme iptal edildi; profilin korundu."
            except ValueError as error:
                text = str(error)
            await interaction.edit_original_response(content=text, view=self,
                                                       allowed_mentions=discord.AllowedMentions.none())

    @discord.ui.button(label="Profilimi sil", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.finish(interaction, True)

    @discord.ui.button(label="Vazgeç", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.finish(interaction, False)

    async def on_error(self, interaction, error, item):
        logger.error("Profil silme başarısız: %s", type(error).__name__)
        await reply(interaction, "Sonuç doğrulanamadı; profilini kontrol edip tekrar dene.")


def register_profiles(client):
    profiles = Profiles(client.database)
    group = app_commands.Group(name="profil", description="İsteğe bağlı ekip profilleri; yalnızca kendi profilini değiştir")

    @group.command(name="duzenle", description="Ekibin görebileceği kendi isteğe bağlı profilini oluştur veya düzenle")
    async def edit(interaction: discord.Interaction):
        current = await asyncio.to_thread(profiles.get, client.settings.guild_id, interaction.user.id)
        await interaction.response.send_modal(ProfileModal(client.settings, profiles, interaction.user.id, current))

    @group.command(name="goruntule", description="Kendinin veya seçtiğin ekip üyesinin isteğe bağlı profilini oku")
    async def show(interaction: discord.Interaction, uye: discord.Member | None = None):
        member = uye or interaction.user
        if member.guild.id != client.settings.guild_id:
            await reply(interaction, "Üye bu sunucuda bulunmuyor.")
            return
        await interaction.response.defer(ephemeral=True)
        profile = await asyncio.to_thread(profiles.get, client.settings.guild_id, member.id)
        if profile is None:
            await reply(interaction, "Bu üye henüz profil oluşturmadı.")
            return
        text = (f"Ekip profili — {member.display_name[:80]}\n\nBeceriler: {profile.skills or 'Belirtilmedi'}\n\n"
                f"İlgi alanları: {profile.interests or 'Belirtilmedi'}\n\n"
                f"Katkı tercihi: {profile.contribution or 'Belirtilmedi'}\n\nGüncelleme (UTC): {profile.updated_at}")
        escaped = display(text)
        for offset in range(0, len(escaped), 1800):
            await reply(interaction, escaped[offset:offset + 1800])

    @group.command(name="sil", description="Yalnızca kendi ekip profilini onayla sil")
    async def delete(interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        current = await asyncio.to_thread(profiles.get, client.settings.guild_id, interaction.user.id)
        if current is None:
            await reply(interaction, "Henüz profilin yok.")
            return
        await reply(interaction, "Kendi ekip profilin kalıcı silinsin mi? Onay 2 dakika geçerli. Arşiv kayıtları etkilenmez.",
                    view=ProfileDeleteView(client.settings, profiles, interaction.user.id, current))

    client.tree.add_command(group, guild=discord.Object(id=client.settings.guild_id))
