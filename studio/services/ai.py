"""AI: Ollama lokal, DeepSeek cloud, dan protokol berpikir wajib."""
import json
import os
import urllib.error
import urllib.request

from django.conf import settings

OLLAMA = "http://127.0.0.1:11434"
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-chat"

PROTOKOL = """PROTOKOL BERPIKIR (WAJIB):
A. [DRAF CEPAT] satu paragraf penilaian intuitif.
B. [PEMICU] sebut yang aktif: keputusan tak dapat diubah / yakin tinggi bukti rendah / kerugian besar.
C. [ANALISIS LAMBAT] langkah rinci.
D. [BINGKAI GANDA] dua bingkai berlawanan; tunjukkan bila kesimpulan berubah.
E. [KERUGIAN SIAPA] siapa menanggung kerugian dan seberapa besar.
F. [TINGKAT DASAR] angka dasar; bila tidak ada tulis "TINGKAT DASAR: tidak tersedia" dan turunkan keyakinan.
G. [BIAS TERDAFTAR] daftar bias yang mungkin; bias terdaftar berhak memveto.
H. [KESIMPULAN] + [KEYAKINAN: rendah/sedang/tinggi] + [VETO: ada/tidak].
Cepat mengusulkan, lambat memutuskan, batas keras menjaga dasar.
"""


def _post(url, payload, timeout=600, headers=None):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


# ---------- Ollama ----------
def status_lokal():
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=4) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        return {"aktif": True, "model": [m.get("name", "") for m in d.get("models", [])]}
    except Exception:
        return {"aktif": False, "model": []}


def _ollama(prompt, model="", num_predict=800):
    s = status_lokal()
    if not s["aktif"]:
        return {"ok": False, "pesan": "Ollama belum aktif di 127.0.0.1:11434."}
    model = model or (s["model"][0] if s["model"] else "")
    if not model:
        return {"ok": False, "pesan": "Belum ada model. Jalankan: ollama pull qwen2.5:3b"}
    try:
        d = _post(f"{OLLAMA}/api/generate", {"model": model, "prompt": prompt, "stream": False,
                                             "keep_alive": "30m",
                                             "options": {"temperature": 0.3, "num_predict": num_predict}})
        return {"ok": True, "jawaban": (d.get("response") or "").strip(), "model": model}
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"ok": False, "pesan": f"Model '{model}' belum terunduh."}
        return {"ok": False, "pesan": f"HTTP {e.code}"}
    except Exception as e:
        return {"ok": False, "pesan": f"Gagal: {e}"}


# ---------- DeepSeek ----------
def _pengaturan(kunci, bawaan=""):
    try:
        from studio.models import Pengaturan
        return Pengaturan.ambil(kunci, bawaan)
    except Exception:
        return bawaan


def kunci_deepseek():
    return (getattr(settings, "DEEPSEEK_API_KEY", "") or os.environ.get("DEEPSEEK_API_KEY", "")
            or _pengaturan("deepseek_key", "")).strip()


def model_deepseek():
    return (_pengaturan("deepseek_model", "") or DEEPSEEK_MODEL).strip()


def sumber_kunci():
    if _pengaturan("deepseek_key", ""):
        return "halaman pengaturan"
    if getattr(settings, "DEEPSEEK_API_KEY", ""):
        return "settings"
    if os.environ.get("DEEPSEEK_API_KEY", ""):
        return "variabel lingkungan"
    return ""


def status_deepseek():
    key = kunci_deepseek()
    return {"aktif": bool(key), "model": model_deepseek() if key else "",
            "sumber": sumber_kunci(),
            "pesan": "" if key else "Kunci DeepSeek belum diisi"}


def uji_deepseek():
    key = kunci_deepseek()
    if not key:
        return {"ok": False, "pesan": "Kunci belum diisi."}
    try:
        req = urllib.request.Request("https://api.deepseek.com/models",
                                     headers={"Authorization": f"Bearer {key}"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        return {"ok": True, "pesan": "Kunci valid.",
                "model": [m.get("id") for m in data.get("data", [])]}
    except urllib.error.HTTPError as e:
        return {"ok": False, "pesan": "Kunci ditolak" if e.code in (401, 403) else f"HTTP {e.code}"}
    except Exception as e:
        return {"ok": False, "pesan": f"Gagal menghubungi DeepSeek: {e}"}


def _deepseek(prompt, num_predict=1200):
    key = kunci_deepseek()
    if not key:
        return {"ok": False, "pesan": "DeepSeek belum aktif. Isi kunci di /studio/deepseek/."}
    model = model_deepseek()
    try:
        d = _post(DEEPSEEK_URL, {"model": model, "temperature": 0.3, "max_tokens": num_predict,
                                 "messages": [{"role": "system",
                                               "content": "Anda penyunting akademik dan hukum yang teliti."},
                                              {"role": "user", "content": prompt}]},
                  timeout=300, headers={"Authorization": f"Bearer {key}"})
        return {"ok": True, "jawaban": d["choices"][0]["message"]["content"].strip(), "model": model}
    except urllib.error.HTTPError as e:
        return {"ok": False, "pesan": f"DeepSeek menolak (HTTP {e.code})."}
    except Exception as e:
        return {"ok": False, "pesan": f"Gagal menghubungi DeepSeek: {e}"}


def ai_tanya(prompt, provider="lokal", num_predict=800, pakai_protokol=True):
    if pakai_protokol:
        prompt = f"{PROTOKOL}\n\n=== TUGAS ===\n{prompt}"
    if provider == "deepseek":
        return _deepseek(prompt, num_predict=num_predict)
    return _ollama(prompt, num_predict=num_predict)
