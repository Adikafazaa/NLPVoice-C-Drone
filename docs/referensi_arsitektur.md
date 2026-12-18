# Dokumentasi Teknis & Referensi Sistem (`NLPVoice-C-Drone`)

Dokumen ini merupakan acuan teknis terpadu bagi seluruh tim pengembang untuk proyek **Integrasi Voice Recognition & Artificial Intelligence pada Drone**, mencakup arsitektur sistem (termasuk *Dashboard Telemetry*), alur pemanggilan antar-modul Python, kontrak skema data JSON, dan parameter validasi keamanan.

---

## 1. Gambaran Umum Arsitektur Sistem

Sistem berjalan menggunakan arsitektur *pipeline* hibrida *edge–cloud* berbasis Python (`asyncio`) yang menghubungkan antarmuka Telegram, pemrosesan audio dan AI NLP, *guardrail* keamanan, mikrokontroler penerbangan **Pixhawk** (protokol MAVLink), serta antarmuka web **Dashboard Telemetry** secara *real-time*.

```text
+-------------------------------------------------------------------+
| OPERATOR (HP / Laptop)                                            |
| - Telegram Client (Text / Voice Note / Group Voice Call)          |
| - Browser Web (Akses Dashboard Telemetry Live)                    |
+---------------------------------+---------------------------------+
                                  | Internet / Wi-Fi Lokal
                                  v
+-------------------------------------------------------------------+
| COMPANION COMPUTER: Raspberry Pi 5 (Python Asyncio)               |
|                                                                   |
|  [telegram_client.py] <---> [audio_io.py] (Silero VAD + STT/TTS)  |
|          |                                                        |
|          v                                                        |
|      [main.py] ----(Fast-Path: stop/land)----+                    |
|          |                                   |                    |
|          v (Normal Command)                  v                    |
|    [nlp_haiku.py] ---> [command_validator.py]                     |
|                              |                                    |
|              +---------------+---------------+                    |
|              v                               v                    |
|    [drone_controller.py]          [telemetry_dashboard.py]        |
+--------------+-------------------------------+--------------------+
               | Serial / UART (MAVLink)       | WebSocket / HTTP
               v                               v
+-----------------------------+  +----------------------------------+
| FLIGHT CONTROLLER: Pixhawk  |  | WEB DASHBOARD TELEMETRY          |
| (Aktuasi Motor & Sensor)    |  | (Status Drone & Log NLP Live)    |
+-----------------------------+  +----------------------------------+
```

### Struktur Direktori Repositori
```text
NLPVoice-C-Drone/
├── docs/
│   └── PROJECT_REFERENCE.md        # Dokumen acuan teknis terpadu
├── tests/
│   ├── test_nlp.py                 # Unit test modul NLP Haiku 5.5
│   └── test_validator.py           # Unit test modul Guardrail Validator
├── main.py                         # Orkestrator utama & Fast-Path
├── telegram_client.py              # Koneksi MTProto & Group Voice Call
├── audio_io.py                     # Silero VAD, STT, & TTS Kokoro/edge-TTS
├── nlp_haiku.py                    # Integrasi Cloud API Haiku 5.5
├── command_validator.py            # Guardrail & batas aman ruang lab
├── drone_controller.py             # Komunikasi serial MAVLink Pixhawk
├── telemetry_dashboard.py          # Web server FastAPI + WebSocket telemetri
├── requirements.txt                # Daftar dependensi Python
├── .env.example                    # Template environment variables
└── .gitignore                      # Pengecualian file sensitif (.env, .venv)
```

### Pembagian Tanggung Jawab Tim
| Modul / File | Penanggung Jawab (PIC) | Fokus Tanggung Jawab |
| :--- | :--- | :--- |
| `main.py` & `telemetry_dashboard.py` | **Adika Faza Athallah** (152025013) | Orkestrasi `asyncio`, jalur darurat *Fast-Path*, dan *Dashboard Telemetry* web. |
| `drone_controller.py` | **Fathan Khairun Ilham** (152025004) | Koneksi serial MAVLink Pixhawk, pembacaan sensor, dan uji terbang. |
| `nlp_haiku.py` & `command_validator.py` | **Akhdan Ibrahim** (152025065) | Pemrosesan NLP *Cloud API Haiku 5.5* ke JSON dan filter batas aman lab. |
| `telegram_client.py` & `audio_io.py` | **Alfajri Tegar Perdana** (152025072) | Telegram MTProto, *Group Voice Chat*, *Silero VAD*, STT, dan TTS dua tingkat. |

---

## 2. Spesifikasi Modul & Mekanisme Pemanggilan Antar-Program

