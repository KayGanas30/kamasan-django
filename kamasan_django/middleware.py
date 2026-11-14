"""Backup harian otomatis (sekali per hari, tidak menghalangi permintaan)."""
from studio.services import backup


class BackupHarianMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.sudah = False

    def __call__(self, request):
        if not self.sudah:
            self.sudah = True
            try:
                if backup.perlu_backup_harian():
                    backup.buat_backup("otomatis")
            except Exception:
                pass
        return self.get_response(request)

