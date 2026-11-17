"""Terjemahan naskah jurnal: aturan gaya akademik + glosarium istilah hukum."""
from . import ai

BAHASA = {
    "zh": {"label": "中文 (简体)", "gaya": "Simplified Chinese academic legal prose (学术论文体)",
           "catatan": "Gunakan 书面语, hindari 口语. Nama orang/lembaga Indonesia ditulis dalam aksara Latin."},
    "ja": {"label": "日本語", "gaya": "Japanese academic legal prose (学術論文調, である調)",
           "catatan": "Gunakan 漢字 + ひらがな campuran akademik; istilah hukum Indonesia dalam romaji + kurung."},
    "ko": {"label": "한국어", "gaya": "Korean academic legal prose (학술 논문체, 합쇼체)",
           "catatan": "Gunakan 문어체; nama Indonesia dalam huruf Latin; istilah asing dalam kurung."},
}

# Istilah kunci: Indonesia -> zh / ja / ko
GLOSARIUM = {
    "hukum adat": ("习惯法", "慣習法", "관습법"),
    "tanah ulayat": ("祖传土地", "慣習地", "관습지"),
    "masyarakat adat": ("原住民社群", "先住民共同体", "원주민 공동체"),
    "hak ulayat": ("祖传权利", "慣習的権利", "관습적 권리"),
    "putusan": ("判决", "判決", "판결"),
    "pengadilan": ("法院", "裁判所", "법원"),
    "perkara": ("案件", "事件", "사건"),
    "penggugat": ("原告", "原告", "원고"),
    "tergugat": ("被告", "被告", "피고"),
    "bukti": ("证据", "証拠", "증거"),
    "saksi": ("证人", "証人", "증인"),
    "undang-undang": ("法律", "法律", "법률"),
    "peraturan daerah": ("地方条例", "地方条例", "지방 조례"),
    "izin tambang": ("采矿许可", "鉱業許可", "광업 허가"),
    "kebijakan": ("政策", "政策", "정책"),
    "pemerintah": ("政府", "政府", "정부"),
    "negara": ("国家", "国家", "국가"),
    "kepastian hukum": ("法律确定性", "法的安定性", "법적 안정성"),
    "keadilan": ("正义", "正義", "정의"),
    "hak asasi manusia": ("人权", "人権", "인권"),
    "lingkungan hidup": ("环境", "環境", "환경"),
    "pembangunan": ("发展", "開発", "개발"),
    "penelitian": ("研究", "研究", "연구"),
    "metode": ("方法", "方法", "방법"),
    "data": ("数据", "データ", "데이터"),
    "hasil": ("结果", "結果", "결과"),
    "pembahasan": ("讨论", "考察", "논의"),
    "kesimpulan": ("结论", "結論", "결론"),
    "daftar pustaka": ("参考文献", "参考文献", "참고문헌"),
    "kata kunci": ("关键词", "キーワード", "키워드"),
    "abstrak": ("摘要", "要旨", "초록"),
    "sengketa": ("纠纷", "紛争", "분쟁"),
    "musyawarah": ("协商", "協議", "협의"),
    "persetujuan": ("同意", "同意", "동의"),
    "ganti rugi": ("赔偿", "補償", "보상"),
    "korupsi": ("腐败", "汚職", "부패"),
    "tata kelola": ("治理", "ガバナンス", "거버넌스"),
}


def glosarium_untuk(lang):
    idx = {"zh": 0, "ja": 1, "ko": 2}.get(lang)
    if idx is None:
        return {}
    return {k: v[idx] for k, v in GLOSARIUM.items()}


def prompt_jurnal(lang, teks, judul=""):
    b = BAHASA.get(lang)
    if not b:
        return None
    g = glosarium_untuk(lang)
    daftar = "\n".join(f"- {k} -> {v}" for k, v in list(g.items())[:40])
    return (
        f"Terjemahkan naskah jurnal hukum berikut ke {b['label']}.\n"
        f"GAYA: {b['gaya']}.\n{b['catatan']}\n"
        "ATURAN WAJIB:\n"
        "1) Pertahankan makna akademik; jangan menambah atau mengurangi argumen.\n"
        "2) Jangan terjemahkan penanda [CITATION], [NEED EVIDENCE], [SPECULATIVE]; biarkan apa adanya.\n"
        "3) Pertahankan angka, tahun, nomor pasal, dan nomor putusan.\n"
        "4) Gunakan glosarium berikut secara konsisten; bila istilah tidak ada, beri istilah asli dalam kurung pada kemunculan pertama.\n"
        f"5) Pertahankan struktur paragraf dan judul bagian.\n"
        "6) Hasilkan hanya terjemahan, tanpa komentar.\n\n"
        f"GLOSARIUM:\n{daftar}\n\n"
        f"JUDUL: {judul or '-'}\n\nTEKS:\n{teks}"
    )


def terjemahkan(teks, lang, provider="lokal", judul=""):
    if lang not in BAHASA:
        return {"ok": False, "pesan": "Bahasa belum didukung."}
    prompt = prompt_jurnal(lang, teks, judul)
    if not prompt:
        return {"ok": False, "pesan": "Prompt gagal disusun."}
    hasil = ai.ai_tanya(prompt, provider=provider, num_predict=max(600, len(teks.split()) * 3),
                        pakai_protokol=False)
    if hasil.get("ok") and not hasil.get("jawaban", "").strip():
        return {"ok": False, "pesan": "Model mengembalikan teks kosong."}
    return hasil

