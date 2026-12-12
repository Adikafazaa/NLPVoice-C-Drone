import os
import json
from anthropic import APITimeoutError, APIConnectionError, APIError
from dotenv import load_dotenv
from anthropic import AsyncAnthropic

load_dotenv()

API_KEY = os.getenv("ANTHROPIC_API_KEY")
MODEL_NAME = os.getenv("HAIKU_MODEL", "claude-haiku-4-5-20251001")

# Validasi API key 
if not API_KEY or API_KEY == "your_api_key_here":
    raise ValueError("ANTHROPIC_API_KEY belum diatur di file .env!")

# 2. Inisialisasi client asinkron dengan batas timeout ketat (4 detik)
# agar Raspberry Pi 5 tidak menggantung terlalu lama jika internet lambat
client = AsyncAnthropic(
    api_key=API_KEY,
    timeout=4.0,
    max_retries=1
)

# ==========================================
# BAGIAN 1.2: Kontrak System Prompt
# ==========================================
SYSTEM_PROMPT = """
Kamu adalah modul NLP untuk sistem kendali drone laboratorium berbasis MAVLink.
Tugasmu menerjemahkan perintah operator (Bahasa Indonesia/Inggris santai) menjadi JSON murni TANPA teks pembuka, penutup, atau blok markdown.

Daftar aksi yang didukung:
1. "takeoff": lepas landas
   - params: {"altitude": <float dalam meter, default 1.0>}
2. "move": bergerak relatif dari posisi sekarang
   - params: {"direction": "up"|"down"|"left"|"right"|"forward"|"backward", "distance": <float dalam meter, default 1.0>}
3. "rotate": berputar pada sumbu yaw
   - params: {"direction": "cw"|"ccw", "angle": <int dalam derajat, default 90>}
4. "hover": diam bertahan di posisi saat ini
   - params: {}
5. "land": mendarat di posisi saat ini
   - params: {}
6. "unknown": perintah di luar kendali drone atau maksud tidak jelas
   - params: {}

Aturan konversi bahasa alami:
- Kata tidak spesifik seperti "dikit" atau "sedikit" -> distance: 0.5 atau angle: 45.
- "putar balik" / "hadap belakang" -> action: "rotate", direction: "cw", angle: 180.
- Selalu keluarkan format JSON persis seperti ini:
{
  "action": "<nama_aksi>",
  "params": { ... },
  "reply": "<konfirmasi singkat maks 1 kalimat natural dalam Bahasa Indonesia untuk dibacakan TTS>"
}
"""

# ==========================================
# BAGIAN 1.3: Pembersih & Parser JSON
# ==========================================
def _clean_and_parse_json(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    
    # Buang bungkus markdown ```json ... ``` jika model menyertakannya
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()

    parsed = json.loads(cleaned)

    # Pastikan 3 key wajib selalu ada
    if not all(key in parsed for key in ("action", "params", "reply")):
        raise ValueError("Struktur JSON dari AI tidak memiliki key wajib (action, params, reply).")

    if not isinstance(parsed["params"], dict):
        parsed["params"] = {}

    return parsed

# ==========================================
# BAGIAN 1.4: Fungsi Utama Asinkron (Pintu Masuk)
# ==========================================
async def parse_command(user_text: str) -> dict:
    if not user_text or not user_text.strip():
        return {
            "action": "unknown",
            "params": {},
            "reply": "Perintah suara kosong, silakan ulangi."
        }

    try:
        response = await client.messages.create(
            model=MODEL_NAME,
            max_tokens=150,
            temperature=0.0,
            system=SYSTEM_PROMPT,
            messages=[
                {"role": "user", "content": user_text.strip()}
            ]
        )
        raw_output = response.content[0].text
        return _clean_and_parse_json(raw_output)

    except APITimeoutError:
        return {
            "action": "hover",
            "params": {},
            "reply": "Koneksi AI lambat, drone ditahan diam di tempat."
        }
    except APIConnectionError:
        return {
            "action": "hover",
            "params": {},
            "reply": "Koneksi internet terputus, drone bertahan di posisi aman."
        }
    except (APIError, json.JSONDecodeError, ValueError) as err:
        print(f"[NLP ERROR] {err}")
        return {
            "action": "hover",
            "params": {},
            "reply": "Gagal memahami perintah, drone tetap bertahan di posisi saat ini."
        }