# NLPVoice-C-Drone

Sistem kendali drone laboratorium berbasis **Voice Recognition** dan **Natural Language Processing (NLP)** menggunakan Python pada **Raspberry Pi 5** yang terhubung ke mikrokontroler **Pixhawk** via protokol **MAVLink**.

Proyek ini disusun untuk memenuhi mata kuliah **Praktikum Pemrograman Dasar** — Prodi Informatika, Institut Teknologi Nasional (ITENAS) Bandung (2026).

---

## Arsitektur Singkat

1. **Antarmuka Operator:** Telegram Client / Userbot (MTProto) mendukung *text command*, *voice chat command*, dan *call command*.
2. **Audio I/O (`audio_io.py`):** Silero VAD + STT lokal ringan, serta TTS dua tingkat (**Kokoro-82M ONNX** + *fallback* **edge-TTS**).
3. **NLP & Fast-Path (`nlp_haiku.py`):** Jalur cepat lokal untuk perintah darurat (`stop`, `hover`, `land`) dan **Cloud API Haiku 5.5** untuk menerjemahkan bahasa alami menjadi JSON terstruktur.
4. **Guardrail (`command_validator.py`):** Memvalidasi aksi (`takeoff`, `move`, `rotate`, `hover`, `land`) dan batas aman parameter ruang laboratorium.
5. **Eksekusi Drone (`drone_controller.py`):** Mengirim instruksi MAVLink ke Pixhawk.

---

## Tim Pelaksana

| Nama | NRP | Divisi & Modul |
| :--- | :--- | :--- |
| Adika Faza Athallah | 152025013 | Ketua Kelompok / Arsitektur & Orkestrasi (`main.py`) |
| Fathan Khairun Ilham | 152025004 | Integrasi Pixhawk–RPi 5 & Pengujian (`drone_controller.py`) |
| Akhdan Ibrahim | 152025065 | Pemrosesan NLP Haiku 5.5 & Validasi (`nlp_haiku.py`, `command_validator.py`) |
| Alfajri Tegar Perdana | 152025072 | Telegram Client & Audio I/O (`telegram_client.py`, `audio_io.py`) |

---

## Dokumentasi

Detail arsitektur, kontrak skema JSON, dan aturan *guardrail* dapat dilihat pada [docs/referensi_arsitektur.md](docs/referensi_arsitektur.md).
