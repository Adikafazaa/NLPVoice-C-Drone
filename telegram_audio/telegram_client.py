import os
from pathlib import Path
from typing import Callable, Awaitable, Optional
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

TextCallback = Callable[[int, str], Awaitable[None]]
AudioCallback = Callable[[int, Path], Awaitable[None]]


class TelegramDroneClient:
    def __init__(
        self,
        token: str,
        download_dir: str = "temp_audio",
        on_text: Optional[TextCallback] = None,
        on_audio: Optional[AudioCallback] = None,
    ) -> None:
        self.token = token
        self.download_dir = Path(download_dir)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.on_text = on_text
        self.on_audio = on_audio
        self.app = Application.builder().token(self.token).build()
        self._register_handlers()

    def _register_handlers(self) -> None:
        self.app.add_handler(CommandHandler("start", self._handle_start))
        self.app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._handle_text))
        self.app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, self._handle_audio))

    async def _handle_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message:
            await update.message.reply_text(
                "Halo! Kirim perintah lewat teks atau voice note untuk mengontrol drone."
            )

    async def _handle_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.message or not update.message.text or update.effective_chat is None:
            return
        chat_id = update.effective_chat.id
        text = update.message.text.strip()
        if self.on_text:
            await self.on_text(chat_id, text)

    async def _handle_audio(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.message or update.effective_chat is None:
            return
        media = update.message.voice or update.message.audio
        if not media:
            return

        chat_id = update.effective_chat.id
        tg_file = await context.bot.get_file(media.file_id)

        ext = Path(tg_file.file_path or "").suffix or ".ogg"
        target_path = self.download_dir / f"{media.file_unique_id}{ext}"
        await tg_file.download_to_drive(custom_path=str(target_path))

        if self.on_audio:
            await self.on_audio(chat_id, target_path)

    async def send_message(self, chat_id: int, text: str) -> None:
        await self.app.bot.send_message(chat_id=chat_id, text=text)

    def run(self) -> None:
        self.app.run_polling()