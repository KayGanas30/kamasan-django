"""Embedding lokal untuk pencarian konteks MATA KAMASAN.

Memakai model embedding Ollama (mis. ``nomic-embed-text``). Bila model belum ada
atau Ollama mati, semua fungsi mengembalikan nilai kosong dan pemanggil otomatis
memakai pencarian kata kunci - jadi aplikasi tetap jalan tanpa GPU/model tambahan.
"""

from __future__ import annotations

import hashlib
import json
import math
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

OLLAMA = "http://127.0.0.1:11434"
KANDIDAT = ("nomic-embed-text", "bge-m3", "mxbai-embed-large", "snowflake-arctic-embed",
            "e5-", "gte-", "all-minilm")

# Simpan hasil deteksi model agar tidak menembak Ollama berulang kali.
_cache = {"waktu": 0.0, "model": None}
TTL = 60.0


def _tags(timeout: float = 2.5) -> list[str]:
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        return [m.get("name", "") for m in data.get("models", [])]
    except Exception:
        return []


def model_embed(paksa: bool = False) -> str:
    """Nama model embedding yang tersedia (kosong bila tidak ada)."""
    import time

    if not paksa and _cache["model"] is not None and (time.time() - _cache["waktu"]) < TTL:
        return _cache["model"]
    daftar = _tags()
    terpilih = ""
    for nama in daftar:
        rendah = nama.lower()
        if any(k in rendah for k in KANDIDAT):
            terpilih = nama
            break
    _cache.update({"waktu": time.time(), "model": terpilih})
    return terpilih


def tersedia() -> bool:
    return bool(model_embed())


def _post(url: str, payload: dict, timeout: float = 60.0) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def vektor_banyak(teks: list[str], model: str = "") -> list[list[float]]:
    """Embedding untuk banyak teks sekaligus (satu permintaan ke Ollama)."""
    model = model or model_embed()
    if not model or not teks:
        return []
    try:
        data = _post(f"{OLLAMA}/api/embed", {"model": model, "input": list(teks)})
        hasil = data.get("embeddings") or []
        if hasil:
            return hasil
    except Exception:
        pass
    # Cadangan: endpoint lama satu per satu.
    keluaran = []
    for t in teks:
        try:
            d = _post(f"{OLLAMA}/api/embeddings", {"model": model, "prompt": t})
            v = d.get("embedding") or []
            if not v:
                return []
            keluaran.append(v)
        except Exception:
            return []
    return keluaran


def vektor(teks: str, model: str = "") -> list[float]:
    hasil = vektor_banyak([teks], model)
    return hasil[0] if hasil else []


def kosinus(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def sidik(teks: str) -> str:
    return hashlib.sha1((teks or "").encode("utf-8", "replace")).hexdigest()[:16]


def _berkas_cache(model: str) -> Path:
    nama = hashlib.sha1(model.encode()).hexdigest()[:12]
    folder = Path(tempfile.gettempdir()) / "mata_kamasan_vektor"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{nama}.json"


def vektor_banyak_bercache(teks: list[str], model: str = "") -> list[list[float]]:
    """Embedding dengan cache di disk supaya restart tidak menghitung ulang."""
    model = model or model_embed()
    if not model or not teks:
        return []
    jalur = _berkas_cache(model)
    try:
        simpan = json.loads(jalur.read_text(encoding="utf-8"))
    except Exception:
        simpan = {}

    kunci = [sidik(t) for t in teks]
    kurang = [i for i, k in enumerate(kunci) if k not in simpan]
    if kurang:
        baru = vektor_banyak([teks[i] for i in kurang], model)
        if len(baru) != len(kurang):
            return []
        for pos, v in zip(kurang, baru, strict=False):
            simpan[kunci[pos]] = v
        try:
            jalur.write_text(json.dumps(simpan), encoding="utf-8")
        except OSError:
            pass

    hasil = [simpan.get(k) for k in kunci]
    if any(v is None for v in hasil):
        return []
    return hasil
