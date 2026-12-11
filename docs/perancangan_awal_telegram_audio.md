# Dokumen Perancangan Awal — Modul `telegram_audio`

> **Proyek:** Integrasi Voice Recognition & Artificial Intelligence pada Drone (`NLPVoice-C-Drone`)  
> **Mata Kuliah:** Praktikum Pemrograman Dasar — Prodi Informatika, FTI ITENAS Bandung (2026)  
> **Target Branch Ini:** `telegram_audio/` (`audio_io.py`, `tts/kokoro_local.py`, `tts/edge_fallback.py`)  
> **Modul Rekan Tim:** `telegram_client.py`, `stt/vad.py`, `stt/transcriber.py`, `utils/audio_converter.py`  
> **Referensi Utama:** `docs/PROPOSAL UTS - DRONE.pdf` & `docs/Griya Cinunuk - (Drone Inovation).pdf` (pada branch `main`)

---

## 1. Tujuan & Ruang Lingkup Bagian `telegram_audio`

Berdasarkan arsitektur hibrida *edge–cloud* pada Proposal UTS, keseluruhan sistem bertujuan menggantikan kendali manual drone menjadi alur **`Voice -> Intent -> Aksi`** berbasis Python di **Raspberry Pi 5** (*companion computer*) yang terhubung ke **Pixhawk** melalui protokol **MAVLink**.

Pada rancangan proposal awal, seluruh fungsi I/O audio ditempatkan pada satu berkas datar `audio_io.py`. Pada implementasi, bagian ini dipecah secara modular ke dalam paket **`telegram_audio/`** yang dikerjakan bersama rekan tim, agar pemrosesan suara (*Voice Activity Detection*, *Speech-to-Text*, normalisasi audio, dan *Text-to-Speech*) terisolasi rapi dan mudah diuji secara independen:

```text
telegram_audio/
├── __init__.py
├── audio_io.py              # [branch ini] Fasad Audio I/O: koordinasi STT, TTS 2 tingkat & RAM pre-cache
├── telegram_client.py       # [rekan] Koneksi userbot MTProto (Pyrogram/Telethon) & py-tgcalls
├── stt/                     # [rekan] Sub-modul Input Suara
│   ├── vad.py               # Deteksi jeda suara (silero-vad + onnxruntime)
│   └── transcriber.py       # Konversi suara ke teks (faster-whisper / vosk)
├── tts/                     # [branch ini] Sub-modul Output Suara
│   ├── kokoro_local.py      # TTS utama lokal: Kokoro-82M ONNX + pre-cache RAM
│   └── edge_fallback.py     # TTS cadangan: edge-TTS (id-ID) saat Kokoro gagal
└── utils/                   # [rekan]
    └── audio_converter.py   # Konversi sample rate & format (soundfile, numpy, pydub)
```

### Batas Tanggung Jawab (*Boundary*)

Paket `telegram_audio/` dikerjakan bersama. Branch ini hanya mengimplementasikan bagian **Adika**; modul rekan tim dipakai sebagai kontrak antarmuka dan tidak diimplementasikan di sini.

| Bagian | Berkas | Penanggung Jawab |
| :--- | :--- | :--- |
| Fasad audio, TTS utama & fallback | `audio_io.py`, `tts/kokoro_local.py`, `tts/edge_fallback.py` | Adika (branch ini) |
| Klien Telegram, VAD, STT, konversi audio | `telegram_client.py`, `stt/vad.py`, `stt/transcriber.py`, `utils/audio_converter.py` | Rekan tim |

- **Di dalam lingkup branch ini (`Adika/telegram_audio`):**
  1. Sintesis suara umpan balik (**TTS 2 tingkat**): **Kokoro-82M (ONNX)** sebagai mesin utama (dengan *pre-caching* RAM untuk frasa konfirmasi rutin) serta **edge-TTS** sebagai cadangan sekunder (*fallback*).
  2. Penyediaan buffer/berkas audio keluaran yang siap disalurkan kembali ke modul Telegram Client (MTProto / Group Voice Chat) tanpa memblokir *event loop* `asyncio`.
  3. Fasad `audio_io.py` yang mengoordinasikan modul rekan (STT & konverter audio) dengan jalur TTS.
- **Di luar lingkup branch ini (modul rekan tim):**
  - Manajemen sesi Telegram MTProto, *user whitelist*, dan koneksi WebRTC Group Call (`telegram_client.py`).
  - Konversi dan normalisasi format/sample rate audio (`utils/audio_converter.py`).
  - Segmentasi ucapan *real-time* dengan **Silero VAD** (`stt/vad.py`) dan transkripsi ke teks (`stt/transcriber.py`).
- **Di luar paket `telegram_audio/` (ditangani modul lain):**
  - Deteksi *Fast-Path* darurat (`stop`, `berhenti`, `hover`, `land`) & orkestrasi utama (`main.py`).
  - Pemanggilan API Haiku 5.5 (`nlp_haiku.py`), validasi guardrail (`command_validator.py`), dan kendali MAVLink (`drone_controller.py`).