Bagian ini merinci fungsi utama setiap modul Python, modul mana yang memanggilnya, metode pemanggilannya (*async*, *sync*, atau *callback*), serta masukan dan keluarannya.

### 2.1 `main.py` — Orkestrator Utama Sistem
* **Fungsi Utama:** Titik masuk (*entry point*) program yang menjalankan seluruh layanan secara konkuren di dalam satu *event loop* `asyncio`, menyaring perintah darurat jalur cepat (*Fast-Path*), serta menghubungkan alur data dari input pengguna hingga aktuasi *drone* dan *dashboard*.
* **Cara Dijalankan:** Dieksekusi langsung melalui terminal (`python3 main.py`).
* **Mekanisme Koordinasi:**
  1. Menjalankan *background task* untuk server web (`telemetry_dashboard.start_server()`) dan *polling* sensor Pixhawk (`drone_controller.telemetry_loop()`) menggunakan `asyncio.create_task()`.
  2. Mendaftarkan fungsi *callback* `handle_command()` ke dalam `telegram_client.py`.

```python
# Ringkasan Alur Eksekusi di dalam main.py
async def handle_command(chat_id: int, raw_input, input_type: str):
    # 1. Konversi audio ke teks jika input berupa suara
    user_text = await audio_io.speech_to_text(raw_input) if input_type == "voice" else raw_input

    # 2. Jalur cepat darurat (Fast-Path) tanpa menunggu latensi Cloud AI
    if user_text.strip().lower() in {"stop", "berhenti", "land", "mendarat"}:
        action = "land" if "land" in user_text.lower() or "mendarat" in user_text.lower() else "hover"
        raw_intent = {"action": action, "params": {}, "reply": "Perintah darurat dijalankan."}
    else:
        raw_intent = await nlp_haiku.parse_command(user_text)

    # 3. Validasi keamanan parameter
    validated_cmd = command_validator.validate_command(raw_intent)

    # 4. Eksekusi ke Pixhawk, kirim umpan balik TTS/chat, dan perbarui Dashboard secara paralel
    await asyncio.gather(
        drone_controller.execute(validated_cmd) if validated_cmd["valid"] else asyncio.sleep(0),
        telegram_client.send_feedback(chat_id, validated_cmd["reply"]),
        telemetry_dashboard.broadcast_log(user_text, validated_cmd)
    )
```

### 2.2 `telegram_client.py` — Antarmuka Telegram (MTProto)
* **Fungsi Utama:** Mengelola sesi akun Telegram (*Userbot/Client*), memverifikasi ID pengirim (*user whitelist*), menerima pesan teks, mengunduh *voice note*, mengalirkan audio dua arah pada *Group Voice Chat*, serta mengirim balasan teks dan suara TTS.
* **Dipanggil Oleh:** `main.py`.
* **Cara Pemanggilan:**
  * **Inisialisasi:** `main.py` memanggil `await telegram_client.start_client(on_command_callback=handle_command)`.
  * **Pemicu Input (*Callback*):** Saat pesan/suara valid masuk, `telegram_client.py` memanggil `await on_command_callback(chat_id, raw_data, input_type)`.
  * **Pengiriman Balasan:** `main.py` memanggil `await telegram_client.send_feedback(chat_id, text, audio_bytes)`.

### 2.3 `audio_io.py` — Pemrosesan Audio (VAD, STT, & TTS)
* **Fungsi Utama:** Mendeteksi segmen suara manusia menggunakan **Silero VAD** (~350–450 ms), mengubah audio menjadi teks (*Speech-to-Text*), serta mengubah teks balasan AI menjadi suara (*Text-to-Speech*) menggunakan **Kokoro-82M (ONNX)** dengan *pre-cache* RAM dan cadangan **edge-TTS**.
* **Dipanggil Oleh:** `telegram_client.py` (untuk audio masuk) dan `main.py` (untuk sintesis suara balasan).
* **Cara Pemanggilan:**
  * **STT (Suara $\rightarrow$ Teks):** `text: str = await audio_io.speech_to_text(audio_buffer)`
  * **TTS (Teks $\rightarrow$ Suara):** `audio_out: bytes = await audio_io.text_to_speech(reply_text)`

