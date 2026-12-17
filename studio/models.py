from django.db import models
from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType


class UserProfile(models.Model):
    ROLE_CHOICES = [
        ("penulis", "Penulis / Editor Naskah"),
        ("analis", "Analis Riset / Hukum"),
        ("pengelola_jurnal", "Pengelola Jurnal / Pustaka"),
        ("reviewer", "Reviewer / Pembaca"),
    ]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="kamasan_profile")
    role = models.CharField(max_length=30, choices=ROLE_CHOICES, default="penulis")
    must_change_password = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"


class DataAccess(models.Model):
    VIEW = "view"
    EDIT = "edit"
    PERMISSION_CHOICES = [(VIEW, "Lihat"), (EDIT, "Ubah")]

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.CharField(max_length=64)
    content_object = GenericForeignKey("content_type", "object_id")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name="akses_data")
    permission = models.CharField(max_length=10, choices=PERMISSION_CHOICES, default=VIEW)
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, blank=True, related_name="pemberian_akses_data")
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("content_type", "object_id", "user"),
                                    name="unik_akses_data_pengguna"),
        ]


class StudioRiwayat(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="studio_riwayat")
    judul = models.CharField(max_length=255)
    jumlah_kalimat = models.IntegerField(default=0)
    jumlah_kata = models.IntegerField(default=0)
    konsep = models.TextField(default="[]")
    relasi = models.TextField(default="[]")
    dibuat = models.CharField(max_length=50, blank=True)

    class Meta:
        db_table = "studio_riwayat"


class JurnalNaskah(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="jurnal_naskah")
    judul = models.CharField(max_length=255)
    abstrak = models.TextField(blank=True)
    isi = models.TextField(blank=True)
    skor = models.FloatField(default=0)
    dibuat = models.CharField(max_length=50, blank=True)

    class Meta:
        db_table = "jurnal_naskah"


class JurnalProfil(models.Model):
    nama = models.CharField(max_length=150)
    scope = models.CharField(max_length=255, blank=True)
    kuartil = models.CharField(max_length=20, blank=True)
    apc = models.CharField(max_length=50, blank=True)
    minggu = models.CharField(max_length=20, blank=True)
    url = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "jurnal_profil"


class PolRegulasi(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="pol_regulasi")
    jenis = models.CharField(max_length=20)
    nomor = models.CharField(max_length=50, blank=True)
    tahun = models.CharField(max_length=10, blank=True)
    judul = models.CharField(max_length=255)
    ringkasan = models.TextField(blank=True)
    status = models.CharField(max_length=30, blank=True)

    class Meta:
        db_table = "pol_regulasi"


class AdatIstilah(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="adat_istilah")
    istilah = models.CharField(max_length=100)
    makna = models.CharField(max_length=255, blank=True)
    kategori = models.CharField(max_length=50, blank=True)

    class Meta:
        db_table = "adat_istilah"


class SidPerkara(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="sid_perkara")
    nomor = models.CharField(max_length=100, blank=True)
    judul = models.CharField(max_length=255)
    pokok = models.TextField(blank=True)
    pasal = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = "sid_perkara"


class SidArgumen(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="sid_argumen")
    perkara_id = models.IntegerField()
    pihak = models.CharField(max_length=30)
    jenis = models.CharField(max_length=30)
    isi = models.TextField()
    bobot = models.IntegerField(default=3)

    class Meta:
        db_table = "sid_argumen"


class SidPreseden(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="sid_preseden")
    nomor = models.CharField(max_length=100, blank=True)
    judul = models.CharField(max_length=255)
    tahun = models.CharField(max_length=10, blank=True)
    ringkasan = models.TextField(blank=True)
    amar = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "sid_preseden"


class Manuskrip(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="manuskrip")
    judul = models.CharField(max_length=255)
    target = models.CharField(max_length=150, blank=True)
    bahan = models.TextField(blank=True)
    data_csv = models.TextField(blank=True)
    kata_kunci = models.CharField(max_length=255, blank=True)
    profil = models.CharField(max_length=10, default="fh")
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


class ManuskripBagian(models.Model):
    manuskrip = models.ForeignKey(Manuskrip, on_delete=models.CASCADE, related_name="bagian")
    nama = models.CharField(max_length=60)
    isi = models.TextField(blank=True)
    diperbarui = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("manuskrip", "nama")


