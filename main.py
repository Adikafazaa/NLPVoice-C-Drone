"""Entry point for NLPVoice-C-Drone."""

import os
from pathlib import Path
from dotenv import load_dotenv
from telegram_audio.telegram_client import TelegramDroneClient


def main() -> None:
    """Run the NLPVoice-C-Drone application."""
    load_dotenv()

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN belum diisi di file .env")

    async def handle_text_command(chat_id: int, text: str) -> None:
        print(f"[TEXT] chat_id={chat_id} -> {text}")
        await client.send_message(chat_id, f"Teks diterima: {text}")

    async def handle_audio_command(chat_id: int, audio_path: Path) -> None:
        print(f"[AUDIO] chat_id={chat_id} -> tersimpan di {audio_path}")
        await client.send_message(chat_id, f"Audio tersimpan di: {audio_path.name}")

    client = TelegramDroneClient(
        token=token,
        on_text=handle_text_command,
        on_audio=handle_audio_command,
    )
    print("Bot Telegram berjalan... Coba kirim teks atau voice note!")
    client.run()


if __name__ == "__main__":
    main()