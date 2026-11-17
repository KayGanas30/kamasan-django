# Memakai PostgreSQL untuk Kamasan

SQLite adalah bawaan dan cocok untuk satu laptop. PostgreSQL dipakai bila aplikasi melayani banyak dosen sekaligus.

## 1. Pasang PostgreSQL
- Unduh dari https://www.postgresql.org/download/windows/ (versi 16/17), tentukan sandi `postgres`.
- Cara cepat dengan Docker:

```powershell
docker run -d --name kamasan-pg -e POSTGRES_PASSWORD=rahasia -e POSTGRES_DB=kamasan -p 5432:5432 postgres:16
```

## 2. Buat pengguna dan basis data

```sql
CREATE USER kamasan WITH PASSWORD 'rahasia-kuat';
CREATE DATABASE kamasan OWNER kamasan;
```

## 3. Jalankan aplikasi dengan PostgreSQL

```powershell
.venv-django\Scripts\python.exe -m pip install -r requirements_postgres.txt

$env:KAMASAN_DB_ENGINE="postgres"
$env:KAMASAN_DB_NAME="kamasan"
$env:KAMASAN_DB_USER="kamasan"
$env:KAMASAN_DB_PASSWORD="rahasia-kuat"
$env:KAMASAN_DB_HOST="127.0.0.1"
$env:KAMASAN_DB_PORT="5432"

.venv-django\Scripts\python.exe manage.py migrate
.venv-django\Scripts\python.exe manage.py createsuperuser
.venv-django\Scripts\python.exe manage.py runserver 0.0.0.0:8001
```

Tanpa variabel itu, aplikasi tetap memakai SQLite.

## 4. Pindahkan data dari SQLite

```powershell
# dari instalasi SQLite
.venv-django\Scripts\python.exe manage.py dumpdata --natural-foreign --natural-primary --exclude contenttypes --exclude auth.permission --indent 2 > data-lama.json

# setelah beralih ke PostgreSQL dan migrate
.venv-django\Scripts\python.exe manage.py loaddata data-lama.json
```

## 5. Backup
- SQLite: menu `/studio/backup/` (zip otomatis harian).
- PostgreSQL: menu yang sama memakai `pg_dump` (berkas `.sql`). Pemulihan manual:

```powershell
psql -U kamasan -d kamasan -f backups\backup-YYYYMMDD-HHMMSS.sql
```

## 6. Catatan
- Sandi hanya di variabel lingkungan, jangan di kode/git.
- Di server, dengarkan `0.0.0.0`; di laptop tetap `127.0.0.1`.
- Nama tabel lama dipertahankan agar data lama tetap terbaca.
- Uji dengan 10–20 pengguna bersamaan sebelum dipakai lebih luas.