Keputusan teknis pada Bagian 5 butir 2 (engine STT) dan butir 5 (klien MTProto) mengikuti modul rekan; dokumen ini mengunci kontrak I/O antar-modul.

---

## 2. Alur Data Internal & Integrasi

```mermaid
flowchart TD
    TG_VN["Telegram Voice Note (.ogg / Opus)"] --> DEC["utils/audio_converter.py (via audio_io): Decode & Resample ke 16 kHz Mono float32"]
    TG_CALL["Telegram Call Stream (PCM 48 kHz int16)"] --> RES_IN["utils/audio_converter.py (via audio_io): Resample 48 kHz ke 16 kHz float32"]

    DEC -->|"Batch audio utuh"| STT["stt/transcriber.py: STT Lokal RPi 5 (id)"]
    RES_IN -->|"Chunk 512 sampel / 32 ms"| VAD["stt/vad.py: Silero VAD (silence 350-450 ms)"]

    VAD -->|"Segmen ujaran selesai"| STT
    VAD -->|"Kosong / noise saja"| ERR_EMPTY["Status: Audio Tidak Jelas / Kosong"]

    STT -->|"Teks perintah + metadata"| MAIN["main.py / Fast-Path / nlp_haiku.py"]

    MAIN -->|"Teks respon umpan balik"| CACHE{"Cek RAM Pre-Cache Frasa Rutin?"}
    CACHE -->|"Hit"| OUT_FMT["audio_io.py: Format Output (48 kHz PCM / file)"]
    CACHE -->|"Miss"| KOKORO["TTS Utama: Kokoro-82M (ONNX)"]
    KOKORO -->|"Sukses"| OUT_FMT
    KOKORO -->|"Gagal / Bahasa tak didukung"| EDGE["TTS Fallback: edge-TTS + sinyal fallback teks"]
    EDGE -->|"Sukses"| OUT_FMT
    EDGE -->|"Gagal / offline"| TXT_ONLY["Fallback Balasan Teks via Telegram Chat"]
    OUT_FMT --> TG_OUT["telegram_client.py: Putar ke Call / Kirim ke Chat"]
```

---

## 3. Spesifikasi Requirement

### 3.1 Functional Requirements (`FR`)

> **Kepemilikan:** FR-AUD adalah kontrak bersama `audio_io.py` dengan `utils/audio_converter.py`; FR-TTS dan FR-ASYNC adalah lingkup branch ini; FR-VAD dan FR-STT adalah lingkup modul rekan tim dan dicantumkan sebagai kontrak antarmuka.

