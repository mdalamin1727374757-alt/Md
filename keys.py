"""Owner টেলিগ্রাম থেকেই API কী বসাতে পারেন: /setkey নাম মান · /delkey নাম · /keys"""
import logging
import os

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from admins import OWNER
from db import db, get_setting, set_setting

router = Router()
PRIORITY = 1

# নাম → সেটিং-কী (এআই কোড আগে থেকেই এগুলো পড়ে)
AI_KEYS = {
    "GEMINI_API_KEY": "gemini_key", "GROQ_API_KEY": "groq_key",
    "AI_API_KEY": "ai_openai_key", "AI_BASE_URL": "ai_openai_base",
    "GROUP_GEMINI_API_KEY": "group_gemini_key", "GROUP_GROQ_API_KEY": "group_groq_key",
    "GROUP_AI_API_KEY": "group_ai_openai_key",
}
# ক্লাউড ব্যাকআপের কী (চলার সময় environment থেকে পড়া হয়)
ENV_KEYS = ("S3_BUCKET", "S3_ENDPOINT_URL", "S3_REGION", "S3_ACCESS_KEY_ID",
            "S3_SECRET_ACCESS_KEY", "S3_PREFIX")
_original = {name: os.environ.get(name) for name in ENV_KEYS}

def _stored(name: str) -> str:
    """ডাটাবেসে ক্লাউড কী যে নামে থাকে।"""
    return f"env_{name}"


for _name in ENV_KEYS:  # চালুর সময় আগে বসানো কী ফিরিয়ে আনে
    _saved = get_setting(_stored(_name), "")
    if _saved:
        os.environ[_name] = _saved


def _names() -> str:
    return "\n".join([*AI_KEYS, *ENV_KEYS])


def _status(name: str) -> str:
    if name in AI_KEYS:
        value = get_setting(AI_KEYS[name], "") or os.getenv(name, "")
    else:
        value = os.getenv(name, "")
    return f"{'✅' if value else '➖'} {name}"  # মান কখনো দেখানো হয় না


async def _hide(message: Message) -> str:
    try:
        await message.delete()
        return ""
    except Exception:
        logging.info("কী-সহ মেসেজ মোছা যায়নি")
        return "\n⚠️ কী লেখা মেসেজটি নিজে মুছে দিন।"


@router.message(Command("setkey"), F.chat.type == "private", OWNER)
async def setkey(message: Message, command: CommandObject):
    parts = (command.args or "").split()
    if len(parts) != 2 or parts[0].upper() not in (*AI_KEYS, *ENV_KEYS):
        note = await _hide(message) if parts else ""
        return await message.answer("ব্যবহার: /setkey নাম কী\n\nনামগুলো:\n" + _names() + note)
    name, value = parts[0].upper(), parts[1]
    note = await _hide(message)
    if name in AI_KEYS:
        set_setting(AI_KEYS[name], value)
    else:
        set_setting(_stored(name), value)
        os.environ[name] = value
    await message.answer(f"✅ {name} সেভ হয়েছে।" + (" পরীক্ষা: /aitest" if name in AI_KEYS else "") + note)


@router.message(Command("delkey"), F.chat.type == "private", OWNER)
async def delkey(message: Message, command: CommandObject):
    name = (command.args or "").strip().upper()
    if name not in (*AI_KEYS, *ENV_KEYS):
        return await message.answer("ব্যবহার: /delkey নাম\n\n" + _names())
    if name in AI_KEYS:
        db.execute("DELETE FROM settings WHERE key=?", (AI_KEYS[name],))
    else:
        db.execute("DELETE FROM settings WHERE key=?", (_stored(name),))
        if _original[name] is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = _original[name]
    await message.answer(f"🗑 বট থেকে বসানো {name} মুছে ফেলা হয়েছে। (Render-এ দেওয়া থাকলে সেটি চলবে।)")


@router.message(Command("keys"), F.chat.type == "private", OWNER)
async def keys_list(message: Message):
    await message.answer("🔑 কী-এর অবস্থা:\n" + "\n".join(map(_status, (*AI_KEYS, *ENV_KEYS)))
                         + "\n\nবসাতে: /setkey নাম কী\nমুছতে: /delkey নাম")


@router.message(Command("setkey"), F.chat.type != "private", OWNER)
async def setkey_in_group(message: Message):
    note = await _hide(message)
    await message.answer("🔒 কী শুধু বটের ইনবক্সে বসান। যে কী গ্রুপে লিখেছেন সেটি বদলে ফেলুন।" + note)
