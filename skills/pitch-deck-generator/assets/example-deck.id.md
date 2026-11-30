---
marp: true
theme: gaia
paginate: true
lang: id
title: "StokCerdas - Pitch Deck Seed"
description: "StokCerdas memprediksi stok harian untuk distributor FMCG menengah. Semua data pada contoh ini fiktif."
backgroundColor: #090d16
color: #f8fafc
style: |
  section { font-family: 'Inter', -apple-system, 'Segoe UI', sans-serif; padding: 44px 60px; font-size: 22px; line-height: 1.42; }
  h1 { color: #38bdf8; font-size: 2.0em; margin-bottom: 0.2em; }
  h2 { color: #f8fafc; font-size: 1.3em; border-bottom: 2px solid #1e293b; padding-bottom: 8px; margin-bottom: 16px; }
  strong { color: #38bdf8; }
  blockquote { background: #1e293b; border-left: 4px solid #38bdf8; padding: 10px 16px; font-size: 0.85em; }
  table { width: 100%; font-size: 0.75em; border-collapse: collapse; }
  th { background: #1e293b; color: #38bdf8; text-align: left; }
  td, th { padding: 6px 10px; border: 1px solid #334155; }
---

<!-- _class: lead -->
# StokCerdas
## Tujuan: Kami membantu distributor FMCG menengah memangkas stok kosong dengan prediksi stok harian otomatis

* **Kategori**: Perangkat lunak perencanaan stok [VERIFIED: pernyataan pendiri]
* **Pelanggan**: Distributor FMCG beromzet Rp 50–500 miliar [VERIFIED: pernyataan pendiri]
* **Tahap**: Seed | halo@stokcerdas.example [VERIFIED: pernyataan pendiri]

<!-- Selamat datang dan terima kasih atas waktunya. Kami StokCerdas. Sederhananya, kami membaca data penjualan harian distributor, lalu memberi tahu planner barang apa yang harus dipesan hari ini agar rak pelanggan tidak kosong. Hari ini kami tunjukkan mengapa masalah ini mahal, mengapa cara lama gagal, dan bagaimana kami tumbuh dari tiga pelanggan menjadi pemimpin kategori. -->

---

## Masalah: Distributor FMCG Kehilangan 6% Penjualan karena Stok Kosong

* **Kondisi saat ini**: Planner menebak stok di spreadsheet satu kali sebulan [VERIFIED: 18 wawancara distributor, 2026]
* **Kerugian**: 6% penjualan hilang × Rp 100 miliar omzet = Rp 6 miliar per tahun [BOTTOMS-UP]
* **Alternatif lama**: Modul ERP hanya mencatat dan tidak memprediksi [VERIFIED: 18 wawancara distributor, 2026]

<!-- Inilah masalahnya. Distributor menengah mengelola ribuan SKU, tetapi keputusan pemesanan masih ditebak di spreadsheet dan diperbarui sebulan sekali. Akibatnya barang laris kosong di gudang, sementara barang lambat menumpuk. Dari wawancara kami, kehilangan penjualan sekitar enam persen. ERP yang sudah dipakai hanya mencatat transaksi, jadi tidak menolong planner membuat keputusan besok pagi. -->

---

## Solusi: Rekomendasi Stok Harian yang Memangkas Stok Kosong dari 6% ke 2%

* **Prediksi**: Rekomendasi pesanan harian per SKU, bukan bulanan [VERIFIED: data pilot, 2026]
* **Hasil**: Stok kosong turun dari 6% menjadi 2% pada pilot [VERIFIED: data pilot, 2026]
* **Integrasi**: Terhubung ke ERP yang sudah dipakai tanpa ganti sistem [VERIFIED: pernyataan pendiri]

> **Nilai**: Hemat 4% × Rp 100 miliar omzet = Rp 4 miliar per tahun [BOTTOMS-UP]

<!-- Solusi kami mencerminkan tiga masalah tadi satu per satu. Alih-alih menebak sebulan sekali, planner menerima rekomendasi pesanan setiap hari untuk setiap SKU. Pada pilot, stok kosong turun dari enam persen menjadi dua persen. Dan karena kami terhubung ke ERP yang sudah ada, distributor tidak perlu mengganti sistem atau melatih ulang seluruh tim gudang mereka. -->

---

## Mengapa Sekarang: ERP Lokal Kini Membuka Data Penjualan Lewat API

* **Teknologi**: Mayoritas ERP lokal membuka API penjualan sejak 2024 [SOURCED: Survei vendor ERP 2025]
* **Pasar**: Biaya logistik naik 12% sejak 2023 dan menipiskan margin [SOURCED: Laporan asosiasi distributor 2025]
* **Perilaku**: Direktur keuangan kini menuntut modal kerja lebih ramping [VERIFIED: 18 wawancara distributor, 2026]

<!-- Mengapa ini tidak bisa dibangun tiga tahun lalu? Dulu data penjualan terkunci di dalam ERP dan harus diekspor manual. Sejak vendor ERP lokal membuka API, kami bisa membaca data setiap hari tanpa proyek integrasi yang berbulan-bulan. Di sisi lain, kenaikan biaya logistik membuat direktur keuangan mencari penghematan yang tidak mengorbankan layanan. Tiga pergeseran itu terjadi dalam delapan belas bulan terakhir. -->

---

## Pasar: Rp 324 Miliar Bisa Dilayani, Rp 21,6 Miliar Terjangkau pada Tahun 3

| Segmen | Cakupan | Rumus | Nilai |
| :--- | :--- | :--- | :--- |
| **TAM** | Distributor FMCG menengah Indonesia | 3.200 × Rp 180 juta | Rp 576 miliar [BOTTOMS-UP] |
| **SAM** | Jawa dan Sumatra | 1.800 × Rp 180 juta | Rp 324 miliar [BOTTOMS-UP] |
| **SOM (Thn 3)** | Pelanggan yang bisa diraih | 120 × Rp 180 juta | Rp 21,6 miliar [BOTTOMS-UP] |

<!-- Kami menghitung pasar dari bawah ke atas. Dari daftar prospek kami, ada tiga ribu dua ratus distributor FMCG menengah di Indonesia, dan masing-masing kami hargai pada nilai kontrak tahunan seratus delapan puluh juta rupiah. Itu menghasilkan total pasar lima ratus tujuh puluh enam miliar. Di Jawa dan Sumatra ada seribu delapan ratus distributor yang bisa kami layani, dan target tahun ketiga kami seratus dua puluh pelanggan. -->

---

## Produk: Empat Langkah dari Data Penjualan ke Pesanan Stok Otomatis

```flow
Hubungkan ERP -> Analisis penjualan -> Rekomendasi stok -> Pesanan otomatis
```

* **Onboarding**: Aktif dalam 10 hari tanpa mengganti ERP [VERIFIED: data pilot, 2026]
* **Otomasi**: Draf pesanan pemasok disusun otomatis untuk disetujui planner [VERIFIED: pernyataan pendiri]

<!-- Begini cara kerjanya dari ujung ke ujung. Pelanggan menghubungkan ERP mereka, kami menganalisis riwayat penjualan per SKU, lalu menghasilkan rekomendasi stok harian. Draf pesanan ke pemasok disusun otomatis dan planner tinggal menyetujuinya. Pelanggan pilot kami aktif dalam sepuluh hari tanpa mengubah proses yang sudah berjalan, sehingga risiko adopsinya sangat kecil bagi tim operasional. -->

---

## Traksi: Tiga Distributor Berbayar dan ARR Rp 540 Juta, Tumbuh 10% per Bulan

* **Pendapatan**: ARR Rp 540 juta dari 3 distributor berbayar [VERIFIED: ekspor penagihan, Okt 2026]
* **Pertumbuhan**: 10% per bulan selama 4 bulan [VERIFIED: ekspor penagihan, Okt 2026]
* **Pipeline**: 2 pilot berjalan dan 11 percakapan aktif [VERIFIED: CRM, Okt 2026]

<!-- Traksi awal kami nyata. Kami punya tiga distributor berbayar dengan pendapatan tahunan berulang lima ratus empat puluh juta rupiah, tumbuh sepuluh persen per bulan selama empat bulan terakhir. Dua pilot sedang berjalan dan sebelas percakapan aktif lainnya ada di pipeline. Semua pelanggan datang dari penjualan langsung dan rujukan, yang menunjukkan masalahnya cukup kuat untuk dijual tanpa pemasaran besar. -->

---

## Model Bisnis: Langganan Tahunan dengan Balik Modal 11 Bulan

* **Pendapatan**: Langganan tahunan berdasarkan jumlah SKU aktif [VERIFIED: pernyataan pendiri]
* **Harga**: Kontrak rata-rata Rp 180 juta, kisaran Rp 90–400 juta [VERIFIED: kontrak pilot, 2026]
* **Ekonomi unit**: Balik modal = Rp 105 juta CAC ÷ (Rp 180 juta × 62% ÷ 12) ≈ 11 bulan [BOTTOMS-UP]

<!-- Model bisnis kami sederhana. Pelanggan membayar langganan tahunan yang naik seiring jumlah SKU aktif, rata-rata seratus delapan puluh juta rupiah. Dengan margin kotor sekitar enam puluh dua persen dan biaya akuisisi seratus lima juta rupiah per pelanggan, biaya akuisisi kembali dalam sekitar sebelas bulan. Margin akan membaik seiring otomasi menggantikan pekerjaan penyiapan data manual. -->

---

## Kompetisi: Spreadsheet dan Modul ERP Tidak Bisa Menandingi Data Lintas Distributor

| Kemampuan | Status quo (spreadsheet) | Modul ERP | **StokCerdas** |
| :--- | :--- | :--- | :--- |
| **Frekuensi** | Bulanan | Hanya pencatatan | **Harian** [VERIFIED: data pilot, 2026] |
| **Biaya** | Waktu planner | Lisensi tambahan | **Langganan tetap** [VERIFIED: pernyataan pendiri] |
| **Moat** | Tidak ada | Basis pelanggan ERP | **Data permintaan lintas distributor** [VERIFIED: pernyataan pendiri] |

<!-- Kami tidak berpura-pura bahwa pasar ini kosong. Pesaing utama kami adalah spreadsheet dan kebiasaan planner menebak stok, disusul modul ERP yang hanya mencatat. Moat kami adalah data permintaan lintas distributor: setiap pelanggan baru membuat model prediksi lebih akurat untuk semua pelanggan lain, dan integrasi mendalam ke ERP membuat biaya berpindah semakin tinggi setelah pelanggan aktif. -->

---

## Tim: Pendiri yang Pernah Mengelola Stok Distributor Nasional

* **CEO**: 9 tahun di perencanaan rantai pasok FMCG nasional [VERIFIED: pernyataan pendiri]
* **CTO**: Membangun mesin prediksi permintaan untuk 200 gerai ritel [VERIFIED: pernyataan pendiri]
* **Keunggulan**: Kami paham ritme stok distributor dari dalam [VERIFIED: pernyataan pendiri]

<!-- Mengapa kami? CEO kami menghabiskan sembilan tahun di perencanaan rantai pasok sebuah perusahaan FMCG nasional, jadi ia tahu persis di mana keputusan stok salah dan siapa yang memutuskan. CTO kami membangun mesin prediksi permintaan untuk jaringan dua ratus gerai ritel. Kami sudah pernah membangun sistem seperti ini, itu sebabnya tiga pelanggan berbayar aktif kurang dari setahun. -->

---

## Keuangan: Pelanggan Tumbuh dari 15 ke 120 dan ARR Mencapai Rp 21,6 Miliar

| Metrik | Tahun 1 | Tahun 2 | Tahun 3 |
| :--- | :--- | :--- | :--- |
| **Pelanggan** [BOTTOMS-UP] | 15 | 55 | 120 |
| **ARR** [BOTTOMS-UP] | Rp 2,7 miliar | Rp 9,9 miliar | Rp 21,6 miliar |
| **Margin kotor** [BOTTOMS-UP] | 62% | 70% | 74% |
| **Burn per bulan** [ASSUMPTION] | Rp 450 juta | Rp 900 juta | Rp 1,4 miliar |

ARR = pelanggan × Rp 180 juta [BOTTOMS-UP]

<!-- Proyeksi ini datang dari hitungan unit, bukan kurva pertumbuhan. Pendapatan berulang tiap tahun adalah jumlah pelanggan dikali nilai kontrak seratus delapan puluh juta rupiah. Kami mengasumsikan pelanggan tumbuh dari lima belas menjadi seratus dua puluh dalam tiga tahun, dan margin kotor membaik karena otomasi. Angka burn bulanan adalah estimasi terbaik kami saat ini dan akan disempurnakan bersama rencana perekrutan. -->

---

## Permintaan: Rp 25 Miliar Membawa Kami ke ARR Rp 8 Miliar dalam 18 Bulan

* **Dana**: Rp 25 miliar (seed) untuk runway 18 bulan [ASSUMPTION]
* **Penggunaan dana**: Rekayasa 50%, Penjualan 35%, Operasional 15% [ASSUMPTION]
* **Tonggak**: Capai ARR Rp 8 miliar dari 45 distributor dalam 18 bulan [ASSUMPTION]

<!-- Inilah permintaan kami. Kami menggalang dua puluh lima miliar rupiah pada putaran seed, cukup untuk delapan belas bulan. Lima puluh persen untuk rekayasa, tiga puluh lima persen untuk penjualan, dan lima belas persen untuk operasional. Dengan dana itu kami menargetkan ARR delapan miliar rupiah dari sekitar empat puluh lima distributor, yang menjadi bukti kuat untuk putaran Seri A. Terima kasih. -->
