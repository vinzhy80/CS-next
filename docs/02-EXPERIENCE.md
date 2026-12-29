# 02 — Experience and interface

UI/UX CS-next dibangun ulang dari nol dengan referensi **invideo mobile**. Tema, komponen, dan susunan layar lama sudah dihapus. Aturan visual lama (misalnya larangan warna kuning/aksen terang dan gradien) tidak dipakai lagi.

## Referensi: invideo mobile

Pola yang diadopsi:

- **Kanvas gelap dengan satu aksen terang.** Latar near-black (`#0B0B0C`), kartu `#1A1A1D`, teks `#FAFAF8`/cream, aksen sun-yellow `#FEE32D` untuk aksi utama.
- **Prompt-first home.** Layar depan berpusat pada satu kotak prompt besar dengan tombol kirim bulat, chip template cepat, dan daftar Project terbaru.
- **Bottom navigation sederhana.** Empat area: Beranda, Studio, Pustaka, Sistem.
- **Alur bertahap di dalam Project.** Project dibuka sebagai ruang kerja penuh dengan deretan pil tahap: Agent, Riset, Rencana, Media, Editing, Review, Serahkan.
- **Agent sebagai pusat produksi.** Percakapan Agent memakai bubble chat, status langsung, dan composer yang menempel di bagian bawah alur.
- **Kontrol yang dapat ditinjau.** Setiap hasil (sumber, bukti, konsep, timeline, QC, paket ZIP) tampil sebagai kartu yang bisa diperiksa dan dijalankan ulang.

## Struktur layar baru

| Layar | File | Isi |
|---|---|---|
| Tema & komponen | `android/app/src/main/java/app/csnext/diagnostic/Theme.kt` | Palet Studio Dark, tipografi, kartu, tombol pil, chip, field, dialog |
| Root & Beranda | `HomeActivity.kt` | Bottom nav, prompt composer, chip template, daftar Workspace/Project, tab Sistem |
| Studio Project | `ProjectWorkspaceScreen.kt` | 7 tahap kerja Project: Agent, Riset, Rencana, Media, Editing, Review, Serahkan |
| Agent | `AgentChatScreen.kt` | Chat streaming, status, composer, setelan provider Kilo Auto Free |
| Pustaka | `WorkspaceToolsScreen.kt` | DNA, Pengetahuan, Referensi, Akun, catatan AI |

## Peta sistem: frontend vs backend saja

### Mendapat frontend di aplikasi

| Sistem | Engine / Bridge | Layar |
|---|---|---|
| Runtime provisioning Debian/PRoot + Bridge | Android service + `engine/bridge.py` health | Sistem, Beranda (status) |
| Workspace & DNA | `workspace.*` | Beranda (pilih), Pustaka – DNA |
| Project | `project.*` | Beranda, Studio, header Project |
| Agent chat & provider | Cybara gateway + `cs.*` MCP | Project – Agent |
| Riset, discovery sumber, bukti, referensi | `research.*`, `reference.*`, `media.discovery.search` | Project – Riset |
| Rencana: konsep, kandidat treatment, script, scene | `planning.*`, `creative.treatment.*`, `artifact.*` | Project – Rencana |
| Media library: impor, tag, hak pakai, preview | `workspace_media.*`, `media.*`, `project.media.*` | Project – Media |
| Editing: timeline, track, clip, transisi, audio, render queue | `editing.*`, `render.queue.*` | Project – Editing & Review |
| Review: QC, draft konten, persetujuan, revisi | `qc.report`, `content.*`, `editing.revisions.*` | Project – Review |
| Serah-terima: paket ZIP, verifikasi checksum, riwayat ekspor | `publication.export_handoff`, `export.*` | Project – Serahkan |
| Pengetahuan, referensi Workspace, akun sosial, katalog provider | `workspace_knowledge.*`, `workspace_reference.*`, `workspace_account.*`, `runtime_settings.*` | Pustaka |
| Impor file perangkat & simpan ZIP | Android document picker + upload/download Bridge | Project – Media / Serahkan |

### Backend saja (tanpa layar khusus)

| Sistem | Alasan |
|---|---|
| Worker lokal (`engine/worker.py`), antrean job generik (`job.*`) | Dijalankan mesin; UI hanya melihat status render queue. |
| Render engine ffmpeg (`engine/render.py`, `render.*`) | Dipicu lewat render queue; tidak ada kontrol render tingkat rendah di layar. |
| Validasi konten & sinyal kreatif (`content_validation`, `creative_intelligence`) | Dipakai Agent/QC; tidak punya formulir UI. |
| Ekstraksi sinyal referensi (`reference_intelligence`, `multimodal_verification`) | Dipanggil Agent lewat MCP; UI hanya menerima prompt analisis. |
| Penangkapan sumber & ekstraksi teks (`source_capture`, `media_source_capture`) | Operasi internal; UI memicu lewat aksi riset. |
| Patch JSON, file lock, evidence internal, gallery queries | Utilitas engine; tidak diekspos sebagai layar. |
| Verifikasi multimodal provider eksternal (`multimodal_verification`) | Dijalankan Agent; belum punya UI sendiri. |
| Publikasi eksternal langsung (API platform) | Sengaja belum ada; CS hanya membuat paket lokal untuk unggah manual. |
| Provisioning detail (APT, rootfs, Cybara download) | Diringkas menjadi status tahap; detail log hanya di tab Sistem. |

## Prinsip interaksi

- Satu aksi utama per keadaan; aksi utama selalu kuning.
- Bahasa Indonesia sebagai default.
- Status hanya menampilkan state nyata dari runtime/Bridge/engine.
- Semua keputusan kreatif, hak media, persetujuan, dan publikasi tetap di tangan pengguna.
- Draft dan hasil tersimpan melewati Bridge; UI tidak menggandakan aturan bisnis engine.