| ID | Modul | Deskripsi Kebutuhan Fungsional | Kriteria Penerimaan Awal |
| :--- | :--- | :--- | :--- |
| **FR-AUD-01** | `audio_io.py` + `utils/audio_converter.py` | **Decode Voice Note Telegram:** Mampu menerima path berkas atau *byte stream* voice note Telegram (umumnya kontainer `.ogg` berkodek Opus) dan mendekodenya menjadi array audio standar pipeline (`16 kHz`, mono, `float32`, rentang `[-1.0, 1.0]`). | Berkas `.ogg`/Opus maupun `.wav`/`.mp3` berhasil dikonversi tanpa ketergantungan path absolut sementara yang bocor. |
| **FR-AUD-02** | `audio_io.py` + `utils/audio_converter.py` | **Normalisasi Stream Panggilan Masuk:** Mampu menerima chunk audio mentah dari panggilan Telegram (`48 kHz`, `int16` little-endian PCM) dan melakukan *resampling* secara *streaming* ke `16 kHz` mono `float32` untuk diumpankan ke `vad.py`. | Tidak terjadi distorsi/clipping saat konversi `int16 -> float32` dan jumlah sampel per frame cocok dengan jendela VAD. |
| **FR-VAD-01** | `stt/vad.py` | **Deteksi Aktivitas Suara Real-Time:** Mengimplementasikan Silero VAD pada aliran audio `16 kHz` dengan ukuran jendela model resmi (`512` sampel = `32 ms` per chunk) untuk mendeteksi awal dan akhir ujaran (`start` / `end`). | Probabilitas suara dihitung per chunk 32 ms dan memancarkan segmen ujaran lengkap segera setelah penutur berhenti bicara. |
| **FR-VAD-02** | `stt/vad.py` | **Ambang Kesenyapan 350–450 ms:** Mengonfigurasi parameter kesenyapan (`min_silence_duration_ms`) pada rentang **350–450 ms** (default rancangan `400 ms`), disertai padding awal/akhir ujaran (`speech_pad_ms`) serta batas durasi minimal/maksimal segmen agar suara napas/klik singkat tidak memicu transkripsi palsu dan ujaran panjang tidak macet. | Jeda antar-kalimat >= 400 ms menutup segmen ucapan; suara impulsif singkat (< batas minimal bicara) diabaikan. |
| **FR-VAD-03** | `stt/vad.py` | **Manajemen State & Reset Sesi:** Menyediakan metode untuk mereset state internal LSTM Silero VAD antar-sesi panggilan atau setelah *timeout* kesenyapan agar state tidak terbawa ke perintah berikutnya. | Pemanggilan `reset()` mengembalikan state model VAD ke nol secara bersih. |
| **FR-STT-01** | `stt/transcriber.py` | **Transkripsi Lokal Ringan di RPi 5:** Mengonversi array audio `16 kHz` mono `float32` (baik dari berkas *voice note* maupun segmen `vad.py`) menjadi teks secara lokal tanpa mengirim audio mentah ke cloud. | Mendukung mode *single-utterance* pada *voice note* dan segmen *call*, dengan target bahasa utama Indonesia (`language="id"`). |
| **FR-STT-02** | `stt/transcriber.py` | **Dukungan Kosakata Darurat & Normalisasi Teks:** Hasil transkripsi mempertahankan/menormalisasi kata perintah kritis Bahasa Indonesia maupun kata serapan singkat (`stop`, `berhenti`, `hover`, `land`, angka jarak/ketinggian) agar pemeriksaan *Fast-Path* di `main.py` berjalan konsisten. | Teks keluaran bersih dari spasi berlebih/artefak tanda baca yang menghambat pencocokan *Fast-Path*. |
| **FR-STT-03** | `stt/transcriber.py` | **Penanganan Audio Kosong / Tidak Jelas:** Bila audio kosong, terlalu pendek, tidak ada segmen bicara pada VAD, atau hasil transkripsi kosong/tidak terbaca, modul mengembalikan status terstruktur (bukan string acak) agar sistem meminta operator mengulang perintah tanpa mengirim sinyal ke Pixhawk. | Sesuai Bab 2.4 Proposal: tidak memicu panggilan NLP maupun instruksi drone saat audio kosong/noise. |
| **FR-TTS-01** | `tts/kokoro_local.py` | **TTS Utama Lokal & Pre-Caching RAM:** Menggunakan **Kokoro-82M (ONNX)** sebagai mesin TTS lokal utama yang dikonfigurasi pada proposal, dilengkapi mekanisme **RAM pre-cache** saat inisialisasi untuk frasa konfirmasi rutin agar respon terdengar seketika. | Frasa yang terdaftar di *pre-cache* langsung dikembalikan dari memori tanpa inferensi ulang; hasil sintesis tersedia sebagai buffer audio standar. |
| **FR-TTS-02** | `tts/edge_fallback.py` | **TTS Fallback Otomatis (`edge-TTS`):** Apabila Kokoro-82M gagal inferensi, mengalami galat bahasa/G2P, atau belum mendukung teks Bahasa Indonesia target (lihat Bagian 5), `audio_io.py` otomatis beralih (*fallback*) ke **edge-TTS** (suara `id-ID-GadisNeural` / `id-ID-ArdiNeural`) serta menandai hasil agar balasan teks Telegram tetap dikirim. | Kegagalan pada mesin TTS utama tidak menghentikan sistem; fallback menghasilkan audio atau minimal sinyal fallback teks tanpa crash. |
| **FR-TTS-03** | `audio_io.py` | **Format Output Audio Dua Moda:** Menghasilkan keluaran TTS yang dapat dikonsumsi oleh jalur Telegram *call* (stream/buffer PCM `48 kHz` `int16` untuk `py-tgcalls` atau berkas WAV/OGG/MP3) maupun balasan pesan suara jika diperlukan. | Sampel `24 kHz` dari Kokoro maupun stream `.mp3` dari `edge-tts` berhasil dikonversi ke format tujuan tanpa kegagalan playback. |
| **FR-ASYNC-01** | Seluruh Paket | **Eksekusi Non-Blocking di Loop `asyncio`:** Operasi CPU-bound (inferensi VAD per segmen panjang, STT lokal, dan sintesis Kokoro ONNX) serta *resampling* dijalankan tanpa memblokir *event loop* utama (`asyncio.to_thread` / worker executor terpisah) sehingga eksekusi MAVLink dan TTS tetap berjalan sejajar. | Proses STT/TTS tidak membekukan *heartbeat* Pixhawk maupun handler pesan masuk Telegram. |

---

### 3.2 Non-Functional Requirements (`NFR`)

