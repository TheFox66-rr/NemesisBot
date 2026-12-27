"""Özel brifing komutu; mevcut özel komut ağacı tarafından yetkilendirilir."""

import asyncio

import discord
from discord import app_commands

from .archive_commands import display, reply
from .briefing import Briefing, TYPE_LABELS, build_briefing


def render_briefing(briefing: Briefing) -> list[str]:
    lines = ["Raymond, özel brifingin:"]
    if briefing.tag:
        lines.append(f"Etiket filtresi: {display(briefing.tag)}")
    lines.append(f"Toplam: {briefing.total} · Açık: {briefing.open_count} · Kapalı: {briefing.closed_count}")
    lines.append(" · ".join(f"{label}: {briefing.by_kind[kind]}" for kind, label in TYPE_LABELS.items()))
    if not briefing.total:
        lines.append("Bu etikette kayıt yok." if briefing.tag else "Henüz kayıt yok. `/arsiv ekle` ile başlayabilirsin.")
    else:
        lines.extend(["", "Son eklenenler:"])
        for item in briefing.recent:
            title = display(" ".join(item.title.split())[:60])
            lines.append(f"#{item.id:04d} · {TYPE_LABELS[item.kind]} · {'Açık' if item.status == 'open' else 'Kapalı'} · {title}")
        lines.extend(["", "Güncel açık konular:"])
        for item in briefing.open_items:
            title = display(" ".join(item.title.split())[:60])
            lines.append(f"#{item.id:04d} · {TYPE_LABELS[item.kind]} · {title}")
        if not briefing.open_items:
            lines.append("Açık kayıt yok.")
        elif briefing.open_count > len(briefing.open_items):
            lines.append(f"{briefing.open_count - len(briefing.open_items)} açık kayıt daha var. `/arsiv listele durum:acik` ile devam et.")
        lines.append("\nAçık konu, kaydın durumunu belirtir; görev veya öncelik çıkarımı yapılmaz.")
    # Satırları bölmeden Discord sınırına uy; tüm parçalar yalnızca sahibine gider.
    pages, page = [], ""
    for line in lines:
        if page and len(page) + len(line) + 1 > 1800:
            pages.append(page)
            page = "Raymond, özel brifing (devam):"
        page += ("\n" if page else "") + line
    if page:
        pages.append(page)
    return pages


def register_briefing(client):
    @client.tree.command(name="brifing", description="Arşivinin özel durumunu ve açık konuları göster",
                         guild=discord.Object(id=client.settings.guild_id))
    async def briefing(interaction: discord.Interaction,
                       etiket: app_commands.Range[str, 1, 40] | None = None,
                       adet: app_commands.Range[int, 1, 10] = 5):
        await interaction.response.defer(ephemeral=True)
        try:
            result = await asyncio.to_thread(build_briefing, client.database, client.settings.owner_id,
                                             tag=etiket, limit=adet)
        except ValueError as error:
            await reply(interaction, str(error))
            return
        for page in render_briefing(result):
            await reply(interaction, page)
