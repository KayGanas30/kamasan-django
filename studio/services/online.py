"""Mode Online: cari DuckDuckGo, baca halaman, serahkan ke AI."""
import html
import re
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
HASIL = re.compile(r'<a[^>]+class="result__a"[^>]+href="(?P<url>[^"]+)"[^>]*>(?P<judul>.*?)</a>.*?class="result__snippet"[^>]*>(?P<ringkas>.*?)</a>', re.S)


def _bersih(t):
    t = re.sub(r"<[^>]+>", " ", t or "")
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def cari(q, batas=5):
    req = urllib.request.Request("https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(q),
                                 headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        page = r.read().decode("utf-8", "replace")
    hasil = []
    for m in HASIL.finditer(page):
        link = m.group("url")
        if link.startswith("//duckduckgo.com/l/?uddg="):
            link = urllib.parse.unquote(link.split("uddg=")[1].split("&")[0])
        hasil.append({"judul": _bersih(m.group("judul")), "url": link, "ringkas": _bersih(m.group("ringkas"))[:300]})
        if len(hasil) >= batas:
            break
    return hasil


def baca(url, batas=4000):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read(400_000).decode("utf-8", "replace")
    raw = re.sub(r"(?is)<(script|style|nav|footer|header).*?</\1>", " ", raw)
    return _bersih(raw)[:batas]


def riset(pertanyaan, batas=5):
    try:
        hasil = cari(pertanyaan, batas)
    except Exception as e:
        return {"ok": False, "pesan": f"Gagal mencari: {e}", "hasil": []}
    if not hasil:
        return {"ok": False, "pesan": "Tidak ada hasil. Periksa koneksi internet.", "hasil": []}
    halaman = []
    for h in hasil[:2]:
        try:
            halaman.append(baca(h["url"]))
        except Exception:
            continue
    sumber = "\n".join(f"[{i+1}] {h['judul']} — {h['url']}\n{h['ringkas']}" for i, h in enumerate(hasil))
    isi = "\n\n".join(f"--- KUTIPAN {i+1} ---\n{t}" for i, t in enumerate(halaman))
    prompt = (f"Pertanyaan: {pertanyaan}\n\nHASIL PENCARIAN:\n{sumber}\n\nISI HALAMAN:\n{isi}\n\n"
              "Jawab berdasarkan bukti di atas; sebut nomor sumber [1],[2]. Bila tidak didukung, tulis 'tidak ada bukti'. Jangan mengarang URL.")
    return {"ok": True, "hasil": hasil, "halaman": halaman, "prompt": prompt}
