"""Owner-এর জন্য ব্যাকআপ ফাইল দেখা ও মোছা: /backups, আর ব্যাকআপ মেসেজে রিপ্লাই করে /delbackup"""
import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from admins import OWNER

router = Router()
PRIORITY = 1
HELP = "চ্যাটের কোনো ব্যাকআপ ফাইল মুছতে সেটিতে রিপ্লাই করে /delbackup লিখুন।"


def _files() -> list:
    from shop_extra import _backup_dir
    return sorted(_backup_dir().glob("maxbot-backup-*.db"), reverse=True)


def _list_view():
    files = _files()
    if not files:
        return "সার্ভারে কোনো ব্যাকআপ ফাইল নেই।\n" + HELP, None
    rows = [[InlineKeyboardButton(text="🗑 " + p.name[14:-3], callback_data="bkdel:" + p.name)] for p in files[:10]]
    rows.append([InlineKeyboardButton(text="🗑 সার্ভারের সব ব্যাকআপ মুছুন", callback_data="bkdel:all")])
    text = f"📂 সার্ভারে {len(files)}টি ব্যাকআপ। যেটি মুছবেন সেটিতে চাপ দিন।\n" + HELP
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(Command("backups"), F.chat.type == "private", OWNER)
async def backups(message: Message):
    text, markup = _list_view()
    await message.answer(text, reply_markup=markup)


@router.callback_query(F.data.startswith("bkdel:"), OWNER)
async def delete_local(query: CallbackQuery):
    name = query.data.split(":", 1)[1]
    removed = 0
    for path in _files():  # শুধু ব্যাকআপ ফোল্ডারের তালিকার ফাইলই মোছা যায়
        if name in ("all", path.name):
            path.unlink(missing_ok=True)
            removed += 1
    await query.answer(f"{removed}টি ফাইল মোছা হয়েছে")
    text, markup = _list_view()
    await query.message.edit_text(text, reply_markup=markup)


@router.message(Command("delbackup"), F.chat.type == "private", OWNER)
async def delete_in_chat(message: Message, bot):
    target = message.reply_to_message
    doc = getattr(target, "document", None)
    if not doc or not (doc.file_name or "").endswith(".db"):
        return await message.answer(HELP)
    try:
        await bot.unpin_chat_message(message.chat.id, target.message_id)
    except Exception:
        logging.info("ব্যাকআপ আনপিন করা যায়নি")
    try:
        await bot.delete_message(message.chat.id, target.message_id)
    except Exception:
        return await message.answer("টেলিগ্রাম বটকে এটি মুছতে দিচ্ছে না (পুরোনো মেসেজ)। আপনি নিজে চেপে ধরে Delete করুন।")
    await message.answer("🗑 ব্যাকআপ ফাইলটি মুছে ফেলা হয়েছে। নতুন ব্যাকআপ রাখতে /backup দিন।")