| ID | Aspek | Target / Batasan Perancangan |
| :--- | :--- | :--- |
| **NFR-01** | **Lingkungan Target & Bahasa** | Bahasa pemrograman wajib **Python** (`>= 3.10`, disarankan `3.11`/`3.12` untuk kompatibilitas wheel ARM64) berjalan pada **Raspberry Pi 5** dengan OS 64-bit (**`aarch64` / ARM64**) agar seluruh wheel resmi `onnxruntime`, `av`, dan STT lokal tersedia tanpa kompilasi manual berat. |
| **NFR-02** | **Efisiensi Dependensi & Memori** | Hindari menarik paket `torch` / `torchaudio` penuh hanya untuk VAD jika dapat dijalankan murni lewat **`onnxruntime`** (`CPUExecutionProvider`) + **`numpy`**. Batasi jejak RAM model STT + VAD + TTS + *pre-cache* audio rutin agar nyaman berjalan bersamaan di Raspberry Pi 5. |
| **NFR-03** | **Target Latensi Interaksi** | - Deteksi akhir bicara VAD (`min_silence_duration_ms`): **350–450 ms** (jendela analisis `32 ms` / `512` sampel @ `16 kHz`).<br>- Frasa *pre-cache* RAM: pengembalian buffer **< 10 ms**.<br>- Jalur suara tidak boleh menahan atau menunda aktuasi perintah MAVLink ke Pixhawk (dijalankan sejajar via `asyncio`). |
| **NFR-04** | **Keandalan & Isolasi Kegagalan** | Kegagalan jaringan internet pada `edge-TTS` atau error file/dekoder audio rusak wajib tertangkap (*exception handling* eksplisit), tercatat di log, dan mengembalikan status aman tanpa menjatuhkan proses `main.py` maupun koneksi drone. |
| **NFR-05** | **Kesiapan Evaluasi & Uji Tanpa Hardware** | Setiap submodul (`vad.py`, `transcriber.py`, `audio_io.py`) harus dapat diuji di desktop/RPi 5 secara terisolasi menggunakan berkas audio uji (`.wav`/`.ogg`) dan *mock* stream PCM tanpa memerlukan unit drone/Pixhawk maupun koneksi panggilan Telegram aktif. |
| **NFR-06** | **Observabilitas Latensi** | Setiap tahap utama (`decode`, `vad_segment`, `stt_transcribe`, `tts_synthesize`, dan status `cache_hit` / `fallback_used`) wajib menyediakan metadata durasi pemrosesan (dalam ms) untuk kebutuhan analisis latensi pada Tahap 4 demonstrasi UTS. |

---

## 4. Rancangan Struktur Modul & Kontrak Data

### 4.1 Standar Format Audio Internal & Batas I/O

| Titik Antarmuka | Format Data | Sample Rate | Kanal | Tipe / Skala |
| :--- | :--- | :--- | :--- | :--- |
| Input *Voice Note* Telegram | Berkas/bytes `.ogg` (Opus) / `.wav` / `.mp3` | Bervariasi (umumnya 48 kHz untuk Opus Telegram) | Mono / Stereo | Kontainer terkompresi |
| Input *Call Stream* (`py-tgcalls` / `ntgcalls`) | Raw PCM `bytes` | `48000 Hz` | Mono (1 ch) | `int16` little-endian |
| **Standar Internal `telegram_audio`** (VAD & STT) | `numpy.ndarray` 1D | **`16000 Hz`** | Mono | `np.float32`, ternormalisasi `[-1.0, 1.0]` |
| Output Mentah Kokoro-82M (`kokoro-onnx`) | `numpy.ndarray` 1D | `24000 Hz` | Mono | `np.float32` |
| Output Mentah `edge-tts` | Stream/bytes `.mp3` | Umumnya `24000 Hz` (terkompresi) | Mono | MP3 stream |
| Output Siap Putar ke Call (`telegram_client`) | Raw PCM `bytes` / stream | `48000 Hz` | Mono | `int16` little-endian (atau WAV/OGG bila untuk voice note) |

### 4.2 Tanggung Jawab Tiap Berkas

1. **`telegram_audio/stt/vad.py`** *(rekan tim)*
   - Membungkus sesi `onnxruntime.InferenceSession` untuk model `silero_vad.onnx` (atau wrapper `silero-vad` mode ONNX) dengan provider `CPUExecutionProvider`.
   - Menampung *ring buffer* / akumulator chunk `512` sampel (`16000 Hz`), menjaga state LSTM internal, dan menerapkan logika *hysteresis* (`threshold`, `min_speech_duration_ms`, `min_silence_duration_ms` ~350–450 ms, `speech_pad_ms`, serta `max_speech_duration_s` untuk mencegah segmen tak berujung saat noise konstan).
   - Mengekspos antarmuka pemrosesan frame-by-frame (`process_chunk(chunk_f32) -> Optional[np.ndarray]`) dan `flush()` / `reset()`.

2. **`telegram_audio/stt/transcriber.py`** *(rekan tim)*
   - Membungkus inisialisasi model STT lokal ringan (memuat model sekali saat startup agar tidak *cold-start* setiap perintah).
   - Mengekspos metode `transcribe(audio_16k_f32: np.ndarray, language: str = "id")` yang mengembalikan struktur hasil (mis. `text`, `is_empty`, `confidence`/`avg_logprob` bila tersedia, `duration_ms`, `engine`).
   - Melakukan sanitasi hasil (trim whitespace, deteksi output kosong/halusinasi noise pendek) sebelum diserahkan kembali ke `audio_io.py` / `main.py`.

