"""Onaylı, tek mesajlık paylaşım ve paylaşım kaldırma."""

import asyncio
import io
import logging

import discord
from discord import app_commands

from .access import private_access_allowed
from .archive import Archive, Entry
from .archive_commands import display, reply
from .sharing import Shares, snapshot_text

logger = logging.getLogger(__name__)


def payload(entry: Entry):
    text = snapshot_text(entry)
    escaped = display(text)
    if len(escaped) <= 1600:
        return {"content": escaped}
    return {
        "content": f"Nemesis — Kayıt #{entry.id:04d}\n{display(entry.title)}\nTam kayıt ekli metin dosyasında.",
        "file": discord.File(io.BytesIO(text.encode("utf-8")), filename=f"kayit-{entry.id:04d}.txt"),
    }


class ApprovalView(discord.ui.View):
    def __init__(self, settings, action):
        super().__init__(timeout=120)
        self.settings, self.action = settings, action
        self.finished = False
        self.lock = asyncio.Lock()

    async def interaction_check(self, interaction):
        if not private_access_allowed(self.settings, user_id=interaction.user.id,
                                      guild_id=interaction.guild_id, channel_id=interaction.channel_id):
            await reply(interaction, "Bu onay burada veya bu kullanıcı için kullanılamaz.")
            return False
        return True

    async def on_timeout(self):
        async with self.lock:
            self.finished = True

    async def finish(self, interaction, approve):
        if not await self.interaction_check(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        async with self.lock:
            if self.finished:
                await reply(interaction, "Bu onay tamamlanmış veya süresi dolmuş. Yeniden başlat.")
                return
            self.finished = True
            for button in self.children:
                button.disabled = True
            self.stop()
            try:
                message = await self.action() if approve else "Raymond, işlem iptal edildi."
            except ValueError as error:
                message = f"Raymond, {error}"
            except Exception as error:
                logger.error("Paylaşım işlemi başarısız: %s", type(error).__name__)
                message = "Raymond, sonuç doğrulanamadı. Yeniden denemeden önce ekip kanalını ve /arsiv paylasimlar listesini kontrol et."
            await interaction.edit_original_response(content=message, view=self,
                                                       allowed_mentions=discord.AllowedMentions.none())

    @discord.ui.button(label="Onayla", style=discord.ButtonStyle.primary)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.finish(interaction, True)

    @discord.ui.button(label="Vazgeç", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.finish(interaction, False)

    async def on_error(self, interaction, error, item):
        logger.error("Paylaşım onayı başarısız: %s", type(error).__name__)
        await reply(interaction, "Raymond, işlem sonucu doğrulanamadı; ekip kanalını ve paylaşım listesini kontrol et.")


class ShareService:
    def __init__(self, client):
        self.client = client
        self.settings = client.settings
        self.shares = Shares(client.database)

    async def resolve(self, channel_id: int, *, sending: bool = True, attachment: bool = False):
        if channel_id == self.settings.private_channel_id:
            raise ValueError("Özel arşiv kanalı paylaşım hedefi olamaz.")
        try:
            guild = await self.client.fetch_guild(self.settings.guild_id)
            channels = await guild.fetch_channels()
            channel = discord.utils.get(channels, id=channel_id)
            if not isinstance(channel, discord.TextChannel):
                raise ValueError("Ekip kanalı bulunamadı. Aynı sunucudaki metin kanalı kimliğini ve bot erişimini kontrol et.")
            member = await guild.fetch_member(self.client.user.id)
            permissions = channel.permissions_for(member)
            if not permissions.view_channel or (sending and not permissions.send_messages):
                raise ValueError("Nemesis'in ekip kanalında görüntüleme/gönderme izni eksik.")
            if attachment and not permissions.attach_files:
                raise ValueError("Uzun kayıtlar için ekip kanalında Dosya Ekle izni gerekli.")
            return channel
        except discord.HTTPException:
            raise ValueError("Ekip kanalı doğrulanamadı. Botun sunucu ve kanal erişimini kontrol et.") from None

    async def publish(self, entry: Entry, approved_channel_id: int):
        if self.settings.team_channel_id != approved_channel_id:
            raise ValueError("Paylaşım hedefi değişmiş veya kapatılmış. Önizlemeyi yeniden başlat.")
        attachment = len(display(snapshot_text(entry))) > 1600
        channel = await self.resolve(approved_channel_id, attachment=attachment)
        share_id = await asyncio.to_thread(self.shares.create, self.settings.owner_id,
                                           self.settings.guild_id, channel.id, entry)
        message = None
        try:
            outgoing = payload(entry)
            outgoing["content"] += f"\n\nPaylaşım #{share_id:04d} · Onaylı arşiv kopyası"
            message = await channel.send(**outgoing, allowed_mentions=discord.AllowedMentions.none(),
                                         suppress_embeds=True, silent=True)
            await asyncio.to_thread(self.shares.update, self.settings.owner_id, share_id, "active", message.id)
        except Exception as error:
            # Tekrar gönderme yok: zaman aşımı, gönderilmiş bir mesajı gizleyebilir.
            state = "failed" if isinstance(error, (discord.Forbidden, discord.NotFound)) else "unknown"
            if message is not None:
                try:
                    await message.delete()
                    state = "failed"
                except discord.HTTPException:
                    state = "unknown"
            await asyncio.to_thread(self.shares.update, self.settings.owner_id, share_id, state,
                                    message.id if message else None)
            raise ValueError(f"Paylaşım #{share_id:04d} tamamlanamadı. Tekrar göndermeden önce ekip kanalını ve paylaşım listesini kontrol et.") from None
        return f"Raymond, paylaşım #{share_id:04d} ekip kanalına gönderildi. Sonraki özel düzenlemeler bu kopyayı değiştirmez."

    async def remove(self, share_id: int):
        share = await asyncio.to_thread(self.shares.get, self.settings.owner_id, share_id)
        if not share or int(share["guild_id"]) != self.settings.guild_id:
            raise ValueError("Paylaşım bulunamadı.")
        if share["status"] == "removed":
            return "Raymond, bu paylaşım zaten kaldırılmış."
        if not share["message_id"]:
            raise ValueError("Mesaj kimliği doğrulanmamış. Ekip kanalında paylaşım numarasını bulup elle kontrol et; otomatik kaldırma uygulanmadı.")
        channel = await self.resolve(int(share["channel_id"]), sending=False)
        try:
            await channel.get_partial_message(int(share["message_id"])).delete()
        except discord.NotFound:
            pass  # Mesaj zaten kaldırılmış.
        except discord.HTTPException:
            raise ValueError("Mesaj kaldırılamadı; kanal erişimini kontrol edip tekrar dene.") from None
        await asyncio.to_thread(self.shares.update, self.settings.owner_id, share_id, "removed")
        return "Raymond, paylaşım mesajı kaldırıldı. Özel kayıt korundu; daha önce okunmuş veya kopyalanmış içerik geri alınamaz."


def register_sharing(client, group):
    archive, service = Archive(client.database), ShareService(client)

    @group.command(name="paylas", description="Tek bir özel kaydı önizleme ve onayla ekiple paylaş")
    async def share(interaction: discord.Interaction, numara: app_commands.Range[int, 1, 2147483647]):
        target = client.settings.team_channel_id
        if target is None:
            await reply(interaction, "Raymond, ekip kanalı henüz ayarlanmadı. Paylaşım kapalı; özel arşivin çalışmaya devam ediyor.")
            return
        await interaction.response.defer(ephemeral=True)
        entry = await asyncio.to_thread(archive.get, client.settings.owner_id, numara)
        if entry is None:
            await reply(interaction, "Raymond, kayıt bulunamadı.")
            return
        attachment = len(display(snapshot_text(entry))) > 1600
        if attachment and not interaction.app_permissions.attach_files:
            await reply(interaction, "Raymond, uzun kaydı özel önizlemek için Nemesis'e bu kanalda Dosya Ekle izni gerekli.")
            return
        try:
            channel = await service.resolve(target, attachment=attachment)
        except ValueError as error:
            await reply(interaction, str(error))
            return
        preview = payload(entry)
        await reply(interaction, preview.pop("content"), **preview)
        await reply(interaction,
                    f"Raymond, yukarıdaki kaydın TAMAMI (dosya varsa dosyanın tamamı) <#{channel.id}> kanalına gönderilecek. "
                    "Yalnızca bu kayıt paylaşılır. Paylaşım numarası gönderimde eklenecek. Onay 2 dakika geçerli.",
                    view=ApprovalView(client.settings, lambda: service.publish(entry, target)))

    @group.command(name="paylasimlar", description="Paylaşım numaralarını ve gönderim durumlarını özel listele")
    async def list_shares(interaction: discord.Interaction, sayfa: app_commands.Range[int, 1, 100000] = 1):
        await interaction.response.defer(ephemeral=True)
        rows, more = await asyncio.to_thread(service.shares.list, client.settings.owner_id, sayfa)
        labels = {"pending": "Kontrol gerekli", "unknown": "Kontrol gerekli", "active": "Gönderildi",
                  "removed": "Kaldırıldı", "failed": "Başarısız"}
        lines = [f"Raymond, paylaşım geçmişi — sayfa {sayfa}:"]
        for row in rows:
            line = f"Paylaşım #{row['id']:04d} · Kayıt #{row['entry_id']:04d} · {labels[row['status']]}"
            if row["message_id"]:
                line += f"\nhttps://discord.com/channels/{client.settings.guild_id}/{row['channel_id']}/{row['message_id']}"
            lines.append(line)
        if not rows:
            lines.append("Henüz paylaşım yok.")
        if more:
            lines.append(f"Devamı için sayfa: {sayfa + 1}")
        await reply(interaction, "\n".join(lines))

    @group.command(name="paylasim-kaldir", description="Paylaşım numarasıyla ekipteki kopyayı onayla kaldır")
    async def remove(interaction: discord.Interaction, paylasim: app_commands.Range[int, 1, 2147483647]):
        await interaction.response.defer(ephemeral=True)
        row = await asyncio.to_thread(service.shares.get, client.settings.owner_id, paylasim)
        if not row:
            await reply(interaction, "Raymond, paylaşım bulunamadı.")
            return
        await reply(interaction, f"Paylaşım #{paylasim:04d}, kayıt #{row['entry_id']:04d} için ekipteki mesajı kaldırayım mı? "
                    "Özel kayıt korunur. Önceden alınmış kopyalar geri çekilemez. Onay 2 dakika geçerli.",
                    view=ApprovalView(client.settings, lambda: service.remove(paylasim)))
