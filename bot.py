#!/usr/bin/env python3
import asyncio
import logging
import os
import re
import sqlite3
from contextlib import closing

from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

# --- Config ---
TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise SystemExit("ERROR: Set BOT_TOKEN environment variable.")

DB_PATH = os.getenv("DB_PATH", "db.sqlite3")

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("link-cleaner")

# --- DB helpers ---
def init_db():
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_settings (
                user_id INTEGER PRIMARY KEY,
                ad_text TEXT DEFAULT ''
            )
        """)
        conn.commit()

def set_ad_text(user_id: int, text: str):
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute(
            "INSERT INTO user_settings(user_id, ad_text) VALUES(?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET ad_text=excluded.ad_text",
            (user_id, text),
        )
        conn.commit()

def get_ad_text(user_id: int) -> str:
    with closing(sqlite3.connect(DB_PATH)) as conn:
        cur = conn.execute("SELECT ad_text FROM user_settings WHERE user_id=?", (user_id,))
        row = cur.fetchone()
        return row[0] if row and row[0] else ""

def clear_ad_text(user_id: int):
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute(
            "INSERT INTO user_settings(user_id, ad_text) VALUES(?, '') "
            "ON CONFLICT(user_id) DO UPDATE SET ad_text=''",
            (user_id,),
        )
        conn.commit()

# --- Utils ---
URL_REGEX = re.compile(
    r'((?:https?://|www\.)[^\s<>()"]+)', re.IGNORECASE
)

def extract_urls(text: str):
    if not text:
        return []
    urls = [m.group(1) for m in URL_REGEX.finditer(text)]
    # Normalize: add http scheme if user typed www.example.com
    norm = [u if u.lower().startswith(('http://','https://')) else f'https://{u}' for u in urls]
    return norm

def build_response_text(original_text: str, ad_text: str, urls: list[str]) -> str:
    # If user typed any text, preserve it; otherwise just join URLs.
    parts = []
    if ad_text:
        parts.append(ad_text.strip())
    if original_text.strip():
        parts.append(original_text.strip())
    elif urls:
        parts.append("\n".join(urls))
    return "\n\n".join([p for p in parts if p])

# --- Handlers ---
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Привет! Я убираю предпросмотр у ссылок.\n\n"
        "Отправь мне ссылку (или несколько ссылок в одном сообщении) — "
        "я верну текст с отключённым превью.\n\n"
        "Дополнительно можно задать свой рекламный текст:\n"
        "• /settext Твой текст\n"
        "• /gettext — показать текущий\n"
        "• /cleartext — удалить\n"
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start_cmd(update, context)

async def settext_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text(
            "Напиши команду так:\n"
            "/settext Твой рекламный текст (можно с переносами строк)"
        )
        return
    set_ad_text(user_id, text)
    await update.message.reply_text("✅ Рекламный текст сохранён.")

async def gettext_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    t = get_ad_text(user_id)
    if t:
        await update.message.reply_text("Текущий рекламный текст:\n\n" + t)
    else:
        await update.message.reply_text("Рекламный текст не задан. Используй /settext ...")

async def cleartext_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    clear_ad_text(user_id)
    await update.message.reply_text("🗑 Рекламный текст удалён.")

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg or not msg.text:
        return
    user_id = update.effective_user.id
    text = msg.text
    urls = extract_urls(text)
    ad_text = get_ad_text(user_id)

    if not urls and not ad_text:
        # No links, no ad text: still re-send without preview to be safe.
        await msg.reply_text(text, disable_web_page_preview=True)
        return

    out = build_response_text(text, ad_text, urls)
    await msg.reply_text(out, disable_web_page_preview=True)

async def main():
    init_db()
    application = ApplicationBuilder().token(TOKEN).build()

    application.add_handler(CommandHandler("start", start_cmd))
    application.add_handler(CommandHandler("help", help_cmd))
    application.add_handler(CommandHandler("settext", settext_cmd))
    application.add_handler(CommandHandler("gettext", gettext_cmd))
    application.add_handler(CommandHandler("cleartext", cleartext_cmd))

    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    log.info("Bot started. Polling...")
    await application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
