# Sumber Kamus Bahasa Biak

Diunduh pada 17 Desember 2026 dari situs resmi/lembaga publik.

## 1. Suparno (1977) — Kamus Bahasa Biak–Indonesia

- **Sumber resmi:** Repositori Institusi Kementerian Pendidikan Dasar dan Menengah (Kemendikdasmen), rekaman `23732`
- **Halaman rekaman:** https://repositori.kemendikdasmen.go.id/23732/
- **Berkas:** https://repositori.kemendikdasmen.go.id/23732/1/KAMUS%20BAHASA%20BIAK-INDONESIA.PDF
- **Berkas lokal:** `data/sources/Suparno_1977_Kamus_Biak.pdf` (30.467.838 byte, 89 halaman)
- **Kutipan metadata:** Suparno, Suparno (1977) *Kamus Bahasa Biak - Indonesia*. Pusat Pembinaan dan Pengembangan Bahasa Departemen Pendidikan dan Kebudayaan, Jakarta.
- **Ekstraksi:** PDF hasil pindai dengan lapisan OCR; diekstrak per kolom memakai `scripts/import_kamus_suparno.py`. Sebagian karakter OCR dapat keliru; seluruh entri berstatus `belum` tervalidasi.
- **Hasil:** 1.257 entri diekstrak; 1.239 entri baru digabung ke `data/kamus_biak.json` (18 duplikat dilewati), `sumber="suparno-1977"`.
- **Artefak:** `data/kamus_biak_suparno.json`

## 2. Oxford Biak Database — Toolbox Dictionary

- **Sumber resmi:** https://biak.clp.ox.ac.uk/ (proyek University of Oxford, Universitas Cenderawasih, Universitas Papua)
- **Berkas:** https://biak.clp.ox.ac.uk/Dictionary.txt
- **Berkas lokal:** `data/sources/Oxford_Biak_Dictionary.txt` (83.666 byte, format Toolbox/MDF)
- **Isi:** lema Biak (`\lx`) dengan padanan bahasa Inggris (`\ge`/`\de`) dan kelas kata (`\ps`); tidak memuat padanan bahasa Indonesia, sehingga padanan Inggris disimpan di `arti_en` dan `arti_id` dibiarkan kosong (tidak dikarang).
- **Hasil:** 1.449 lema unik diekstrak; 1.139 entri baru digabung ke `data/kamus_biak.json` (310 duplikat dengan seed/Suparno dilewati), `sumber="oxford"`.
- **Artefak:** `data/kamus_biak_oxford.json`

## 3. Talking Dictionary Biak — dicek, tidak diunduh

- **URL:** https://talkingdictionary.swarthmore.edu/biak/
- **Hasil pemeriksaan:** 342 entri, 336 berkas audio MP3, 0 gambar. Tidak tersedia berkas daftar kata/ekspor massal (hanya halaman HTML dan MP3).
- Halaman menyatakan *“All rights reserved. Do not distribute or reproduce without permission.”* Maka tidak ada entri/audio yang disalin ke kamus.

## Ringkasan penggabungan

Setelah impor kedua sumber, `data/kamus_biak.json` berisi **2.430 entri**:

| Sumber | Jumlah |
|---|---:|
| `seed-kejadian` | 52 |
| `suparno-1977` | 1.239 |
| `oxford` | 1.139 |
| **Total** | **2.430** |

Semua entri baru berstatus `status_validasi="belum"` dan perlu validasi penutur asli.
