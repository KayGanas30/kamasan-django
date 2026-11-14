"""Manuskrip: bagian, profil jurnal, prompt, ekspor DOCX/PDF/XLSX, kepatuhan."""
import csv
import io

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from openpyxl import Workbook

BAGIAN = [("Abstract", 200), ("Introduction", 450), ("Methods", 400), ("Results", 450),
          ("Discussion", 500), ("Conclusion", 200), ("Novelty & Policy Implications", 350)]

LANGS = {
    "en": {"label": "English", "docx": "Times New Roman", "pdf": "Times-Roman"},
    "id": {"label": "Bahasa Indonesia", "docx": "Times New Roman", "pdf": "Times-Roman"},
    "zh": {"label": "中文", "docx": "SimSun", "pdf": "STSong-Light"},
    "ja": {"label": "日本語", "docx": "Yu Mincho", "pdf": "HeiseiMin-W3"},
    "ar": {"label": "العربية", "docx": "Arial", "pdf": "Helvetica"},
    "fr": {"label": "Français", "docx": "Times New Roman", "pdf": "Times-Roman"},
    "es": {"label": "Español", "docx": "Times New Roman", "pdf": "Times-Roman"},
    "ko": {"label": "한국어", "docx": "Malgun Gothic", "pdf": "HYSMyeongJo-Medium"},
}

PROFIL = {
    "fh": {"nama": "FH Uncen — patokan 4 sampel", "font": "Times New Roman", "ukuran_badan": 11,
           "spasi": 1.15, "ukuran_judul": 14, "ukuran_heading": 12, "font_abstrak": "Times New Roman",
           "ukuran_abstrak": 10, "abstrak_miring": False, "abstrak_maks": 250, "kata_kunci": (3, 5),
           "judul_maks": 20, "halaman": None, "bahasa": "Indonesia / Inggris", "sitasi": "APA 7",
           "bagian": ["ABSTRAK", "PENDAHULUAN", "METODE", "HASIL DAN PEMBAHASAN", "KESIMPULAN", "DAFTAR PUSTAKA"]},
    "ijmmu": {"nama": "IJMMU — International Journal of Multicultural and Multireligious Understanding",
              "font": "Times New Roman", "ukuran_badan": 11, "spasi": 1.15, "ukuran_judul": 14,
              "ukuran_heading": 12, "font_abstrak": "Times New Roman", "ukuran_abstrak": 11,
              "abstrak_miring": False, "abstrak_maks": 300, "kata_kunci": (4, 7), "judul_maks": 20,
              "halaman": None, "bahasa": "Inggris akademik", "sitasi": "APA 7 + DOI/URL",
              "bagian": ["Abstract", "Keywords", "Introduction", "Literature Review", "Methodology",
                         "Results", "Discussion", "Conclusion", "References"],
              "catatan": "Wajib asli, belum terbit, tidak dalam proses di jurnal lain (iThenticate/Turnitin). Double-blind."},
    "pena": {"nama": "Pena Justisia — Media Komunikasi dan Kajian Hukum", "font": "Book Antiqua",
             "ukuran_badan": 12, "spasi": 1.25, "ukuran_judul": 14, "ukuran_heading": 12,
             "font_abstrak": "Trebuchet MS", "ukuran_abstrak": 10, "abstrak_miring": True,
             "abstrak_maks": 150, "kata_kunci": (3, 5), "judul_maks": 15, "halaman": (10, 15),
             "bahasa": "Indonesia atau Inggris", "sitasi": "Footnote (catatan kaki)",
             "bagian": ["ABSTRAK", "PENDAHULUAN", "METODE", "HASIL DAN PEMBAHASAN", "KESIMPULAN", "DAFTAR PUSTAKA"],
             "catatan": "Abstrak berbahasa Inggris, Trebuchet MS 10 pt miring, maks 150 kata. Sitasi footnote. Templat resmi bisa berubah sejak 2022."},
}

ATURAN = ("You are an academic editor for a Scopus Q1/Q2 law journal. Formal academic English, third person, "
          "hedged claims. Never invent citations, statutes, or case numbers: use [CITATION]. Mark unsupported "
          "claims with [NEED EVIDENCE]. Follow IMRaD. Define local terms at first use.")


def prompt_bagian(judul, target, bahan, nama, panjang):
    return (f"{ATURAN}\nTARGET JOURNAL: {target or 'Q1/Q2 law journal'}\nTITLE: {judul}\n"
            f"SOURCE MATERIAL:\n{(bahan or '')[:6000]}\n\nTASK: write section '{nama}' "
            f"of about {panjang} words. Do not add other sections.")


def _siapkan_doc(doc, p, font):
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21.0), Cm(29.7)
        s.top_margin = s.bottom_margin = Cm(2.5)
        s.left_margin, s.right_margin = Cm(2.54), Cm(2.44)
    n = doc.styles["Normal"]
    n.font.name = font
    n.font.size = Pt(p["ukuran_badan"])
    n.element.rPr.rFonts.set(qn("w:eastAsia"), font)
    n.paragraph_format.line_spacing = p["spasi"]
    n.paragraph_format.space_after = Pt(6)
    n.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY


