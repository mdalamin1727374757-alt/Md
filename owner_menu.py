"""👑 ওনার টুলস: বোতাম চাপুন, বট যা চাইবে তা লিখে দিন।"""
import time

from aiogram import F, Router, Bot
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import botset
import keys
import memory_log
import mod_time
from admins import OWNER, is_owner

router = Router()
PRIORITY = 1
_waiting: dict = {}  # uid -> (কাজ, নাম, কখন)
TTL = 300


def clear(uid: int) -> None:
    _waiting.pop(uid, None)


def _kb(rows):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows])


def home():
    return "👑 ওনার টুলস\nবোতাম চাপুন; কিছু লাগলে আমি চেয়ে নেব।", _kb([
        [("🛡 অ্যাডমিনকে কাজ দিন", "gr:l")],
        [("🔑 API কী বসান", "ow:keys:set"), ("🗑 API কী মুছুন", "ow:keys:del")],
        [("📋 কোন কী বসানো আছে", "ow:run:/keys")],
        [("⏱ মিউট/ব্যান/ঘোষণার সময়", "ow:run:/modtime")],
        [("✍️ মিউটের সময় লিখে দিন", "ow:ask:mute"), ("✍️ ঘোষণার বিরতি লিখে দিন", "ow:ask:announce")],
        [("🧠 মনে রাখা মেসেজ", "ow:run:/memory"), ("🗑 একজনের মেসেজ মুছুন", "ow:ask:forget")],
        [("🗑 সবার মেসেজ মুছুন", "ow:run:/forget_all")],
        [("💾 এখনই ব্যাকআপ", "ow:run:/backup"), ("📂 ব্যাকআপ ফাইল মুছুন", "ow:run:/backups")],
        [("⚠️ সব ডাটা মুছুন", "ow:run:/clear_all_data")],
        [("⬅️ মেনু সেটিংস", "ms:home")]])


PROMPTS = {
    "mute": "✍️ কতক্ষণ মিউট থাকবে লিখুন।\nযেমন: 90 (মিনিট), 2h (ঘণ্টা), 3d (দিন)",
    "announce": "✍️ \"ওনার এসেছেন\" কতক্ষণ পর পর বলবে লিখুন।\nযেমন: 30 (মিনিট), 2h, 1d",
    "forget": "✍️ যাঁর মেসেজ মুছবেন তাঁর টেলিগ্রাম আইডি (শুধু সংখ্যা) লিখুন।",
}


@router.message(Command("tools"), F.chat.type == "private", OWNER)
async def owner_home(message: Message):
    clear(message.from_user.id)
    text, markup = home()
    await message.answer(text, reply_markup=markup)


@router.callback_query(F.data.startswith("ow:"), OWNER)
async def click(query: CallbackQuery, bot: Bot):
    import menu_settings
    await query.answer()
    uid = query.from_user.id
    if not is_owner(uid) or query.message.chat.type != "private":
        return
    _, action, arg = (query.data.split(":", 2) + [""])[:3]
    clear(uid)
    menu_settings._waiting.pop(uid, None)
    if action == "home":
        text, markup = home()
        return await query.message.edit_text(text, reply_markup=markup)
    if action == "run":
        if not await menu_settings.run_command(bot, query.message.chat, query.from_user, arg,
                                               reply_id=query.message.message_id):
            await query.message.answer(f"কমান্ডটি হাতে লিখুন: {arg}")
        return
    if action == "keys":
        names = [*keys.AI_KEYS, *keys.ENV_KEYS]
        return await query.message.answer("কোন কী " + ("বসাবেন?" if arg == "set" else "মুছবেন?"),
                                          reply_markup=_kb([[(n, f"ow:{arg}key:{n}")] for n in names]))
    if action == "setkey":
        _waiting[uid] = ("setkey", arg, time.time())
        return await query.message.answer(f"✍️ {arg}-এর মান এখন লিখে পাঠান।\nথামাতে লিখুন: বাতিল")
    if action == "delkey":
        from aiogram.filters import CommandObject
        return await keys.delkey(query.message, CommandObject(command="delkey", args=arg))
    if action == "ask" and arg in PROMPTS:
        _waiting[uid] = (arg, "", time.time())
        await query.message.answer(PROMPTS[arg] + "\nথামাতে লিখুন: বাতিল")


def _typing(message: Message) -> bool:
    user = message.from_user
    state = _waiting.get(user.id) if user else None
    if not state or message.chat.type != "private" or not message.text:
        return False
    if message.text.startswith("/") or time.time() - state[2] > TTL:
        clear(user.id)
        return False
    return True


@router.message(_typing, OWNER)
async def typed(message: Message):
    uid, text = message.from_user.id, message.text.strip()
    kind, name, _ = _waiting[uid]
    if text == "বাতিল":
        clear(uid)
        return await message.answer("বাতিল করা হলো।")
    if kind == "setkey":
        from aiogram.filters import CommandObject
        if len(text.split()) != 1:
            return await message.answer("❌ কী-তে ফাঁকা জায়গা থাকে না। আবার পাঠান, বা লিখুন: বাতিল")
        clear(uid)
        return await keys.setkey(message, CommandObject(command="setkey", args=f"{name} {text}"))
    if kind in ("mute", "announce"):
        minutes = mod_time.parse_minutes(text)
        if minutes is None:
            return await message.answer("❌ বোঝা যায়নি (১ মিনিট থেকে ৭ দিন)।\n" + PROMPTS[kind])
        botset.save("mute_minutes" if kind == "mute" else "owner_announce_minutes", str(minutes))
        clear(uid)
        return await message.answer(f"✅ সেভ হয়েছে: {minutes} মিনিট।")
    if not text.isdecimal():
        return await message.answer("❌ শুধু সংখ্যা লিখুন, বা লিখুন: বাতিল")
    clear(uid)
    await message.answer(f"🗑 {memory_log.forget('user_id=?', (int(text),))}টি মেসেজ মুছে ফেলা হয়েছে।")
