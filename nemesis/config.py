"""Yapılandırma doğrulaması; bu modül ağ veya dosya işlemi yapmaz."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping


class ConfigurationError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    token: str = field(repr=False)
    guild_id: int
    owner_id: int
    private_channel_id: int
    database_path: Path
    team_channel_id: int | None = None
    profile_channel_id: int | None = None
    welcome_channel_id: int | None = None

    @classmethod
    def from_environment(cls, env: Mapping[str, str], project_dir: Path) -> "Settings":
        token = env.get("DISCORD_TOKEN", "").strip()
        if not token:
            raise ConfigurationError("DISCORD_TOKEN eksik; yerel .env dosyasını doldur.")

        def snowflake(name: str) -> int:
            raw = env.get(name, "").strip()
            if not raw.isascii() or not raw.isdecimal():
                raise ConfigurationError(f"{name} pozitif bir Discord kimliği olmalı.")
            value = int(raw)
            if not 0 < value < 2**64:
                raise ConfigurationError(f"{name} geçerli aralıkta değil.")
            return value

        private_channel_id = snowflake("NEMESIS_PRIVATE_CHANNEL_ID")
        team_channel_id = snowflake("NEMESIS_TEAM_CHANNEL_ID") if env.get("NEMESIS_TEAM_CHANNEL_ID", "").strip() else None
        if team_channel_id == private_channel_id:
            raise ConfigurationError("Ekip kanalı özel arşiv kanalıyla aynı olamaz.")
        optional_channels = {}
        for field_name, env_name in (("profile_channel_id", "NEMESIS_PROFILE_CHANNEL_ID"),
                                     ("welcome_channel_id", "NEMESIS_WELCOME_CHANNEL_ID")):
            value = snowflake(env_name) if env.get(env_name, "").strip() else None
            if value == private_channel_id:
                raise ConfigurationError(f"{env_name} özel arşiv kanalı olamaz.")
            optional_channels[field_name] = value
        return cls(
            token=token,
            guild_id=snowflake("DISCORD_GUILD_ID"),
            owner_id=snowflake("NEMESIS_OWNER_ID"),
            private_channel_id=private_channel_id,
            database_path=project_dir / "data" / "nemesis.sqlite3",
            team_channel_id=team_channel_id,
            **optional_channels,
        )
