"""Pemantauan ringan: klien mengirim ping ke server admin bila diizinkan."""
import json
import socket
import urllib.request

from studio.models import Pengaturan


def konfigurasi():
    return {"url": Pengaturan.ambil("hub_url", "").strip(),
            "token": Pengaturan.ambil("hub_token", "").strip(),
            "aktif": Pengaturan.ambil("hub_aktif", "0") == "1"}


def kirim_ping(user=""):
    k = konfigurasi()
    if not (k["aktif"] and k["url"]):
        return {"ok": False, "pesan": "Pemantauan tidak diaktifkan."}
    data = json.dumps({"nama": socket.gethostname(), "user": user, "versi": "1.0"}).encode()
    req = urllib.request.Request(k["url"].rstrip("/") + "/api/ping/", data=data,
                                 headers={"Content-Type": "application/json", "X-Ping-Token": k["token"]})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return {"ok": r.status == 200}
    except Exception as e:
        return {"ok": False, "pesan": str(e)}
