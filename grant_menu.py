"""👑 ওনার টুলস → অ্যাডমিনকে ক্ষমতা দিন। আর অ্যাডমিন দেখেন তিনি কী কী পেয়েছেন।"""
from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

import botset
import grants
from admins import (ADMIN_IDS, OWNER_ONLY_SETTING_KEYS, VALID_SECTIONS, extra_admins, is_owner,
                    set_key_permission, set_section_permission,
                    OWNER_ONLY_SECTIONS, has_section_permission)
from db import db

router = Router()
PRIORITY = 1


def _kb(rows):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows])


def admin_list():
    admins = extra_admins()
    rows = [[(f"🛡 {uid}", f"gr:v:{uid}")] for uid in admins[:40]]
    rows.append([("⬅️ ওনার টুলস", "ow:home")])
    text = "🛡 কোন অ্যাডমিনকে ক্ষমতা দেবেন?" if admins else "এখনো কোনো অ্যাডমিন নেই। আগে অ্যাডমিন যোগ করুন।"
    return text, _kb(rows)


def tasks() -> list:
    """দেওয়ার মতো সব কাজ এক তালিকায়: [(ধরন, নাম, শিরোনাম)]। ধরন p = ক্ষমতা, s = সেটিংস বিভাগ।"""
    return ([("s", k, label) for k, label in botset.SECTIONS
             if k in VALID_SECTIONS and k not in OWNER_ONLY_SECTIONS]
            + [("p", n, label) for n, (label, _, _) in grants.POWERS.items()])


def given(uid: int, kind: str, name: str) -> bool:
    return grants.has(uid, name) if kind == "p" else has_section_permission(uid, name)


def detail(uid: int):
    buttons = [(f"{'✅' if given(uid, k, n) else '⛔'} {label}", f"gr:c:{uid}:{k}:{n}") for k, n, label in tasks()]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    rows.append([("🧩 আলাদা আলাদা বোতাম ও সেটিং", f"ap:v:{uid}")])
    rows.append([("✅ সব দিন", f"gr:c:{uid}:all:1"), ("⛔ সব ফিরিয়ে নিন", f"gr:c:{uid}:all:0")])
    rows.append([("⬅️ অ্যাডমিন তালিকা", "gr:l")])
    return (f"🛡 অ্যাডমিন {uid}-কে কী কী কাজ দেবেন?\n✅ = দেওয়া আছে, ⛔ = দেওয়া নেই। যেটি চান চাপুন।", _kb(rows))


def confirm(uid: int, kind: str, name: str):
    """একবার যাচাই: হ্যাঁ / না। na: কী করতে হবে তা callback-এই থাকে, তাই দুইবার চাপলেও উল্টে যায় না।"""
    if kind == "all":
        state, what = name, "সব কাজ"
    else:
        label = {(k, n): text for k, n, text in tasks()}.get((kind, name))
        if label is None:
            return None
        state, what = "0" if given(uid, kind, name) else "1", f"“{label}”"
    question = f"অ্যাডমিন {uid}-কে {what} " + ("দেবেন?" if state == "1" else "থেকে সরাবেন?")
    return question, _kb([[("✅ হ্যাঁ", f"gr:y:{uid}:{kind}:{name}:{state}"), ("❌ না", f"gr:v:{uid}")]])


def give_all(uid: int, by: int) -> None:
    for name in grants.POWERS:
        grants.set_power(uid, name, True, by)
    for section in VALID_SECTIONS:
        set_section_permission(uid, section, True, by)
    for item in botset.SETTINGS:
        if item.key in OWNER_ONLY_SETTING_KEYS or item.section in ("pay", "whatsapp"):
            set_key_permission(uid, item.key, True, by)


@router.callback_query(F.data.startswith("gr:"))
async def click(query: CallbackQuery):
    await query.answer()
    by = query.from_user.id
    if not is_owner(by):
        return
    parts = query.data.split(":")
    action = parts[1]
    if action == "l":
        text, markup = admin_list()
    else:
        uid = int(parts[2])
        if uid not in ADMIN_IDS or is_owner(uid):
            return
        view = None
        if action == "c":
            view = confirm(uid, parts[3], parts[4])
        elif action == "y":
            kind, name, state = parts[3], parts[4], parts[5] == "1"
            if kind == "p":
                grants.set_power(uid, name, state, by)
            elif kind == "s":
                set_section_permission(uid, name, state, by)
            elif state:
                give_all(uid, by)
            else:
                db.execute("DELETE FROM admin_permissions WHERE user_id=?", (uid,))
        text, markup = view or detail(uid)
    await query.message.edit_text(text, reply_markup=markup)


@router.callback_query(F.data == "pw:mine")
async def my_powers(query: CallbackQuery):
    await query.answer()
    names = grants.mine(query.from_user.id)
    lines = [f"{grants.POWERS[n][0]}: " + " ".join("/" + c for c in grants.POWERS[n][1]) for n in names]
    await query.message.answer("🧰 Owner আপনাকে যা দিয়েছেন:\n" + "\n".join(lines) if lines else "কোনো বিশেষ ক্ষমতা নেই।")