### 2.4 `nlp_haiku.py` — Pemrosesan Bahasa Alami (Cloud API Haiku 5.5)
* **Fungsi Utama:** Menerjemahkan kalimat bahasa alami operator menjadi struktur kamus JSON terstandarisasi dan menghasilkan kalimat balasan konfirmasi singkat menggunakan *Cloud API* **Haiku 5.5** (`AsyncAnthropic`). Dilengkapi *Mock Mode* untuk simulasi lokal tanpa API key dan *timeout* ketat (4 detik).
* **Dipanggil Oleh:** `main.py` (hanya dipanggil apabila perintah **tidak** termasuk kata kunci darurat *Fast-Path*).
* **Cara Pemanggilan:**
  * **Pemanggilan Asinkron:** `nlp_result: dict = await nlp_haiku.parse_command(user_text)`
  * **Input:** `user_text` (`str`), contoh: `"geser ke kanan satu setengah meter"`.
  * **Output:** `dict` berisi kunci `action`, `params`, dan `reply`. Jika terjadi *timeout* atau galat jaringan, otomatis mengembalikan aksi aman `"hover"`.

### 2.5 `command_validator.py` — Filter Keamanan (*Guardrail*)
* **Fungsi Utama:** Menyaring setiap perintah dari `nlp_haiku.py` maupun *Fast-Path* sebelum menyentuh perangkat keras. Memeriksa apakah aksi masuk dalam *whitelist* dan memastikan parameter numerik berada di dalam batas aman ruang laboratorium.
* **Dipanggil Oleh:** `main.py` (tepat setelah mendapatkan *dictionary* perintah dari `nlp_haiku.py` atau *Fast-Path*).
* **Cara Pemanggilan:**
  * **Pemanggilan Sinkron (Lokal):** `validated: dict = command_validator.validate_command(nlp_result)`
  * **Input:** `nlp_result` (`dict` hasil parsing NLP).
  * **Output:** `dict` dengan tambahan flag `"valid": True/False`. Jika melanggar batas aman, `"valid"` bernilai `False` dan `"action"` diubah menjadi `"hover"`.

### 2.6 `drone_controller.py` — Jembatan MAVLink ke Pixhawk
* **Fungsi Utama:** Membuka koneksi serial UART ke mikrokontroler **Pixhawk**, memantau *heartbeat*, mengeksekusi perintah penerbangan (*arming, takeoff, move, rotate, hover, land*), serta membaca data sensor telemetri.
* **Dipanggil Oleh:** `main.py`.
* **Cara Pemanggilan:**
  * **Eksekusi Perintah:** Dipanggil secara paralel bersama TTS melalui `await drone_controller.execute(validated_cmd)`.
  * **Pembacaan Telemetri Berkala:** Dipanggil di dalam *loop* latar belakang `main.py` via `telemetry: dict = drone_controller.get_telemetry()`.

### 2.7 `telemetry_dashboard.py` — Web Server & Visualisasi Real-Time
* **Fungsi Utama:** Menyediakan antarmuka web lokal (berbasis **FastAPI + WebSocket**) agar operator dan dosen dapat memantau status fisik *drone* (ketinggian, baterai, *flight mode*, posisi) serta log perintah NLP dan status validasi secara *real-time* melalui browser.
* **Dipanggil Oleh:** `main.py`.
* **Cara Pemanggilan:**
  * **Inisialisasi Server:** Dijalankan sebagai tugas latar belakang di `main.py` via `asyncio.create_task(telemetry_dashboard.start_server(host="0.0.0.0", port=8000))`.
  * **Pembaruan Data Live:** `main.py` mendorong data sensor dan log eksekusi terbaru ke seluruh klien browser melalui `await telemetry_dashboard.broadcast_state(payload)`.

---

## 3. Kontrak Data JSON & Aturan Guardrail Keamanan

### 3.1 Skema Output `nlp_haiku.py`
Setiap respons dari `await nlp_haiku.parse_command(user_text)` **wajib** mengikuti struktur berikut:

```json
{
  "action": "takeoff | move | rotate | hover | land | unknown",
  "params": {},
  "reply": "Kalimat konfirmasi singkat maksimal 1 kalimat untuk dibacakan TTS."
}
```

#### Spesifikasi Parameter per Aksi (`params`)
| Nilai `action` | Struktur `params` | Tipe Data & Satuan | Contoh Kalimat Operator |
| :--- | :--- | :--- | :--- |
| `"takeoff"` | `{"altitude": 1.0}` | `float` (meter, default `1.0`) | *"Terbang naik satu meter"* |
| `"move"` | `{"direction": "forward", "distance": 1.5}` | `direction`: `"up"`, `"down"`, `"left"`, `"right"`, `"forward"`, `"backward"`<br>`distance`: `float` (meter, default `1.0`) | *"Maju ke depan satu setengah meter"* |
| `"rotate"` | `{"direction": "cw", "angle": 90}` | `direction`: `"cw"` (searah jarum jam) atau `"ccw"`<br>`angle`: `int` (derajat, default `90`) | *"Putar balik ke belakang"* (`cw`, `180`) |
| `"hover"` | `{}` | Kosong | *"Diam di tempat"* |
| `"land"` | `{}` | Kosong | *"Turun dan mendarat sekarang"* |
| `"unknown"` | `{}` | Kosong | *"Tolong buatkan kopi"* |

