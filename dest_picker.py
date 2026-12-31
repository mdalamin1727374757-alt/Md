"""শিডিউল করা পোস্ট কোথায় কোথায় যাবে, বোতাম চেপে বাছাই।"""
import json

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

import botset
from admins import ADMIN_IDS
from config import config
from db import db, get_setting
from target_manager import with_managed

router = Router()
PRIORITY = 1
db.execute("CREATE TABLE IF NOT EXISTS sched_targets(kind TEXT, row_id INTEGER, targets_json TEXT, "
           "PRIMARY KEY(kind,row_id))")
TABLES = {"q": "queue", "p": "posts", "a": "album_queue"}


def candidates() -> list:
    """[(চ্যাট আইডি, নাম, ধরন)] — মূল গ্রুপ, মূল চ্যানেল ও যুক্ত করা সব চালু চ্যাট।"""
    out, seen = [], set()

    def add(chat, label, kind):
        if chat and str(chat) not in seen:
            seen.add(str(chat))
            out.append((str(chat), label, kind))
    add(get_setting("group_id") or config.group_id, "মূল গ্রুপ", "group")
    add(config.channel_id, "মূল চ্যানেল", "channel")
    for chat, title, kind in db.execute(
            "SELECT chat_id,title,chat_type FROM managed_chats WHERE enabled=1 ORDER BY added_at").fetchall():
        add(chat, title or str(chat), "channel" if kind == "channel" else "group")
    return out


def stored(kind: str, row_id: int):
    """বাছাই করা গন্তব্যের তালিকা; বাছাই না থাকলে None।"""
    row = db.execute("SELECT targets_json FROM sched_targets WHERE kind=? AND row_id=?", (kind, row_id)).fetchone()
    return json.loads(row[0]) if row else None


def clear(kind: str, row_id: int) -> None:
    db.execute("DELETE FROM sched_targets WHERE kind=? AND row_id=?", (kind, row_id))


def _default(kind: str, row_id: int) -> list:
    if kind == "a":
        row = db.execute("SELECT targets_json FROM album_queue WHERE id=?", (row_id,)).fetchone()
        return [str(x) for x in json.loads(row[0])] if row else []
    if kind == "p":  # লেখা-শিডিউল আগে থেকেই শুধু মূল চ্যানেলে যেত
        return [str(config.channel_id)] if config.channel_id else []
    choice = botset.get("post_target")
    group = str(get_setting("group_id") or config.group_id or "")
    main = [c for c, kindname in ((group, "group"), (str(config.channel_id or ""), "channel"))
            if c and choice in (kindname, "both")]
    return [str(x) for x in with_managed(main, choice)]


def _save(kind: str, row_id: int, chosen: list) -> None:
    db.execute("INSERT OR REPLACE INTO sched_targets VALUES(?,?,?)", (kind, row_id, json.dumps(chosen)))
    if kind == "a":
        db.execute("UPDATE album_queue SET targets_json=? WHERE id=?", (json.dumps(chosen), row_id))


def _keyboard(kind: str, row_id: int, chosen: list):
    rows = [[InlineKeyboardButton(text=("✅ " if chat in chosen else "⬜ ") + label[:40],
                                  callback_data=f"dst:{kind}:{row_id}:{chat}"[:64])]
            for chat, label, _ in candidates()]
    rows.append([InlineKeyboardButton(text="✔️ ঠিক আছে", callback_data=f"dst:{kind}:{row_id}:done")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def ask(message, kind: str, row_id: int) -> None:
    if not candidates():
        return
    chosen = stored(kind, row_id) or _default(kind, row_id)
    _save(kind, row_id, chosen)
    await message.answer("📍 এই পোস্ট কোথায় কোথায় যাবে? চাপ দিয়ে বাছুন, তারপর ✔️ ঠিক আছে।",
                         reply_markup=_keyboard(kind, row_id, chosen))


@router.callback_query(F.data.startswith("dst:"), F.from_user.id.in_(ADMIN_IDS))
async def toggle(query: CallbackQuery):
    _, kind, raw_id, chat = query.data.split(":", 3)
    row_id = int(raw_id)
    if kind not in TABLES or not db.execute(f"SELECT 1 FROM {TABLES[kind]} WHERE id=?", (row_id,)).fetchone():
        return await query.answer("পোস্টটি আর শিডিউলে নেই")
    chosen = stored(kind, row_id) or []
    if chat == "done":
        await query.answer()
        names = [label for c, label, _ in candidates() if c in chosen]
        return await query.message.edit_text("✅ পোস্ট যাবে: " + (", ".join(names) or "ডিফল্ট গন্তব্যে"))
    chosen = [c for c in chosen if c != chat] if chat in chosen else chosen + [chat]
    if not chosen:
        return await query.answer("অন্তত একটি জায়গা রাখতে হবে")
    _save(kind, row_id, chosen)
    await query.answer()
    await query.message.edit_reply_markup(reply_markup=_keyboard(kind, row_id, chosen))
