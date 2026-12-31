"""Owner বোতাম চেপে ঠিক করেন: কখন মিউট/ব্যান, কতক্ষণ মিউট, ঘোষণার বিরতি। কমান্ড: /modtime"""
from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import botset
from admins import OWNER

router = Router()
PRIORITY = 1

# সেটিং: (শিরোনাম, [(বোতাম, মান)])
ROWS = {
    "mute_after": ("🔇 কত নম্বর ভুলে মিউট", [("১ম", "1"), ("২য়", "2"), ("৩য়", "3"), ("৫ম", "5")]),
    "mute_minutes": ("⏱ কতক্ষণ মিউট", [("৫মি", "5"), ("১০মি", "10"), ("৩০মি", "30"), ("১ঘ", "60"),
                                        ("৬ঘ", "360"), ("১দিন", "1440"), ("৭দিন", "10080")]),
    "mute_double_on": ("✖️২ প্রতিবার মিউটের সময় দ্বিগুণ", [("চালু", "1"), ("বন্ধ", "0")]),
    "ban_on": ("⛔ ব্যান", [("চালু", "1"), ("বন্ধ", "0")]),
    "ban_after": ("⛔ কত নম্বর ভুলে ব্যান", [("৩", "3"), ("৫", "5"), ("৭", "7"), ("১০", "10")]),
    "warn_delete_seconds": ("🧹 সতর্ক-মেসেজ কতক্ষণ থাকবে", [("১০সে", "10"), ("২০সে", "20"), ("১মি", "60"), ("৫মি", "300")]),
    "owner_announce_minutes": ("📢 Owner-ঘোষণার বিরতি", [("৩০মি", "30"), ("১ঘ", "60"), ("৬ঘ", "360"), ("১দিন", "1440")]),
}


def view():
    keyboard = []
    for key, (title, choices) in ROWS.items():
        current = botset.get(key)
        keyboard.append([InlineKeyboardButton(text=title, callback_data="mt:info")])
        buttons = [InlineKeyboardButton(text=("✅" if current == v else "") + label, callback_data=f"mt:{key}:{v}")
                   for label, v in choices]
        keyboard += [buttons[i:i + 4] for i in range(0, len(buttons), 4)]
    text = (f"⚙️ এখন: {botset.get('mute_after')} নম্বর ভুলে মিউট, {botset.get('mute_minutes')} মিনিট। "
            + (f"{botset.get('ban_after')} নম্বরে ব্যান।" if botset.get_bool("ban_on") else "ব্যান বন্ধ।")
            + "\nবোতাম চেপে বদলান। অন্য মিউট-সময়: /mutetime 90 (মিনিট), /mutetime 2h বা 3d")
    return text, InlineKeyboardMarkup(inline_keyboard=keyboard)


def parse_minutes(raw: str):
    raw = (raw or "").strip().lower()
    unit = {"m": 1, "h": 60, "d": 1440}.get(raw[-1:], None)
    number = raw[:-1] if unit else raw
    if not number.isdecimal():
        return None
    minutes = int(number) * (unit or 1)
    return minutes if 1 <= minutes <= 10080 else None


@router.message(Command("modtime"), F.chat.type == "private", OWNER)
async def modtime(message: Message):
    text, markup = view()
    await message.answer(text, reply_markup=markup)


@router.message(Command("mutetime"), F.chat.type == "private", OWNER)
async def mutetime(message: Message, command: CommandObject):
    minutes = parse_minutes(command.args)
    if minutes is None:
        return await message.answer("লিখুন: /mutetime 90 বা /mutetime 2h বা /mutetime 3d (সর্বোচ্চ ৭ দিন)")
    botset.save("mute_minutes", str(minutes))
    await message.answer(f"✅ মিউটের সময় {minutes} মিনিট।")


@router.callback_query(F.data.startswith("mt:"), OWNER)
async def choose(query: CallbackQuery):
    parts = query.data.split(":")
    if len(parts) != 3 or parts[1] not in ROWS or parts[2] not in [v for _, v in ROWS[parts[1]][1]]:
        return await query.answer()
    if botset.get(parts[1]) == parts[2]:
        return await query.answer("এটাই চালু আছে")
    botset.save(parts[1], parts[2])
    await query.answer("✅ সেভ হয়েছে")
    text, markup = view()
    await query.message.edit_text(text, reply_markup=markup)
