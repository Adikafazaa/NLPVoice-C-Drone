import asyncio
import sys
import os

# Tambahkan root folder ke path agar bisa mengimpor nlp_haiku
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from nlp_haiku import parse_command

async def run_tests():
    sample_commands = [
        "coba naik dikit sekitar satu setengah meter",
        "maju ke depan dua meter",
        "putar balik ke belakang",
        "turun sekarang juga",
        "tolong buatkan kopi"
    ]

    print("=== MULAI PENGUJIAN MODUL 1 (nlp_haiku.py) ===")
    for cmd in sample_commands:
        print(f"\n[INPUT]  : {cmd}")
        result = await parse_command(cmd)
        print(f"[OUTPUT] : {result}")

if __name__ == "__main__":
    asyncio.run(run_tests())