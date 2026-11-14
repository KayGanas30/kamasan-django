"""Sitasi otomatis: metadata DOI dari Crossref + format APA."""
import json
import re
import urllib.parse
import urllib.request

UA = "Kamasan/1.0 (mailto:admin@kamasan.local)"


def ambil_doi(doi):
    doi = (doi or "").strip()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi, flags=re.I)
    if not doi:
        return {"ok": False, "pesan": "DOI kosong."}
    url = "https://api.crossref.org/works/" + urllib.parse.quote(doi)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))["message"]
    except Exception as e:
        return {"ok": False, "pesan": f"Gagal mengambil DOI: {e}"}

    penulis = []
    for a in data.get("author", [])[:20]:
        fam = (a.get("family") or "").strip()
        giv = (a.get("given") or "").strip()
        if fam:
            inisial = " ".join(f"{x[0]}." for x in giv.split() if x)
            penulis.append(f"{fam}, {inisial}".strip().rstrip(","))
    tahun = ""
    for k in ("published-print", "published-online", "issued", "created"):
        bagian = data.get(k, {}).get("date-parts")
        if bagian and bagian[0] and bagian[0][0]:
            tahun = str(bagian[0][0]); break
    return {"ok": True, "data": {
        "doi": data.get("DOI", doi), "penulis": "; ".join(penulis),
        "tahun": tahun, "judul": (data.get("title") or [""])[0],
        "wadah": (data.get("container-title") or [""])[0],
        "volume": data.get("volume", ""), "nomor": data.get("issue", ""),
        "halaman": data.get("page", ""), "url": data.get("URL", "")}}


def ganti_penanda(teks, rujukan, gaya="kurung"):
    """Ganti [CITATION] berurutan dengan sitasi. Sisa penanda dibiarkan."""
    hasil = teks or ""
    for r in rujukan:
        if "[CITATION]" not in hasil:
            break
        ganti = f"[{r.sitasi_singkat()}]" if gaya == "kurung" else f"[{r.id}]"
        hasil = hasil.replace("[CITATION]", ganti, 1)
    return hasil


def ke_bibtex(rujukan):
    kunci = (rujukan.penulis.split(",")[0].strip().lower().replace(" ", "") or "rujukan") + str(rujukan.tahun or "")
    return ("@article{" + kunci + ",\n  author = {" + rujukan.penulis + "},\n  year = {" + rujukan.tahun +
            "},\n  title = {" + rujukan.judul + "},\n  journal = {" + rujukan.wadah + "},\n  doi = {" +
            (rujukan.doi or "") + "}\n}\n")
