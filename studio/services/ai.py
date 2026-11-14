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
B. [PEMICU] sebut yang aktif: keputusan tak dapat diubah / yakin tinggi bukti rendah / kerugian besar. Jika ada, lanjut analisis lambat.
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


def status_lokal():
    try:
        d = _post(f"{OLLAMA}/api/tags", {}, timeout=5) if False else json.loads(
            urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=4).read())
        return {"aktif": True, "model": [m.get("name", "") for m in d.get("models", [])]}
    except Exception:
        return {"aktif": False, "model": []}


def status_deepseek():
    key = getattr(settings, "DEEPSEEK_API_KEY", "") or os.environ.get("DEEPSEEK_API_KEY", "")
    return {"aktif": bool(key), "model": DEEPSEEK_MODEL if key else "",
            "pesan": "" if key else "DEEPSEEK_API_KEY belum diset"}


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


def _deepseek(prompt, num_predict=1200):
    s = status_deepseek()
    if not s["aktif"]:
        return {"ok": False, "pesan": "DeepSeek belum aktif. Set DEEPSEEK_API_KEY."}
    try:
        d = _post(DEEPSEEK_URL, {"model": DEEPSEEK_MODEL, "temperature": 0.3, "max_tokens": num_predict,
                                 "messages": [{"role": "system", "content": "Anda penyunting akademik dan hukum yang teliti."},
                                              {"role": "user", "content": prompt}]},
                  timeout=180, headers={"Authorization": f"Bearer {s and getattr(settings,'DEEPSEEK_API_KEY','') or os.environ.get('DEEPSEEK_API_KEY','')}"})
        return {"ok": True, "jawaban": d["choices"][0]["message"]["content"].strip(), "model": DEEPSEEK_MODEL}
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