class ManuskripTerjemahan(models.Model):
    manuskrip = models.ForeignKey(Manuskrip, on_delete=models.CASCADE, related_name="terjemahan")
    lang = models.CharField(max_length=5)
    nama = models.CharField(max_length=60)
    isi = models.TextField(blank=True)
    diperbarui = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("manuskrip", "lang", "nama")

class PolPeristiwa(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="pol_peristiwa")
    tanggal = models.CharField(max_length=20)
    isu = models.CharField(max_length=255)
    aktor = models.CharField(max_length=150, blank=True)
    jenis = models.CharField(max_length=30, blank=True)
    dampak = models.TextField(blank=True)

    class Meta:
        db_table = "pol_peristiwa"


class AdatDampak(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="adat_dampak")
    kebijakan = models.TextField()
    wilayah = models.CharField(max_length=150, blank=True)
    skor = models.FloatField(default=0)
    rincian = models.TextField(blank=True)

    class Meta:
        db_table = "adat_dampak"


class AdatFpic(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="adat_fpic")
    proyek = models.CharField(max_length=255)
    wilayah = models.CharField(max_length=150, blank=True)
    langkah = models.TextField(default="{}")

    class Meta:
        db_table = "adat_fpic"


class AIBerkas(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="ai_berkas")
    path = models.CharField(max_length=500)
    judul = models.CharField(max_length=255)
    ekstensi = models.CharField(max_length=10, blank=True)
    ukuran = models.BigIntegerField(default=0)
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "studio_ai_berkas"
        constraints = [
            models.UniqueConstraint(fields=("owner", "path"), name="unik_berkas_ai_pengguna"),
        ]


class AIPotongan(models.Model):
    berkas = models.ForeignKey(AIBerkas, on_delete=models.CASCADE, related_name="potongan")
    urut = models.IntegerField(default=0)
    teks = models.TextField()

    class Meta:
        db_table = "studio_ai_potongan"


class ClientPing(models.Model):
    nama = models.CharField(max_length=150, blank=True)
    user = models.CharField(max_length=100, blank=True)
    versi = models.CharField(max_length=30, blank=True)
    ip = models.CharField(max_length=60, blank=True)
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "studio_client_ping"
        ordering = ["-id"]


class Pengaturan(models.Model):
    kunci = models.CharField(max_length=60, unique=True)
    nilai = models.TextField(blank=True)

    class Meta:
        db_table = "studio_pengaturan"

    @classmethod
    def ambil(cls, kunci, bawaan=""):
        row = cls.objects.filter(kunci=kunci).first()
        return row.nilai if row else bawaan

    @classmethod
    def setel(cls, kunci, nilai):
        cls.objects.update_or_create(kunci=kunci, defaults={"nilai": nilai})

class Rujukan(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              null=True, blank=True, related_name="rujukan")
    doi = models.CharField(max_length=120, blank=True, null=True)
    penulis = models.CharField(max_length=300, blank=True)
    tahun = models.CharField(max_length=10, blank=True)
    judul = models.CharField(max_length=400)
    wadah = models.CharField(max_length=250, blank=True)
    volume = models.CharField(max_length=20, blank=True)
    nomor = models.CharField(max_length=20, blank=True)
    halaman = models.CharField(max_length=40, blank=True)
    url = models.CharField(max_length=300, blank=True)
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "studio_rujukan"
        ordering = ["penulis", "tahun"]
        constraints = [
            models.UniqueConstraint(fields=("owner", "doi"), name="unik_doi_rujukan_pengguna"),
        ]

    def apa(self):
        p = self.penulis or "Tanpa penulis"
        t = f" ({self.tahun})" if self.tahun else ""
        j = f" {self.judul}."
        w = f" {self.wadah}" if self.wadah else ""
        if self.volume:
            w += f", {self.volume}"
        if self.nomor:
            w += f"({self.nomor})"
        if self.halaman:
            w += f", {self.halaman}"
        w = w + "." if w else ""
        u = f" https://doi.org/{self.doi}" if self.doi else (f" {self.url}" if self.url else "")
        return f"{p}{t}.{j}{w}{u}".replace("..", ".")

    def sitasi_singkat(self):
        nama = (self.penulis or "Anonim").split(",")[0].strip().split()[-1] if self.penulis else "Anonim"
        return f"{nama}, {self.tahun or 't.t.'}"
