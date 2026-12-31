"""সবার মেসেজ ৯০ দিন মনে রাখা, Owner-এর মোছার অপশন, আর গ্রুপে Owner এলে ঘোষণা।
ডাটা মূল ডাটাবেসেই থাকে, তাই ব্যাকআপ ফাইলের ভেতরেও থাকে।"""
import logging
import re
import time

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import ai_brain
import botset
import reactions
from admins import OWNER, is_admin
from db import db, get_setting, set_setting
from owner_lock import is_real_owner

router = Router()
PRIORITY = 1
KEEP_DAYS = 90
MAX_BYTES = 6 * 1024 * 1024  # ব্যাকআপ যেন টেলিগ্রাম থেকে ফেরত আনার ২০MB সীমার নিচে থাকে
DELETED_AT = "chatlog_deleted_at"  # মোছার পর নতুন ব্যাকআপ যাওয়ার চিহ্ন
_SECRET = re.compile(r"(?=[A-Za-z0-9_\-:]*\d)(?=[A-Za-z0-9_\-:]*[A-Za-z])[A-Za-z0-9_\-:]{25,}")
_count = 0

db.execute("CREATE TABLE IF NOT EXISTS chat_log(id INTEGER PRIMARY KEY, chat_id INTEGER, user_id INTEGER, "
           "name TEXT, text TEXT, created REAL)")
db.execute("CREATE INDEX IF NOT EXISTS chat_log_who ON chat_log(chat_id,user_id,id)")


def prune() -> None:
    db.execute("DELETE FROM chat_log WHERE created<?", (time.time() - KEEP_DAYS * 86400,))
    while (db.execute("SELECT COALESCE(SUM(length(CAST(text AS BLOB))+80),0) FROM chat_log").fetchone()[0]) > MAX_BYTES:
        db.execute("DELETE FROM chat_log WHERE id IN (SELECT id FROM chat_log ORDER BY id LIMIT 500)")


def record(message) -> None:
    global _count
    user = getattr(message, "from_user", None)
    text = (getattr(message, "text", None) or getattr(message, "caption", None) or "").strip()
    if not user or user.is_bot or not text or text.startswith("/"):
        return
    # অ্যাডমিনের ইনবক্সে কী/পাসওয়ার্ড লেখা হয়, তাই সেটি জমা রাখা হয় না
    if message.chat.type == "private" and is_admin(user.id):
        return
    db.execute("INSERT INTO chat_log(chat_id,user_id,name,text,created) VALUES(?,?,?,?,?)",
               (message.chat.id, user.id, user.full_name[:80], _SECRET.sub("[গোপন]", text)[:1000], time.time()))
    _count += 1
    if _count % 200 == 1:
        prune()


def recent(chat_id: int, user_id: int, limit: int = 15) -> list:
    rows = db.execute("SELECT text FROM chat_log WHERE chat_id=? AND user_id=? AND created>? ORDER BY id DESC LIMIT ?",
                      (chat_id, user_id, time.time() - KEEP_DAYS * 86400, limit)).fetchall()
    return [r[0][:300] for r in reversed(rows)]


async def announce_owner(message) -> None:
    user = getattr(message, "from_user", None)
    joined = any(is_real_owner(u.id) for u in (getattr(message, "new_chat_members", None) or []))
    here = joined or (user is not None and is_real_owner(user.id))
    if not here or message.chat.type not in ("group", "supergroup"):
        return
    if not botset.get_bool("owner_announce_on") or not reactions.our_group(message.chat, "reply_on"):
        return
    key, now = f"owner_announced_{message.chat.id}", time.time()
    last = float(get_setting(key, "0") or 0)
    if now - last >= botset.get_int("owner_announce_minutes") * 60:  # শেষ ঘোষণার পর থেকে গোনা
        set_setting(key, str(now))
        await message.answer("📢 সবাই শুনুন! আমাদের ওনার গ্রুপে এসেছেন 👑")


class MemoryMiddleware:
    async def __call__(self, handler, message, data):
        try:
            record(message)
            await announce_owner(message)
        except Exception:
            logging.exception("মেসেজ মনে রাখা/ঘোষণা হয়নি")
        return await handler(message, data)


def forget(where: str = "1=1", args: tuple = ()) -> int:
    """chat_log ও AI-এর কথোপকথন-স্মৃতি থেকে মোছে। where শুধু এই ফাইল থেকে আসে।"""
    chats = [r[0] for r in db.execute(f"SELECT DISTINCT chat_id FROM chat_log WHERE {where}", args).fetchall()]
    removed = db.execute(f"DELETE FROM chat_log WHERE {where}", args).rowcount
    if where == "1=1":
        db.execute("DELETE FROM ai_memory")
        ai_brain._history.clear()
    else:
        if where in ("chat_id=?", "user_id=?"):
            chats = set(chats) | {args[0]}
        for chat in chats:
            db.execute("DELETE FROM ai_memory WHERE chat_id=?", (chat,))
            ai_brain.reset_history(chat)
    set_setting(DELETED_AT, str(time.time()))
    return removed


@router.message(Command("memory"), OWNER)
async def memory_info(message: Message):
    prune()
    total, people = db.execute("SELECT COUNT(*), COUNT(DISTINCT user_id) FROM chat_log").fetchone()
    await message.answer(f"🧠 মনে রাখা মেসেজ: {total}টি, মানুষ: {people} জন (সর্বোচ্চ {KEEP_DAYS} দিন)\n\n"
                         "একজনেরটা মুছতে: তাঁর মেসেজে রিপ্লাই করে /forget, বা /forget আইডি\n"
                         "এই চ্যাটের সব: /forget_chat\nসবার সব: /forget_all")


@router.message(Command("forget"), OWNER)
async def forget_user(message: Message, command: CommandObject):
    reply = getattr(message.reply_to_message, "from_user", None)
    arg = (command.args or "").strip()
    uid = int(arg) if arg.isdigit() else (reply.id if reply and not reply.is_bot else None)
    if uid is None:
        return await message.answer("কারো মেসেজে রিপ্লাই করে /forget দিন, বা /forget আইডি")
    await message.answer(f"🗑 {forget('user_id=?', (uid,))}টি মেসেজ মুছে ফেলা হয়েছে।")


@router.message(Command("forget_chat"), OWNER)
async def forget_chat(message: Message):
    await message.answer(f"🗑 এই চ্যাটের {forget('chat_id=?', (message.chat.id,))}টি মেসেজ মুছে ফেলা হয়েছে।")


@router.message(Command("forget_all"), OWNER)
async def forget_all(message: Message):
    await message.answer("⚠️ সবার সব মেসেজ-স্মৃতি মুছে ফেলবেন?", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ মুছুন", callback_data="memwipe:yes"),
        InlineKeyboardButton(text="❌ না", callback_data="memwipe:no")]]))


@router.callback_query(F.data.startswith("memwipe:"), OWNER)
async def forget_all_confirm(query: CallbackQuery):
    await query.answer()
    text = f"🗑 {forget()}টি মেসেজ মুছে ফেলা হয়েছে।" if query.data.endswith("yes") else "↩️ কিছু মোছা হয়নি।"
    await query.message.edit_text(text)
