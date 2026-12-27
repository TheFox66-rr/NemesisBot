# Nemesis

A Discord assistant for private archives, approval-based sharing, optional team profiles, and local SQLite backups.

**Version:** 0.7.0 · **License:** MIT · **Stack:** Python, discord.py, SQLite

## Features

- Owner-only notes, ideas, resources and decisions with tags, search and editing.
- Explicit preview and confirmation before sharing an individual record with the team.
- Private archive briefings without an external AI service.
- Voluntary member profiles; members can edit and delete only their own profiles.
- Optional welcome messages for new members.
- Local database backup and confirmed offline restore with process locking.

## Install

Python 3.11+ is required. From the repository root on Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Fill in your own bot token, server ID, owner ID and private text channel ID in `.env`. Optional sharing, profile and welcome channel IDs may remain blank. Keep `.env` and `data/` private.

```powershell
.\.venv\Scripts\python.exe -m nemesis --check-config
.\.venv\Scripts\python.exe -m nemesis
```

On Linux/macOS use `.venv/bin/python`. Enable Server Members Intent in Discord Developer Portal only when automatic welcome messages are configured. Do not grant Administrator permission. See the [detailed Turkish setup guide](docs/KURULUM.md).

## Commands

Owner-only private channel: `/arsiv`, `/brifing`, `/yedek`, `/sistem`.

Configured profile channel: `/profil duzenle`, `/profil goruntule`, `/profil sil`.

Channel access alone does not grant access to the owner's archive. Forms and confirmation buttons recheck authorization.

## Tests

```powershell
python -m unittest discover -s tests -v
```

65 automated tests cover authorization, data persistence, Turkish search, confirmations, stale forms, migration, profiles, briefings, and backup/restore. Local validation used Windows, Python 3.15.2 and discord.py 2.7.1. The GitHub Actions Windows/Linux matrix is configured but has not yet run remotely. Tests use temporary data and do not require a Discord token.

## Limits

Designed for one server, one archive owner and a small team. Database files and backups are not encrypted. Removing a shared message cannot retract copies someone already saved. A database restore does not restore Discord messages. Local backups are manually triggered; this is not a managed hosting service.

Dependencies retain their own licenses. Nemesis is distributed under the [MIT license](LICENSE). Contributions: [guide](docs/KATKI.md). This project was developed with AI assistance; its implementation and tests are included for review.
