# CS-next

CS-next adalah fondasi aplikasi Content Studio yang berjalan sebagai aplikasi Android dengan runtime lokal berbasis Debian ARM64/PRoot dan mesin kerja Python.

Produk ini ditujukan untuk membantu pengguna mengembangkan ide, melakukan riset, merancang, memproduksi, meninjau, dan menyiapkan publikasi konten. Sistem harus fleksibel terhadap genre, format, durasi, kanal, dan jenis media.

## Kondisi implementasi

Repository saat ini memiliki:
- aplikasi Android berbasis Kotlin dan Jetpack Compose;
- layanan provisioning runtime inti secara lokal;
- Debian/PRoot dan pengelolaan aset runtime di penyimpanan privat aplikasi;
- Cybara ARM64 sebagai komponen Agent opsional yang diunduh saat gateway service dijalankan; Android sudah memiliki konfigurasi gateway/provider, chat Project, pemulihan session, serta penyimpanan draft yang belum terkirim;
- Python engine yang dikemas ke aset APK;
- authenticated loopback Bridge untuk komunikasi aplikasi dengan engine;
- modul domain untuk workspace, DNA, referensi, riset, perencanaan, job, media, editing, render, artifact, dan paket publikasi.

UI Android kini memiliki area Project untuk Agent chat (gateway Cybara opsional), riset dan referensi, perencanaan konsep/script/scene, impor serta review hak media, editing timeline dan render queue, serta review/QC dan persetujuan konten. Integrasi Agent awal telah terhubung ke gateway lokal dan scope MCP Project, tetapi streaming/cancellation, run lifecycle, structured output persistence, build terkini, dan provider nyata belum diverifikasi. Belum semua fungsi kreatif otomatis atau analisis AI multimodal tersedia. Pemeriksaan pada perangkat fisik dan workflow media berukuran besar masih diperlukan.

## Mulai membaca

1. [Instruksi agent](AGENTS.md)
2. [Tujuan dan ruang lingkup produk](docs/01-PRODUCT.md)
3. [Pengalaman dan prinsip UI](docs/02-EXPERIENCE.md)
4. [Arsitektur aktual](docs/03-ARCHITECTURE.md)
5. [Alur produk](docs/04-WORKFLOWS.md)
6. [Kriteria penerimaan](docs/05-ACCEPTANCE.md)
7. [Aturan delivery](docs/06-DELIVERY.md)
8. [Daftar seluruh pekerjaan tersisa](docs/07-REMAINING-WORK.md)
9. [Keputusan dan batas integrasi Agent runtime](docs/08-AGENT-RUNTIME-DECISION.md)
10. [Checklist penerimaan perangkat Android](docs/09-ANDROID-DEVICE-ACCEPTANCE.md)

## Mulai tanpa formulir panjang

Home Android menyediakan satu input brief bahasa alami. Setelah pengguna mengirim ide, CS-next memakai Workspace aktif, memakai Workspace utama yang sudah ada, atau membuat Workspace default jika belum ada; Project dibuat otomatis dari brief dan Agent dibuka dengan instruksi tersebut sebagai draft. Setup Agent awal memakai Kilo Auto Free tanpa API key provider atau input ID model; pengguna harus menyetujui pemrosesan prompt oleh Kilo dan penyedia model pihak ketiga. Ketersediaan model gratis dan batas pemakaian tidak dijamin. Autentikasi akun, keputusan hak media, persetujuan kreatif, dan publikasi akhir tetap memerlukan tindakan manusia.

## Source of truth

Branch `main` adalah acuan kerja. Kode aktual menentukan kondisi implementasi. Dokumen ini menjelaskan tujuan, batasan, dan cara kerja; dokumen tidak boleh dipakai untuk mengklaim fitur sudah selesai tanpa bukti dari implementasi.
