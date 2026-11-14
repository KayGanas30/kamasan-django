from docx import Document
from docx.shared import Pt


def ke_markdown(judul, konsep, relasi):
    baris = [f"# Analisis: {judul}", "", "## Konsep Utama", ""]
    baris += [f"- **{k['konsep']}** — {k['skor']}" for k in konsep]
    baris += ["", "## Relasi (PMI)", ""]
    baris += [f"- {r['kata_a']} <-> {r['kata_b']} (f={r['frekuensi']}, PMI={r['pmi']})" for r in relasi]
    return "\n".join(baris)


def ke_html(judul, konsep, relasi):
    li_k = "".join(f"<li><b>{k['konsep']}</b> — {k['skor']}</li>" for k in konsep)
    li_r = "".join(f"<li>{r['kata_a']} <-> {r['kata_b']} (f={r['frekuensi']}, PMI={r['pmi']})</li>" for r in relasi)
    return (f"<!doctype html><meta charset='utf-8'><title>{judul}</title>"
            f"<h1>Analisis: {judul}</h1><h2>Konsep</h2><ul>{li_k}</ul><h2>Relasi</h2><ul>{li_r}</ul>")


def ke_docx(judul, konsep, relasi):
    doc = Document()
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(12)
    doc.add_heading(f"Analisis: {judul}", level=1)
    doc.add_heading("Konsep Utama", level=2)
    for k in konsep:
        doc.add_paragraph(f"{k['konsep']} — {k['skor']}", style="List Bullet")
    doc.add_heading("Relasi (PMI)", level=2)
    for r in relasi:
        doc.add_paragraph(f"{r['kata_a']} <-> {r['kata_b']} (f={r['frekuensi']}, PMI={r['pmi']})", style="List Bullet")
    return doc
