"""Bot ve geri yükleme için aynı proje üzerinde tek işlem kilidi."""

import os
from pathlib import Path


class RuntimeBusy(RuntimeError):
    pass


class RuntimeLock:
    def __init__(self, database_path: Path):
        self.path = database_path.parent / ".nemesis.lock"
        self.handle = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open("a+b")
        try:
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            raise RuntimeBusy("Nemesis bu proje klasöründe zaten çalışıyor veya geri yükleme yapılıyor. Önce botu Ctrl+C ile durdur.") from None
        self.handle = handle
        return self

    def __exit__(self, exc_type, exc, traceback):
        if self.handle is not None:
            try:
                self.handle.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
            finally:
                self.handle.close()
                self.handle = None
