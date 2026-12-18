# Divisi Pemrosesan NLP & Validasi (`NLPVoice-C-Drone`)

**Penanggung Jawab:** Akhdan Ibrahim (152025065)  
**Branch:** `Akhdan/nlp_voice`

Modul ini bertugas sebagai **otak penerjemah** dan **filter keamanan (*guardrail*)** pada sistem kendali drone laboratorium berbasis suara & AI: menerima teks perintah operator, mengubahnya menjadi instruksi JSON terstruktur via **Cloud API Haiku 5.5**, lalu memvalidasi keamanannya sebelum diteruskan ke mikrokontroler **Pixhawk**.

---

## Modul yang Dikelola

### 1. `nlp_haiku.py` — Pemrosesan Bahasa Alami
* Mengelola autentikasi `ANTHROPIC_API_KEY` dan client `AsyncAnthropic` (`timeout=4.0` detik, `max_retries=1`).
* Menerjemahkan perintah Bahasa Indonesia/Inggris santai menjadi JSON murni (`action`, `params`, `reply`) menggunakan `SYSTEM_PROMPT` yang ringkas.
* Membersihkan bungkus markdown pada output AI (`_clean_and_parse_json`).
* Menangani *timeout* / gangguan koneksi / error JSON dengan mengembalikan aksi aman **`hover`** agar drone tetap diam di tempat.

### 2. `command_validator.py` — Filter Keamanan (*Guardrail*)
* Memverifikasi `action` terhadap daftar aksi yang diizinkan (`takeoff`, `move`, `rotate`, `hover`, `land`) dan menolak `unknown`.
* Memastikan parameter berada dalam batas aman ruang laboratorium:
  * **`takeoff`**: `altitude` antara `0.5` – `2.5` meter (default `1.0` m).
  * **`move`**: `direction` (`up`, `down`, `left`, `right`, `forward`, `backward`) dan `distance` antara `0.2` – `3.0` meter (default `1.0` m).
  * **`rotate`**: `direction` (`cw`, `ccw`) dan `angle` antara `1` – `360` derajat (default `90`°).
* Mengembalikan format penolakan standar (`valid: False`, `action: "rejected"`, `reply: <alasan>`) jika perintah tidak valid atau melebihi batas aman.

---

## Referensi Teknis

Kontrak skema JSON, alur integrasi antar-modul, dan aturan *guardrail* selengkapnya dapat dilihat pada [docs/referensi_arsitektur.md](docs/referensi_arsitektur.md).
