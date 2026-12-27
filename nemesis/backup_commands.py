"""Discord'a veri dosyası göndermeden, yalnızca sahibine yerel yedek bilgisi."""

import asyncio

import discord
from discord import app_commands

from .archive_commands import reply
from .backups import Backups, BackupError


def register_backups(client):
    backups = Backups(client.settings.database_path)
    group = app_commands.Group(name="yedek", description="Özel yerel veritabanı yedekleri")

    @group.command(name="al", description="Arşiv, paylaşım geçmişi ve profiller için yerel yedek oluştur")
    async def create(interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            path = await asyncio.to_thread(backups.create)
        except BackupError as error:
            await reply(interaction, str(error))
            return
        await reply(interaction, f"Raymond, yedek oluşturuldu: `{path.name}`\nKonum: proje klasöründeki `data/backups`. "
                    "Token ve .env dahil değil. Dosya Discord'a gönderilmedi.")

    @group.command(name="listele", description="Yerel yedeklerin adlarını yalnızca sana listele")
    async def list_backups(interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        files = await asyncio.to_thread(backups.list)
        lines = [f"Raymond, {len(files)} yerel yedek var. Son 10:"]
        lines += [f"`{path.name}`" for path in files[:10]]
        if not files:
            lines.append("Henüz yedek yok. `/yedek al` ile oluşturabilirsin.")
        await reply(interaction, "\n".join(lines))

    client.tree.add_command(group, guild=discord.Object(id=client.settings.guild_id))
