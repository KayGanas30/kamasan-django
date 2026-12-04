# MATA KAMASAN (aplikasi `mata_kamasan`)

**Kecerdasan AI lokal** yang di-hosting dengan dokumen konstitusi FH Uncen. Bukan aplikasi
formulir: pengguna bertanya, model bahasa lokal menjawab dengan berpijak pada berkas di
folder `data/`, lalu menyebut berkas mana yang dipakai.

Akses: **`/mata/`** (tautan "MATA KAMASAN" di bilah atas Studio).

## Cara kerja

```
pertanyaan + memori kerja pengguna
   ↓  persona.cari()      potong dokumen per judul; skor kata kunci (IDF) + embedding lokal
   ↓  persona.susun_prompt()  identitas + aturan mutu + MEMORI KERJA + konteks + riwayat
   ↓  ai._ollama() / ai.ai_tanya()   model lokal (Ollama) atau DeepSeek
jawaban + daftar "Rujukan konstitusi"
```

- **Persona**: isi `data/SYSTEM_PROMPT_MATA_KAMASAN.txt` apa adanya (4 tugas utama, gaya bahasa)
  ditambah aturan mutu: jawab hanya dari konteks, jangan mengarang sitasi/DOI/nomor kontrak/nomor
  etik, kolom kosong tetap `[...]`.
- **Konteks**: 10 berkas di `data/` dipotong mengikuti judul Markdown (bukan potongan buta).
  Pencariannya **hibrida**: 45% skor kata kunci (IDF + bobot judul) dan 55% kemiripan
  embedding. Bila model embedding belum ada, otomatis turun ke kata kunci saja.
- **Embedding lokal**: memakai model Ollama `nomic-embed-text` (sudah terpasang di mesin ini).
  Vektor 34 potongan dokumen di-cache ke disk, jadi proses pertama perlu ±35 detik dan
  berikutnya ±0,4 detik - termasuk setelah server di-restart.
- **Memori kerja** (`memori.py`): judul naskah, jurnal target, bidang, tahap, catatan tetap,
  plus 5 giliran percakapan terakhir. Disimpan di tabel `studio_pengaturan` per pengguna,
  jadi tetap ada walau browser ditutup - tanpa model atau migrasi baru.
- **Transparansi**: setiap jawaban menyertakan berkas rujukan; halaman menampilkan model mana
  yang menjawab.

## Mesin

| Jalur | Syarat | Catatan |
|:--|:--|:--|
| Lokal (Ollama) | `ollama serve` + model terpasang | Data tidak keluar dari laptop |
| DeepSeek | kunci di `/studio/deepseek/` | Opsional, untuk jawaban lebih panjang |

Model lokal dipilih otomatis (qwen2.5:3b diutamakan karena paling cepat di CPU), dan pengguna
bisa memilih model lain dari daftar di halaman. Contoh: `qwen2.5:3b` menjawab 120 token dalam
±115 detik di mesin ini; `qwen2.5:7b` lebih baik mutunya tetapi jauh lebih lambat.

## Struktur

```
mata_kamasan/
  persona.py     korpus, pencarian hibrida, prompt, pemanggilan AI, status
  embedding.py   embedding lokal Ollama + cache disk + kosinus
  memori.py      memori kerja lintas sesi (studio_pengaturan)
  views.py       halaman percakapan + form memori
  urls.py        /mata/, /mata/tanya/, /mata/memori/, /mata/reset/, /mata/berkas/<nama>/, /mata/status/
  tests.py       34 tes (persona, embedding, memori, halaman; AI ditiru dengan mock)
  data/          10 berkas konstitusi - ubah berkasnya, AI langsung memakai versi baru
  templates/mata_kamasan/{index,berkas}.html
```

**Tidak ada model/migrasi baru.** Percakapan disimpan di sesi peramban; `db.sqlite3` tidak
berubah kecuali Anda menekan "Masukkan juga ke indeks AI Studio" (opsional, menulis ke tabel
`studio_ai_berkas`/`studio_ai_potongan` yang sudah ada).

## Menjalankan

```powershell
# 1. mesin AI lokal
ollama serve

# 2. aplikasi
.venv-django\Scripts\python.exe manage.py runserver 127.0.0.1:8001
```

Masuk lewat `/masuk/`, klik **MATA KAMASAN**.

## Tes

```powershell
.venv-django\Scripts\python.exe manage.py test mata_kamasan
```

## Batasan yang perlu diketahui

1. Pencarian sudah hibrida, tetapi embedding model kecil tetap bisa salah peringkat untuk
   pertanyaan yang sangat samar. Tambah/perkaya berkas di `data/` bila ada celah.
2. Model 3B menjawab ringkas dan kadang melenceng; bila butuh mutu, pilih `qwen2.5:7b` atau
   DeepSeek.
3. Latensi di CPU bisa 1-3 menit per jawaban. Ini batas perangkat, bukan bug.
4. Memori hanya untuk pengguna yang sedang login (`studio_pengaturan` per akun).