def docx_bytes(judul_teks, target, sections, lang="en", profil="fh"):
    p = PROFIL.get(profil, PROFIL["fh"])
    font = p["font"] if lang in ("en", "id") else LANGS.get(lang, LANGS["en"])["docx"]
    doc = Document(); _siapkan_doc(doc, p, font)
    par = doc.add_paragraph(); par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = par.add_run(judul_teks); r.bold = True; r.font.size = Pt(p["ukuran_judul"]); r.font.name = font
    t = doc.add_paragraph(f"Target journal: {target or '—'}"); t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for nama, _ in BAGIAN:
        teks = (sections.get(nama) or "").strip()
        if not teks:
            continue
        h = doc.add_paragraph(); hr = h.add_run(nama.upper())
        hr.bold = True; hr.font.size = Pt(p["ukuran_heading"]); hr.font.name = font
        for isi in [x.strip() for x in teks.split("\n") if x.strip()]:
            doc.add_paragraph(isi)
    buf = io.BytesIO(); doc.save(buf); return buf.getvalue()


def pdf_bytes(judul_teks, target, sections, lang="en"):
    import html as H
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    font = LANGS.get(lang, LANGS["en"])["pdf"]
    try:
        pdfmetrics.registerFont(UnicodeCIDFont(font))
    except Exception:
        font = "Helvetica"
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=2.5 * cm, bottomMargin=2.5 * cm,
                            leftMargin=3 * cm, rightMargin=3 * cm, title=judul_teks)
    st_j = ParagraphStyle("J", fontName=font, fontSize=15, leading=22, spaceAfter=8)
    st_h = ParagraphStyle("H", fontName=font, fontSize=12, leading=18, spaceBefore=10)
    st_i = ParagraphStyle("I", fontName=font, fontSize=11, leading=18, spaceAfter=6)
    cerita = [Paragraph(H.escape(judul_teks), st_j), Spacer(1, 8)]
    for nama, _ in BAGIAN:
        teks = (sections.get(nama) or "").strip()
        if not teks:
            continue
        cerita.append(Paragraph(H.escape(nama.upper()), st_h))
        for isi in [x.strip() for x in teks.split("\n") if x.strip()]:
            cerita.append(Paragraph(H.escape(isi), st_i))
    doc.build(cerita); return buf.getvalue()


def xlsx_bytes(csv_text):
    rows = list(csv.reader(io.StringIO(csv_text or "")))
    if not rows:
        return None
    wb = Workbook(); ws = wb.active; ws.title = "Data"
    for r in rows:
        ws.append(r)
    ws2 = wb.create_sheet("Statistik")
    ws2.append(["Kolom", "N", "Mean", "Median", "Std", "Min", "Max"])
    header = rows[0]
    for ci, nama in enumerate(header, start=1):
        nilai = []
        for r in rows[1:]:
            if ci - 1 < len(r):
                try:
                    nilai.append(float(str(r[ci - 1]).replace(",", ".")))
                except ValueError:
                    pass
        if not nilai:
            continue
        kol = ws.cell(row=1, column=ci).column_letter
        n = len(nilai) + 1
        ws2.append([nama, f"=COUNT({kol}2:{kol}{n})", f"=AVERAGE({kol}2:{kol}{n})",
                    f"=MEDIAN({kol}2:{kol}{n})", f"=STDEV({kol}2:{kol}{n})",
                    f"=MIN({kol}2:{kol}{n})", f"=MAX({kol}2:{kol}{n})"])
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()


def periksa_kepatuhan(judul, abstrak, kata_kunci, total_kata, kode):
    p = PROFIL.get(kode, PROFIL["fh"])
    butir = []

    def tambah(nama, lulus, pesan):
        butir.append({"nama": nama, "lulus": bool(lulus), "pesan": pesan})

    nj = len((judul or "").split())
    tambah("Panjang judul", nj <= p["judul_maks"], f"{nj} kata (maks {p['judul_maks']})")
    na = len((abstrak or "").split())
    tambah("Panjang abstrak", 0 < na <= p["abstrak_maks"], f"{na} kata (maks {p['abstrak_maks']})")
    kk = [k for k in __import__("re").split(r"[;,]", kata_kunci or "") if k.strip()]
    low, high = p["kata_kunci"]
    tambah("Jumlah kata kunci", low <= len(kk) <= high, f"{len(kk)} kata kunci ({low}–{high})")
    if p.get("halaman"):
        hal = total_kata / 350
        tambah("Perkiraan halaman", p["halaman"][0] <= hal <= p["halaman"][1],
               f"± {hal:.1f} (target {p['halaman'][0]}–{p['halaman'][1]})")
    lulus = sum(1 for b in butir if b["lulus"])
    return {"profil": p["nama"], "butir": butir, "lulus": lulus, "total": len(butir),
            "persen": round(lulus / len(butir) * 100, 1)}