3. **`telegram_audio/audio_io.py`** *(branch ini)*
   - Menjadi titik masuk tunggal (*facade*) paket `telegram_audio` bagi `main.py` dan `telegram_client.py`.
   - Memakai `utils/audio_converter.py` (rekan tim) untuk decode/resampling, lalu mengoordinasikan aliran:
     - `decode_voice_file(...)` -> array `16 kHz` `float32` -> langsung ke `transcriber.py`.
     - `push_call_pcm_chunk(pcm_48k_s16)` -> resample ke `16 kHz` `float32` -> masuk `vad.py` -> bila segmen selesai, kirim ke `transcriber.py`.
   - Mengelola **TTS 2 tingkat + RAM pre-cache**:
     - Memuat kamus frasa rutin ke memori saat startup (mis. konfirmasi siap, pesan minta ulang saat audio kosong, konfirmasi berhenti/mendarat).
     - Mengoordinasikan jalur utama **`tts/kokoro_local.py`** (Kokoro-82M ONNX) dan otomatis berpindah ke **`tts/edge_fallback.py`** (`edge-TTS`) saat Kokoro gagal atau tidak kompatibel dengan bahasa teks input.
     - Mengonversi output TTS ke format yang dibutuhkan pemanggil (`48 kHz` `int16` PCM bytes atau path/bytes WAV/OGG) dan mengeksekusi tugas berat lewat `await asyncio.to_thread(...)`.

4. **`telegram_audio/tts/kokoro_local.py`** *(branch ini)*
   - Membungkus `kokoro-onnx` (model `kokoro-v1.0.onnx` + `voices-v1.0.bin`) dan memuatnya sekali saat startup.
   - Menyediakan sintesis teks -> array `24 kHz` `float32`, termasuk *pre-cache* RAM untuk frasa konfirmasi rutin.
   - Mengembalikan status gagal yang jelas (mis. bahasa tidak didukung) agar `audio_io.py` dapat beralih ke fallback.

5. **`telegram_audio/tts/edge_fallback.py`** *(branch ini)*
   - Membungkus `edge-tts` (`id-ID-GadisNeural` / `id-ID-ArdiNeural`) sebagai TTS cadangan berbasis jaringan.
   - Mengembalikan stream/bytes MP3 beserta sinyal `fallback_used` agar balasan teks Telegram tetap dikirim.
   - Menangani kegagalan jaringan tanpa menaikkan exception ke `main.py`.

6. **`telegram_audio/utils/audio_converter.py`** *(rekan tim)*
   - Menyediakan fungsi konversi bersama untuk `audio_io.py`: decode voice note/call ke `16 kHz` mono `float32`, serta konversi output TTS (`24 kHz` / MP3) ke `48 kHz` `int16` PCM.
   - `audio_io.py` memanggil modul ini dan tidak menduplikasi logika decode/resample.

---

## 5. Catatan Risiko Teknis & Keputusan Awal yang Perlu Disepakati Tim

Berdasarkan verifikasi dokumentasi resmi masing-masing library terhadap spesifikasi pada Proposal UTS, terdapat **5 temuan teknis penting** yang perlu diputuskan sebelum penulisan kode implementasi penuh:

1. **Bahasa Indonesia pada Kokoro-82M (`kokoro-onnx`) [Risiko Kritis] — branch ini:**
   - Dokumentasi resmi model upstream **`hexgrad/Kokoro-82M` (v1.0)** menyatakan model ini hanya mendukung 8/9 bahasa utama (Inggris AS/UK, Spanyol, Prancis, Hindi, Italia, Jepang, Mandarin, Portugis Brasil) dan **belum mendukung Bahasa Indonesia secara native**. Walaupun `espeak-ng` mendukung G2P `id`, bobot akustik Kokoro tidak dilatih pada fonem Bahasa Indonesia.
   - **Pilihan Mitigasi:**
     - *Opsi A (Tetap sesuai nama proposal):* Gunakan Kokoro-82M ONNX khusus untuk frasa singkat beraksen/berbahasa Inggris (*pre-cache* RAM) bila disetujui dosen, sementara kalimat umpan balik Bahasa Indonesia dari Haiku 5.5 dialihkan/di-fallback ke **`edge-TTS`** (`id-ID-GadisNeural` / `id-ID-ArdiNeural`).
     - *Opsi B (TTS Lokal Bahasa Indonesia murni offline):* Evaluasi **`piper-tts`** dengan model resmi Bahasa Indonesia **`id_ID-news_tts-medium`** (`22.05 kHz` ONNX) sebagai alternatif/pengganti Kokoro-82M apabila demo wajib memakai suara lokal offline Bahasa Indonesia penuh.

2. **Pilihan Mesin STT Lokal Ringan di Raspberry Pi 5 — rekan tim:**
   - Proposal menyebut *"STT lokal ringan pada Raspberry Pi 5"* tanpa mengunci satu paket spesifik. Kandidat utama yang mendukung Bahasa Indonesia (`language="id"`) di ARM64 adalah **`faster-whisper`**, **`pywhispercpp`**, dan **`sherpa-onnx` (model Whisper ONNX)**.
   - Perlu pengujian *benchmark* singkat (ukuran model `tiny` vs `base` terkuantisasi `int8`, konsumsi RAM, dan *Real-Time Factor* / RTF pada CPU RPi 5) untuk memastikan akurasi perintah Bahasa Indonesia tetap memadai dengan latensi rendah. *(Catatan: jika memilih `sherpa-onnx`, gunakan model Whisper ONNX dan **bukan** SenseVoice standar karena SenseVoice tidak mendukung Bahasa Indonesia).*

