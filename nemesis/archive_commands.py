"""Arşiv slash komutları ve tekrar yetkilendirilen kayıt formu."""

import asyncio
import logging
from typing import Literal

import discord
from discord import app_commands

from .access import private_access_allowed
from .archive import Archive, LABELS, Entry

Kind = Literal["not", "fikir", "kaynak", "karar"]
Status = Literal["acik", "kapali"]
logger = logging.getLogger(__name__)


async def reply(interaction: discord.Interaction, message: str, **extra) -> None:
    options = {"ephemeral": True, "allowed_mentions": discord.AllowedMentions.none(),
               "suppress_embeds": True, **extra}
    if interaction.response.is_done():
        await interaction.followup.send(message, **options)
    else:
        await interaction.response.send_message(message, **options)


def display(value: str) -> str:
    return discord.utils.escape_markdown(value)


class EntryModal(discord.ui.Modal, title="Nemesis — Yeni özel kayıt"):
    heading = discord.ui.TextInput(label="Başlık", max_length=200)
    body = discord.ui.TextInput(label="İçerik", style=discord.TextStyle.paragraph, max_length=4000)
    tags = discord.ui.TextInput(label="Etiketler (virgülle ayır)", required=False, max_length=200)
    url = discord.ui.TextInput(label="Bağlantı (isteğe bağlı HTTP/HTTPS adresi)", required=False, max_length=500)

    def __init__(self, settings, archive: Archive, kind: str, entry: Entry | None = None):
        super().__init__(timeout=600)
        self.settings, self.archive, self.kind = settings, archive, kind
        self.entry = entry
        if entry:
            self.title = f"Nemesis — #{entry.id:04d} düzenle"
            self.heading.default = entry.title
            self.body.default = entry.content
            self.tags.default = ",".join(entry.tags)
            self.url.default = entry.url or ""

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        allowed = private_access_allowed(
            self.settings, user_id=interaction.user.id,
            guild_id=interaction.guild_id, channel_id=interaction.channel_id,
        )
        if not allowed:
            await reply(interaction, "Bu form burada veya bu kullanıcı için kullanılamaz.")
        return allowed

    async def on_submit(self, interaction: discord.Interaction) -> None:
        # Modal gönderimi komut ağacının denetiminden bağımsız bir etkileşimdir.
        if not await self.interaction_check(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        try:
            if self.entry:
                success = await asyncio.to_thread(
                    self.archive.update, self.settings.owner_id, self.entry.id, self.entry,
                    self.kind, str(self.heading), str(self.body), str(self.tags), str(self.url),
                )
                await reply(interaction, f"Raymond, #{self.entry.id:04d} güncellendi." if success
                            else "Raymond, kayıt artık bulunamıyor.")
                return
            number = await asyncio.to_thread(
                self.archive.add, self.settings.owner_id, self.kind,
                str(self.heading), str(self.body), str(self.tags), str(self.url),
            )
        except ValueError as error:
            await reply(interaction, f"Raymond, işlem uygulanmadı: {error}")
            return
        await reply(interaction, f"Raymond, #{number:04d} arşive eklendi. Tür: {self.kind} · Durum: Açık. Yalnızca sana görünür.")

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        logger.error("Arşiv formu başarısız: %s", type(error).__name__)
        await reply(interaction, "Raymond, kayıt işlemi tamamlanamadı. Tekrar denemeden önce arşivini kontrol et.")


class DeleteView(discord.ui.View):
    def __init__(self, settings, archive: Archive, entry: Entry):
        super().__init__(timeout=120)
        self.settings, self.archive, self.entry = settings, archive, entry
        self.finished = False
        self.lock = asyncio.Lock()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not private_access_allowed(self.settings, user_id=interaction.user.id,
                                      guild_id=interaction.guild_id, channel_id=interaction.channel_id):
            await reply(interaction, "Bu onay burada veya bu kullanıcı için kullanılamaz.")
            return False
        return True

    async def on_timeout(self):
        async with self.lock:
            self.finished = True
            for item in self.children:
                item.disabled = True
        # Discord eski düğmeyi gösterse bile süre dolduğunda silme yapılmaz.

    async def finish(self, interaction, delete: bool):
        if not await self.interaction_check(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        async with self.lock:
            if self.finished:
                await reply(interaction, "Bu onay tamamlanmış veya süresi dolmuş. İşlemi yeniden başlat.")
                return
            self.finished = True
            for item in self.children:
                item.disabled = True
            self.stop()
            try:
                if delete:
                    success = await asyncio.to_thread(self.archive.delete, self.settings.owner_id,
                                                       self.entry.id, self.entry)
                    message = (f"Raymond, #{self.entry.id:04d} kalıcı olarak silindi." if success
                               else "Raymond, kayıt zaten silinmiş veya bulunamıyor.")
                else:
                    message = "Raymond, silme iptal edildi. Kayıt korundu."
            except ValueError as error:
                message = f"Raymond, silme uygulanmadı: {error}"
            await interaction.edit_original_response(content=message, view=self,
                                                       allowed_mentions=discord.AllowedMentions.none())

    @discord.ui.button(label="Kalıcı olarak sil", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.finish(interaction, True)

    @discord.ui.button(label="Vazgeç", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.finish(interaction, False)

    async def on_error(self, interaction, error, item):
        logger.error("Silme onayı başarısız: %s", type(error).__name__)
        await reply(interaction, "Raymond, işlem tamamlanamadı. Arşivi kontrol edip tekrar dene.")


async def show_page(interaction, archive, owner_id, page, **filters):
    await interaction.response.defer(ephemeral=True)
    try:
        entries, more = await asyncio.to_thread(archive.list, owner_id, page=page, **filters)
    except ValueError as error:
        await reply(interaction, str(error))
        return
    if not entries:
        await reply(interaction, "Raymond, bu sayfada eşleşen kayıt yok.")
        return
    lines = [f"Raymond, özel arşivin — sayfa {page}:"]
    for entry in entries:
        title = display(entry.title.replace("\n", " ")[:60])
        lines.append(f"#{entry.id:04d} · {LABELS[entry.kind]} · {'Açık' if entry.status == 'open' else 'Kapalı'} · {title}")
    if more:
        lines.append(f"Devamı var. Aynı komutu `sayfa: {page + 1}` ile kullan.")
    await reply(interaction, "\n".join(lines))


def register_archive(client) -> None:
    archive = Archive(client.database)
    group = app_commands.Group(name="arsiv", description="Raymond'un özel arşivi")

    @group.command(name="ekle", description="Özel not, fikir, kaynak veya karar kaydet")
    async def add(interaction: discord.Interaction, tur: Kind):
        await interaction.response.send_modal(EntryModal(client.settings, archive, tur))

    @group.command(name="listele", description="Özel kayıtlarını filtreleyerek listele")
    async def list_entries(interaction: discord.Interaction, sayfa: app_commands.Range[int, 1, 100000] = 1,
                           tur: Kind | None = None, etiket: app_commands.Range[str, 1, 40] | None = None,
                           durum: Status | None = None):
        await show_page(interaction, archive, client.settings.owner_id, sayfa, kind=tur, tag=etiket,
                        status={"acik": "open", "kapali": "closed"}.get(durum))

    @group.command(name="ara", description="Başlık, içerik ve etiketlerde ara")
    async def search(interaction: discord.Interaction, kelime: app_commands.Range[str, 1, 200],
                     sayfa: app_commands.Range[int, 1, 100000] = 1):
        await show_page(interaction, archive, client.settings.owner_id, sayfa, query=kelime)

    @group.command(name="duzenle", description="Bir kaydın başlık, içerik, etiket veya bağlantısını düzenle")
    async def edit(interaction: discord.Interaction, numara: app_commands.Range[int, 1, 2147483647],
                   tur: Kind | None = None):
        # Modal ilk yanıt olmalı; bu kısa yerel okuma defer edilmeden yapılır.
        entry = await asyncio.to_thread(archive.get, client.settings.owner_id, numara)
        if entry is None:
            await reply(interaction, "Raymond, kayıt bulunamadı.")
            return
        await interaction.response.send_modal(EntryModal(client.settings, archive, tur or LABELS[entry.kind], entry))

    @group.command(name="durum", description="Bir kaydı açık veya kapalı yap")
    async def status(interaction: discord.Interaction, numara: app_commands.Range[int, 1, 2147483647], durum: Status):
        await interaction.response.defer(ephemeral=True)
        success = await asyncio.to_thread(archive.set_status, client.settings.owner_id, numara,
                                          {"acik": "open", "kapali": "closed"}[durum])
        await reply(interaction, f"Raymond, #{numara:04d} {'açık' if durum == 'acik' else 'kapalı'} olarak işaretlendi."
                    if success else "Raymond, kayıt bulunamadı.")

    @group.command(name="sil", description="Önizleme ve onayla bir kaydı kalıcı sil")
    async def delete(interaction: discord.Interaction, numara: app_commands.Range[int, 1, 2147483647]):
        await interaction.response.defer(ephemeral=True)
        entry = await asyncio.to_thread(archive.get, client.settings.owner_id, numara)
        if entry is None:
            await reply(interaction, "Raymond, kayıt bulunamadı.")
            return
        preview = display(entry.content[:250])
        await reply(interaction, f"Raymond, #{entry.id:04d} — {display(entry.title)}\n"
                    f"Tür: {LABELS[entry.kind]}\nİçerik önizlemesi:\n{preview}\n\n"
                    "Bu kayıt ve etiketleri kalıcı olarak silinecek. Varsa ekipteki paylaşım mesajları ve "
                    "özel paylaşım geçmişi otomatik silinmez. Onay 2 dakika geçerli. Silinsin mi?",
                    view=DeleteView(client.settings, archive, entry))

    @group.command(name="goruntule", description="Numarasıyla özel bir kaydı aç")
    async def get_entry(interaction: discord.Interaction, numara: app_commands.Range[int, 1, 2147483647]):
        await interaction.response.defer(ephemeral=True)
        entry = await asyncio.to_thread(archive.get, client.settings.owner_id, numara)
        if entry is None:
            await reply(interaction, "Raymond, bu numarayla bir kayıt bulunamadı.")
            return
        text = (f"#{entry.id:04d} — {entry.title}\nTür: {LABELS[entry.kind]}\n"
                f"Durum: {'Açık' if entry.status == 'open' else 'Kapalı'}\n"
                f"Etiketler: {', '.join(entry.tags) or 'Yok'}\nOluşturulma (UTC): {entry.created_at}\n"
                f"Güncelleme (UTC): {entry.updated_at}\n\n{entry.content}")
        if entry.url:
            text += f"\n\nBağlantı: {entry.url}"
        # Discord 2000 karakter sınırına, kaçış karakterleri dahil uy.
        escaped = display(text)
        for offset in range(0, len(escaped), 1800):
            await reply(interaction, escaped[offset:offset + 1800])

    from .share_commands import register_sharing
    register_sharing(client, group)
    client.tree.add_command(group, guild=discord.Object(id=client.settings.guild_id))