### 3.2 Skema Output `command_validator.py`
Setelah diproses oleh `command_validator.validate_command(nlp_result)`, struktur data memiliki tambahan kunci boolean `"valid"`:

* **Contoh Lolos Validasi (`valid: True`):**
  ```json
  {
    "valid": true,
    "action": "move",
    "params": {
      "direction": "up",
      "distance": 1.5
    },
    "reply": "Siap, drone naik satu koma lima meter."
  }
  ```

* **Contoh Ditolak Validasi (`valid: False`):**
  ```json
  {
    "valid": false,
    "action": "hover",
    "params": {},
    "reply": "Jarak gerak ditolak. Batas aman sekali jalan adalah 0.1 sampai 2.0 meter."
  }
  ```

### 3.3 Parameter Batas Aman Ruang Laboratorium
Konstanta berikut diterapkan pada `command_validator.py` untuk mencegah *drone* menabrak dinding atau plafon ruangan:
* **Ketinggian Lepas Landas (`takeoff`):** Minimal `0.5` meter, Maksimal `2.5` meter.
* **Jarak Gerak Relatif (`move`):** Minimal `0.1` meter, Maksimal `2.0` meter per instruksi.
* **Sudut Rotasi (`rotate`):** Minimal `1` derajat, Maksimal `360` derajat.
* **Jalur Darurat (*Fast-Path*):** Kata kunci `"stop"`, `"berhenti"`, `"land"`, dan `"mendarat"` langsung diproses lokal di `main.py` tanpa melalui `nlp_haiku.py`.

### 3.4 Skema Payload WebSocket `telemetry_dashboard.py`
Format JSON yang dikirimkan dari `main.py` ke antarmuka web melalui WebSocket setiap pembaruan status:

```json
{
  "timestamp": "2026-12-12T20:45:10",
  "drone": {
    "connected": true,
    "armed": true,
    "mode": "GUIDED",
    "altitude_m": 1.48,
    "battery_pct": 87,
    "heading_deg": 180
  },
  "last_command": {
    "raw_text": "coba naik satu setengah meter",
    "action": "move",
    "valid": true,
    "latency_ms": 620,
    "reply": "Siap, drone naik satu koma lima meter."
  }
}
```

---

## 4. Mekanisme Penanganan Galat (*Error Handling* & *Fallback*)

1. **Audio Tidak Jelas / Kosong:** `audio_io.py` mengabaikan siklus dan meminta operator mengulang perintah tanpa mengirim sinyal ke drone.
2. **Timeout / Kegagalan API Haiku 5.5:** `nlp_haiku.py` (timeout 4 detik) menangkap `APITimeoutError` / `APIConnectionError` / `APIError` dan mengembalikan aksi `hover` agar drone tetap diam aman di tempat.
3. **Perintah Tidak Valid / Melebihi Batas Aman:** `command_validator.py` menolak perintah (`valid: False`, `action: "rejected"`) dan mengembalikan pesan alasan yang informatif untuk dibacakan via TTS.
4. **Otorisasi Pengguna (User Whitelist):** `telegram_client.py` menolak pesan atau panggilan dari ID Telegram yang tidak terdaftar sebelum masuk ke tahap NLP.
5. **Gangguan Koneksi Raspberry Pi 5 – Pixhawk:** Jika *heartbeat* MAVLink terputus, `drone_controller.py` menahan instruksi baru dan mengirim peringatan status ke Telegram operator.
6. **Fallback Sintesis Suara (TTS):** Jika mesin utama **Kokoro-82M (ONNX)** gagal, `audio_io.py` otomatis beralih ke **edge-TTS** (serta tetap mengirim balasan teks ke chat Telegram).

---

## 5. Panduan Setup & Pengujian Lokal (Divisi NLP & Validasi)

1. Salin `.env.example` menjadi `.env` lalu isi `ANTHROPIC_API_KEY` dan `HAIKU_MODEL`.
2. Aktifkan *virtual environment* dan pasang dependensi (`anthropic`, `python-dotenv`).
3. Uji integrasi `nlp_haiku.py` dan `command_validator.py` secara lokal sebelum digabungkan ke `main.py`.