3. **Menghindari Dependensi PyTorch (`torch`) pada Silero VAD — rekan tim:**
   - Paket PyPI `silero-vad` secara historis menarik `torch` kecuali diatur khusus atau langsung menjalankan berkas `silero_vad.onnx` via `onnxruntime` + `numpy`. Untuk menjaga jejak instalasi ringan di RPi 5, disarankan menjalankan **`silero_vad.onnx`** langsung melalui **`onnxruntime`** (atau memakai `silero-vad[onnx-cpu]` jika lingkungan RPi 5 memadai).

4. **Pencegahan *Audio Feedback Loop* / Echo pada Panggilan Dua Arah — integrasi:**
   - Pada moda `call command`, suara TTS yang diputar bot ke dalam Group Voice Chat tidak boleh masuk kembali ke pipeline `vad.py` -> `transcriber.py`. Diperlukan mekanisme *gating*/*muting* sementara selama bot memutar TTS (atau pemisahan *participant stream* pada level `py-tgcalls` / `telegram_client.py`) dengan tetap memberi pengecualian/opsi *barge-in* bila diperlukan untuk perintah darurat.

5. **Penyelarasan Struktur Modul & Pemilihan MTProto Client untuk `py-tgcalls` — rekan tim:**
   - `py-tgcalls` v2 (`ntgcalls`) secara resmi mendukung **Pyrogram**, **Telethon**, dan **Hydrogram**. Jika `telegram_client.py` memakai fork terbaru seperti **Kurigram**, perlu diuji lebih awal apakah objek kliennya kompatibel langsung dengan konstruktor `PyTgCalls(...)`, atau lebih aman menggunakan **Telethon** / **Hydrogram** yang tercantum resmi pada dokumentasi `py-tgcalls`.

---

## 6. Daftar Library & Tautan Dokumentasi Web Resmi

### 6.1 Library Inti Paket `telegram_audio/`

> **Pemilik:** baris VAD/STT/klien Telegram adalah dependensi modul rekan tim; baris TTS dan output audio adalah dependensi branch ini; `onnxruntime` dan `numpy` dipakai bersama.

| Komponen / Submodul | Nama Library (PyPI) | Peran dalam Sistem | Dokumentasi Web Resmi & Repositori | Catatan Teknis & ARM64 (RPi 5) |
| :--- | :--- | :--- | :--- | :--- |
| **Runtime ONNX** (`vad.py`, TTS lokal) | `onnxruntime` | Mesin inferensi CPU ringan untuk model `.onnx` (Silero VAD, Kokoro-82M, atau Piper/Sherpa). | - Docs: [onnxruntime.ai](https://onnxruntime.ai/)<br>- Python Guide: [Get Started with Python](https://onnxruntime.ai/docs/get-started/with-python.html)<br>- GitHub: [microsoft/onnxruntime](https://github.com/microsoft/onnxruntime)<br>- PyPI: [pypi.org/project/onnxruntime](https://pypi.org/project/onnxruntime/) | Wajib menggunakan OS **64-bit (`aarch64`)** di Raspberry Pi 5 agar wheel resmi dari PyPI langsung terpasang (`CPUExecutionProvider`). |
| **Voice Activity Detection** (`stt/vad.py`) | `silero-vad` *(atau langsung model `silero_vad.onnx` + `onnxruntime`)* | Deteksi segmen bicara *real-time* pada aliran audio `16 kHz` dengan ambang kesenyapan ~350–450 ms. | - GitHub: [snakers4/silero-vad](https://github.com/snakers4/silero-vad)<br>- Wiki & Streaming Docs: [Silero VAD Wiki](https://github.com/snakers4/silero-vad/wiki)<br>- PyPI: [pypi.org/project/silero-vad](https://pypi.org/project/silero-vad/) | Menerima `8000`/`16000 Hz`. Pada `16 kHz`, wajib memakai chunk **`512`**, `1024`, atau `1536` sampel (`512` sampel = `32 ms`). Pertimbangkan mode ONNX tanpa `torch` (`silero-vad[onnx-cpu]` atau inferensi langsung). |
| **STT Lokal — Opsi A (Kandidat)** (`stt/transcriber.py`) | `faster-whisper` *(berbasis CTranslate2)* | Transkripsi Whisper terkuantisasi (`int8`) langsung dari `np.ndarray` `16 kHz` `float32` dengan `language="id"`. | - GitHub: [SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper)<br>- PyPI: [pypi.org/project/faster-whisper](https://pypi.org/project/faster-whisper/)<br>- Engine: [OpenNMT/CTranslate2](https://github.com/OpenNMT/CTranslate2) | Sangat cepat dengan `compute_type="int8"`; perhatikan kompatibilitas versi Python (umumnya hingga Python 3.12 untuk wheel CTranslate2 siap pakai). |
| **STT Lokal — Opsi B (Kandidat)** (`stt/transcriber.py`) | `pywhispercpp` *(binding `whisper.cpp`)* | Inferensi C/C++ GGML hemat RAM pada CPU ARM64 untuk model Whisper (`tiny`/`base`/`small`, `language="id"`). | - Docs: [absadiki.github.io/pywhispercpp](https://absadiki.github.io/pywhispercpp/)<br>- GitHub: [absadiki/pywhispercpp](https://github.com/absadiki/pywhispercpp)<br>- PyPI: [pypi.org/project/pywhispercpp](https://pypi.org/project/pywhispercpp/) | Jejak memori sangat rendah & tersedia dukungan ARM melalui PyPI / `piwheels`; membutuhkan `ffmpeg` sistem untuk beberapa jalur input file. |
| **STT Lokal — Opsi C (Kandidat)** (`stt/transcriber.py`) | `sherpa-onnx` | Framework ASR offline berbasis `onnxruntime` yang dioptimalkan untuk SBC/Raspberry Pi (gunakan varian Whisper ONNX untuk `id`). | - Docs: [k2-fsa.github.io/sherpa/onnx](https://k2-fsa.github.io/sherpa/onnx/)<br>- GitHub: [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)<br>- PyPI: [pypi.org/project/sherpa-onnx](https://pypi.org/project/sherpa-onnx/) | Tidak memakai PyTorch sama sekali (berbasis `onnxruntime`); pastikan memakai model **Whisper ONNX** dengan `language="id"`, bukan SenseVoice. |
| **TTS Utama Proposal** (`tts/kokoro_local.py`) | `kokoro-onnx` *(model `hexgrad/Kokoro-82M`)* | Sintesis suara lokal ONNX dengan *pre-cache* RAM pada RPi 5 (output `24 kHz` `float32`). | - GitHub: [thewh1teagle/kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx)<br>- Releases (`.onnx`/`.bin`): [kokoro-onnx Releases](https://github.com/thewh1teagle/kokoro-onnx/releases)<br>- PyPI: [pypi.org/project/kokoro-onnx](https://pypi.org/project/kokoro-onnx/)<br>- Model Card: [hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) | **Perhatian:** Model resmi v1.0 tidak mendukung Bahasa Indonesia secara native (lihat Bagian 5). Memerlukan berkas `kokoro-v1.0.onnx` dan `voices-v1.0.bin` serta front-end G2P (mis. `misaki` / `espeak-ng`). |
| **TTS Alternatif Lokal Indonesia** *(Evaluasi jika wajib full offline `id`)* | `piper-tts` (`OHF-Voice/piper1-gpl`) | Kandidat alternatif TTS ONNX lokal ringan yang memiliki model resmi Bahasa Indonesia (`id_ID-news_tts-medium`). | - GitHub: [OHF-Voice/piper1-gpl](https://github.com/OHF-Voice/piper1-gpl)<br>- PyPI: [pypi.org/project/piper-tts](https://pypi.org/project/piper-tts/)<br>- Model Indonesia: [rhasspy/piper-voices (`id_ID`)](https://huggingface.co/rhasspy/piper-voices/tree/main/id/id_ID/news_tts/medium)<br>- Sampel: [Piper Samples (`id_ID`)](https://rhasspy.github.io/piper-samples/#id_ID-news_tts-medium) | Berjalan ringan di Raspberry Pi melalui ONNX dengan output `22050 Hz`; dicatat sebagai opsi teknis bila tim memutuskan mengganti/mendampingi Kokoro untuk teks Bahasa Indonesia offline. |
| **TTS Cadangan / Fallback** (`tts/edge_fallback.py`) | `edge-tts` | Layanan TTS neural online gratis tanpa API key sebagai cadangan (*fallback*) Kokoro dan penyedia suara Bahasa Indonesia (`id-ID-GadisNeural` / `id-ID-ArdiNeural`). | - GitHub: [rany2/edge-tts](https://github.com/rany2/edge-tts)<br>- PyPI: [pypi.org/project/edge-tts](https://pypi.org/project/edge-tts/) | Mendukung `asyncio` (`Communicate(...).stream()`); menghasilkan audio MP3 yang perlu didekode jika dikirim sebagai PCM `48 kHz` ke panggilan. Memerlukan koneksi internet aktif. |
| **Decode Kontainer & Resampling** (`utils/audio_converter.py`) | `av` (PyAV) & `soxr` *(opsional pendamping: `soundfile`)* | Decode `.ogg`/Opus (*voice note*) dan `.mp3` (`edge-tts`) secara in-memory via `av`, serta *resampling* cepat `48 kHz <-> 24 kHz <-> 16 kHz` via `av.AudioResampler` atau `soxr`. | - PyAV Docs: [pyav.org](https://pyav.org/)<br>- PyAV GitHub: [PyAV-Org/PyAV](https://github.com/PyAV-Org/PyAV) \| PyPI: [av](https://pypi.org/project/av/)<br>- SoXR Docs: [python-soxr.readthedocs.io](https://python-soxr.readthedocs.io) \| GitHub: [dofuuz/python-soxr](https://github.com/dofuuz/python-soxr) \| PyPI: [soxr](https://pypi.org/project/soxr/)<br>- SoundFile Docs: [python-soundfile.readthedocs.io](https://python-soundfile.readthedocs.io/) \| PyPI: [soundfile](https://pypi.org/project/soundfile/) | Menggunakan `PyAV` menghindari *overhead* spawning subproses `ffmpeg` berulang untuk tiap frame/pesan suara. `soxr` unggul untuk konversi sample-rate array NumPy berlatensi rendah & mode streaming. |
| **Buffer Audio & Konkurensi** | `numpy` & Python `asyncio` (Stdlib) | Representasi array PCM `float32`/`int16` serta orkestrasi non-blocking (`asyncio.to_thread`, `Queue`, `Lock`). | - NumPy Docs: [numpy.org/doc/stable](https://numpy.org/doc/stable/)<br>- Python `asyncio`: [docs.python.org/3/library/asyncio.html](https://docs.python.org/3/library/asyncio.html) | Standar industri Python; memastikan kontrak data seragam antar `audio_io.py`, `vad.py`, dan `transcriber.py`. |

### 6.2 Library Penghubung di Lapisan Telegram Client — rekan tim (Referensi Kontrak I/O)

Meski implementasi klien Telegram tidak berada di berkas-berkas `telegram_audio/`, `audio_io.py` wajib kompatibel dengan ekosistem MTProto + WebRTC Call berikut:

| Komponen Penghubung | Nama Library (PyPI) | Peran Antarmuka ke `telegram_audio` | Dokumentasi Web Resmi & Repositori |
| :--- | :--- | :--- | :--- |
| **Streaming Audio Group Voice Chat / Call** | `py-tgcalls` & `ntgcalls` | Mengirim & menerima aliran audio PCM (`48 kHz`, `int16`) secara real-time pada panggilan Telegram melalui WebRTC C++. | - Docs: [pytgcalls.github.io](https://pytgcalls.github.io/)<br>- GitHub PyTgCalls: [pytgcalls/pytgcalls](https://github.com/pytgcalls/pytgcalls) \| PyPI: [py-tgcalls](https://pypi.org/project/py-tgcalls/)<br>- GitHub NTgCalls: [pytgcalls/ntgcalls](https://github.com/pytgcalls/ntgcalls) \| PyPI: [ntgcalls](https://pypi.org/project/ntgcalls/) |
| **Telegram MTProto Client** *(Kandidat untuk `telegram_client.py`)* | `telethon` *(atau `kurigram` / `pyrogram`)* | Login userbot/client MTProto, cek *user whitelist*, menerima pesan teks, mengunduh *voice note* `.ogg`, dan menjadi klien dasar bagi `PyTgCalls`. | - Telethon Docs: [docs.telethon.dev](https://docs.telethon.dev/) \| Repo: [Lonami/Telethon (Codeberg)](https://codeberg.org/Lonami/Telethon) / [GitHub Mirror](https://github.com/LonamiWebs/Telethon)<br>- Kurigram Docs: [docs.kurigram.icu](https://docs.kurigram.icu/) \| GitHub: [kurigram-org/kurigram](https://github.com/kurigram-org/kurigram) \| PyPI: [kurigram](https://pypi.org/project/kurigram/)<br>- Pyrogram Docs *(unmaintained)*: [docs.pyrogram.org](https://docs.pyrogram.org/) \| GitHub: [pyrogram/pyrogram](https://github.com/pyrogram/pyrogram) |

---

## 7. Rencana Verifikasi Awal Sebelum Integrasi Penuh

1. **Uji Lingkungan ARM64 RPi 5:** Pastikan `uname -m` menghasilkan `aarch64`, versi Python `>= 3.10`, dan `import onnxruntime, av, numpy, edge_tts` berhasil tanpa fallback ke build sumber yang berat.
2. **Uji `stt/vad.py` (rekan tim):** Umpankan rekaman ucapan perintah ber-jeda (`.wav` `16 kHz`) sebagai stream chunk `512` sampel (`32 ms`), verifikasi pemotongan segmen pada ambang kesenyapan ~400 ms dan pengabaian audio diam/noise murni.
3. **Uji `stt/transcriber.py` (rekan tim):** Uji akurasi & waktu transkripsi (*RTF*) untuk kalimat perintah Bahasa Indonesia alami dan kata darurat 1–2 kata (`stop`, `berhenti`, `hover`, `land`) baik dari berkas *voice note* `.ogg` maupun segmen output `vad.py`.
4. **Uji `audio_io.py` (TTS & Fallback, branch ini):** Verifikasi *cache hit* frasa rutin di RAM, konversi hasil audio ke `48 kHz` `int16` PCM, dan simulasi kegagalan TTS utama untuk memastikan peralihan otomatis ke `edge-tts` (`id-ID-GadisNeural`) berjalan tanpa memblokir `asyncio` event loop.
