# CS-next

CS-next adalah AI-powered Content Studio berbasis Android dengan runtime lokal Debian ARM64/PRoot dan mesin kerja Python.

**Pengalaman utama produk adalah Conversation-first.** Pengguna membuka aplikasi dan langsung dapat berbicara dengan AI, mengirim referensi, meminta riset, mengembangkan konsep, membuat berbagai jenis konten, merevisi hasil, dan melanjutkan pekerjaan. Pengguna tidak diwajibkan membuat Workspace atau Project, mengisi DNA, atau mengatur provider sebelum memulai percakapan.

## Arah produk

- Conversation adalah unit kerja dan konteks utama.
- AI harus melakukan pekerjaan nyata melalui tool dan workflow CS, bukan hanya menyimpan input atau menyusun prompt.
- Referensi dan lampiran harus benar-benar dianalisis; hasil wajib membedakan bukti, inferensi, dan hal yang belum diketahui.
- Workspace adalah konteks opsional yang dapat dipakai ulang untuk DNA, pengetahuan, referensi, aset, dan akun.
- Artefak konten bersifat fleksibel terhadap genre, format, durasi, kanal, dan jenis media.
- Provider dan agent runtime harus dapat diganti tanpa mengubah data Conversation atau domain produk.
- Tidak ada kewajiban API berbayar atau setup provider sebelum aplikasi dapat dibuka.

## Arsitektur dan migrasi

Arah arsitektur agent adalah PydanticAI dengan adapter provider milik CS dan toolset MCP. Cybara diturunkan menjadi adapter kompatibilitas sementara, bukan fondasi yang menguasai produk. Existing job/lease engine CS dipakai untuk pekerjaan yang perlu dilanjutkan setelah restart. LiteLLM tetap opsi untuk kebutuhan routing/provider coverage; LangGraph dievaluasi hanya bila kompleksitas workflow memang membutuhkannya.

Data Project lama tidak dihapus. Migrasi ke Conversation harus mempertahankan ID dan provenance lama sampai konversi diverifikasi.

## Status implementasi

Launcher Android kini menggunakan shell Conversation-first. Riwayat, pembuatan thread, timeline, dan penyimpanan pesan terhubung ke Bridge lokal. Ini belum merupakan chatbot AI: runtime inference provider-backed dan pemanggilan CS tools belum terhubung ke composer. Lampiran masih berupa metadata, belum file ingestion yang dapat dianalisis. Job/artifact conversation-scoped dan migrasi Project lama juga belum selesai. Status tersebut harus diverifikasi dari kode dan acceptance evidence, bukan diasumsikan dari dokumen arsitektur.

## Mulai membaca

1. [Instruksi agent](AGENTS.md)
2. [Tujuan dan ruang lingkup produk](docs/01-PRODUCT.md)
3. [Pengalaman dan prinsip UI](docs/02-EXPERIENCE.md)
4. [Arsitektur aktual dan target](docs/03-ARCHITECTURE.md)
5. [Conversation-first architecture decision](docs/00-CONVERSATION-FIRST-ARCHITECTURE.md)
6. [Alur produk](docs/04-WORKFLOWS.md)
7. [Kriteria penerimaan](docs/05-ACCEPTANCE.md)
8. [Aturan delivery](docs/06-DELIVERY.md)
9. [Daftar pekerjaan tersisa](docs/07-REMAINING-WORK.md)

## Source of truth

Branch `main` adalah acuan kerja. Kode aktual menentukan kondisi implementasi. Dokumen menjelaskan tujuan, batasan, dan keputusan; dokumen tidak boleh dipakai untuk mengklaim fitur sudah selesai tanpa bukti implementasi dan acceptance evidence.
