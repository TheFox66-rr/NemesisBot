"""Discord nesnelerinden bağımsız erişim politikası."""

from .config import Settings


def private_access_allowed(
    settings: Settings, *, user_id: int, guild_id: int | None, channel_id: int | None
) -> bool:
    # Kanalın altındaki thread'ler dahil, yalnızca tam eşleşme kabul edilir.
    return (
        user_id == settings.owner_id
        and guild_id == settings.guild_id
        and channel_id == settings.private_channel_id
    )


def profile_access_allowed(settings: Settings, *, guild_id: int | None, channel_id: int | None) -> bool:
    return (settings.profile_channel_id is not None and guild_id == settings.guild_id
            and channel_id == settings.profile_channel_id)
