import argparse
import asyncio
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from discord import PrivilegedIntentsRequired

from .config import ConfigurationError, Settings
from .database import Database
from .backups import Backups, BackupError
from .runtime import RuntimeLock, RuntimeBusy

PROJECT_DIR = Path(__file__).resolve().parent.parent


async def run_bot(settings: Settings) -> None:
    from .bot import NemesisClient

    async with NemesisClient(settings, Database(settings.database_path)) as client:
        await client.start(settings.token)


def main() -> int:
    parser = argparse.ArgumentParser(description="Nemesis özel Discord asistanı")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check-config", action="store_true", help="Ağa bağlanmadan yapılandırmayı doğrula")
    modes.add_argument("--backup", action="store_true", help="Veritabanının yerel yedeğini oluştur")
    modes.add_argument("--list-backups", action="store_true", help="Yerel yedek dosya adlarını göster")
    modes.add_argument("--restore-backup", metavar="DOSYA_ADI", help="data/backups içindeki yedeği geri yükle; bot kapalı olmalı")
    parser.add_argument("--confirm-restore", action="store_true", help="Mevcut verinin yedekle değiştirilmesini onayla")
    args = parser.parse_args()
    if args.confirm_restore and not args.restore_backup:
        parser.error("--confirm-restore yalnızca --restore-backup ile kullanılabilir")
    load_dotenv(PROJECT_DIR / ".env", override=False)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # Discord HTTP/gateway hata ayrıntılarının özel verileri loglamasını önle.
    logging.getLogger("discord").setLevel(logging.CRITICAL)
    try:
        backups = Backups(PROJECT_DIR / "data" / "nemesis.sqlite3")
        if args.backup:
            print(f"Yedek oluşturuldu: {backups.create()}")
            return 0
        if args.list_backups:
            files = backups.list()
            print("\n".join(path.name for path in files) if files else "Henüz yerel yedek yok.")
            return 0
        if args.restore_backup:
            safety = backups.restore(args.restore_backup, confirmed=args.confirm_restore)
            print("Geri yükleme tamamlandı; bot yeniden başlatılabilir.")
            if safety:
                print(f"İşlem öncesi güvenlik yedeği: {safety.name}")
            print("Discord'daki mesajlar geri yüklenmez; paylaşım durumlarını /arsiv paylasimlar ile kontrol et.")
            return 0
        settings = Settings.from_environment(os.environ, PROJECT_DIR)
        if args.check_config:
            print("Yapılandırma biçimi geçerli. Token ve Discord izinleri çevrimdışı doğrulanmadı.")
            return 0
        with RuntimeLock(settings.database_path):
            asyncio.run(run_bot(settings))
    except (BackupError, RuntimeBusy) as error:
        print(f"İşlem uygulanmadı: {error}")
        return 1
    except ConfigurationError as error:
        print(f"Yapılandırma hatası: {error}")
        return 1
    except KeyboardInterrupt:
        return 0
    except PrivilegedIntentsRequired:
        print("Karşılama için Developer Portal > Bot > Privileged Gateway Intents > Server Members Intent açılmalı. "
              "Alternatif olarak .env içindeki NEMESIS_WELCOME_CHANNEL_ID değerini boş bırakıp otomatik karşılamayı kapat.")
        return 1
    except Exception as error:
        logging.getLogger("nemesis").error(
            "Başlatma/çalışma hatası: %s. Token, kimlikler, ağ ve izinleri kontrol et.", type(error).__name__
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
