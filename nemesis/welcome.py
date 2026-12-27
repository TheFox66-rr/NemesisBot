"""Yalnızca yeni katılım olayında çalışan kısa karşılama; profil otomatik oluşmaz."""

import logging

import discord

from .archive_commands import display

logger = logging.getLogger(__name__)


async def welcome_member(client, member):
    settings = client.settings
    if (settings.welcome_channel_id is None or member.bot
            or member.guild.id != settings.guild_id):
        return
    try:
        channel = await client.fetch_channel(settings.welcome_channel_id)
        if (not isinstance(channel, discord.TextChannel) or channel.guild.id != settings.guild_id
                or channel.id == settings.private_channel_id):
            logger.error("Karşılama kanalı geçerli bir ekip metin kanalı değil.")
            return
        name = display(" ".join(member.display_name.split())[:80])
        text = f"Blacklist'e hoş geldin, {name}. Burada birbirimizi tanır, fikirleri ve işleri birlikte geliştiririz."
        if settings.profile_channel_id is not None:
            text += (f"\nİstersen <#{settings.profile_channel_id}> kanalında `/profil duzenle` ile becerilerini, "
                     "ilgi alanlarını ve katkı tercihlerini ekiple paylaşabilirsin. Profil oluşturmak isteğe bağlıdır.")
        await channel.send(text, allowed_mentions=discord.AllowedMentions.none(), suppress_embeds=True)
    except discord.HTTPException as error:
        logger.error("Karşılama gönderilemedi: %s", type(error).__name__)


