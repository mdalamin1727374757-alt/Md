"""অ্যাডমিন-মেনু থেকে "সব ডাটা মুছুন": শুধু মূল অ্যাডমিন; দুবার নিশ্চিত করতে হয়।

মোছে: ডাটাবেস (সেটিং, এআই কী, অ্যাডমিন তালিকা, পণ্য, অর্ডার, পেমেন্ট, ইউজার সব), লোকাল ব্যাকআপ ফাইল,
এবং টেলিগ্রামে পিন করা ব্যাকআপ (যেন নিজে থেকে ফিরে না আসে)। তারপর বট নিজেই নতুন করে চালু হয়।
মোছে না: Environment-এর মান (BOT_TOKEN, ADMIN_ID ইত্যাদি) এবং চ্যাটে আগে পাঠানো পুরোনো ব্যাকআপ ফাইল।
"""
import asyncio
import logging
import os
import sqlite3
import sys
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import autorestore
from admins import OWNER
from config import config
from db import DB_PATH, db

router = Router()
OWNER_ONLY = OWNER  # Owner, বা Owner যাকে এই ক্ষমতা দিয়েছেন


def _buttons(*pairs) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=d) for t, d in pairs]])


def wipe_files(db_path: str, backup_dir) -> int:
    """ডাটাবেস ফাইল ও লোকাল ব্যাকআপ মোছে, চিহ্ন-ফাইল বসায়। মোছা ফাইলের সংখ্যা ফেরত দেয়।"""
    removed = 0
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(db_path + suffix)
            removed += 1
        except OSError:
            pass
    if backup_dir:
        for path in Path(backup_dir).glob("maxbot-backup-*.db"):
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    Path(autorestore.marker_path(db_path)).write_text("cleared", encoding="utf-8")
    return removed


# "কী রেখে মুছুন" দিলে যে সেটিংগুলো থেকে যায়
KEEP_KEYS = ("gemini_key", "groq_key", "ai_openai_key", "ai_openai_base", "group_gemini_key",
             "group_groq_key", "group_ai_openai_key", "gemini_model", "groq_model", "ai_openai_model",
             "ai_provider", "env_S3_BUCKET", "env_S3_ENDPOINT_URL", "env_S3_REGION",
             "env_S3_ACCESS_KEY_ID", "env_S3_SECRET_ACCESS_KEY", "env_S3_PREFIX")


def read_keys() -> list:
    marks = ",".join("?" * len(KEEP_KEYS))
    return [tuple(r) for r in db.execute(f"SELECT key,value FROM settings WHERE key IN ({marks})", KEEP_KEYS).fetchall()]


def write_keys(db_path: str, rows) -> None:
    """মোছার পর নতুন ডাটাবেসে শুধু কীগুলো রেখে দেয়।"""
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)")
        conn.executemany("INSERT OR REPLACE INTO settings VALUES(?,?)", rows)
        conn.commit()
    finally:
        conn.close()


def _restart() -> None:
    os.execv(sys.executable, [sys.executable] + sys.argv)


@router.message(Command("clear_all_data"), F.chat.type == "private", OWNER_ONLY)
async def ask_clear(message: Message):
    await message.answer(
        "⚠️ সব ডাটা মুছে ফেলতে যাচ্ছেন!\n\nমুছে যাবে: সব সেটিং, এআই কী, অ্যাডমিন তালিকা, পণ্য, অর্ডার, পেমেন্ট, ইউজার তালিকা, "
        "ব্যাকআপ ও টেলিগ্রামে পিন করা ব্যাকআপ।\nমুছবে না: Environment-এর মান (টোকেন, অ্যাডমিন আইডি)।\n\n"
        "মনে রাখবেন, এটা আর ফেরত আনা যাবে না। আগে /backup দিয়ে একটা ফাইল নিজের কাছে রেখে দিতে পারেন।",
        reply_markup=_buttons(("🗑 হ্যাঁ, এগিয়ে যান", "wipe:1"), ("↩️ না", "wipe:no")))


@router.callback_query(F.data.startswith("wipe:"), OWNER_ONLY)
async def wipe_steps(query: CallbackQuery, bot):
    step = query.data.split(":", 1)[1]
    await query.answer()
    if step == "no":
        return await query.message.edit_text("↩️ কিছু মোছা হয়নি।")
    if step == "1":
        return await query.message.edit_text(
            "🛑 শেষবার জিজ্ঞেস করছি: সত্যিই কি সব ডাটা চিরতরে মুছে ফেলবেন?",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔑 এআই কী রেখে বাকি সব মুছুন", callback_data="wipe:keep")],
                [InlineKeyboardButton(text="✅ কী-সহ সব মুছে দিন", callback_data="wipe:go")],
                [InlineKeyboardButton(text="❌ না, থাক", callback_data="wipe:no")]]))
    if step not in ("go", "keep"):
        return
    kept = read_keys() if step == "keep" else []
    await query.message.edit_text("⏳ সব ডাটা মুছে ফেলা হচ্ছে…")
    try:  # টেলিগ্রামের পিন করা ব্যাকআপ সরাই, নইলে নতুন করে চালুতে ডাটা আবার ফিরে আসত
        await bot.unpin_all_chat_messages(config.admin_id)
    except Exception:
        logging.exception("পিন করা ব্যাকআপ সরানো যায়নি")
    try:
        from shop_extra import _backup_dir
        backups = _backup_dir()
    except Exception:
        backups = None
    try:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except Exception:
        pass
    wipe_files(DB_PATH, backups)
    if kept:
        write_keys(DB_PATH, kept)
    await query.message.answer(("✅ এআই কী রেখে বাকি" if kept else "✅ সব") + " ডাটা মুছে ফেলা হয়েছে। বট এখন নতুন করে চালু হচ্ছে… ১০ সেকেন্ড পর /start দিন।\n"
                               "(চ্যাটে আগে পাঠানো পুরোনো ব্যাকআপ ফাইল চাইলে নিজে মুছে ফেলুন।)")
    await asyncio.sleep(1.5)
    _restart()
