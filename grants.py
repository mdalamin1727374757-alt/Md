"""Owner যে কোনো সময় নিজের যে কোনো কাজ নির্দিষ্ট অ্যাডমিনকে দিতে বা ফিরিয়ে নিতে পারেন।
(অ্যাডমিন যোগ/বাদ ও অনুমতি দেওয়া কখনো অন্যকে দেওয়া যায় না।)"""
import time

from db import db

PREFIX = "power:"
# নাম: (শিরোনাম, কমান্ড, বোতামের callback-এর শুরু)
POWERS = {
    "keys": ("🔑 API কী", ("setkey", "delkey", "keys"), ()),
    "backup": ("💾 ব্যাকআপ/রিস্টোর", ("backup", "backups", "delbackup", "restore", "cloudbackup", "cloudrestore", "datacheck"), ("bkdel:",)),
    "wipe": ("⚠️ সব ডাটা মোছা", ("clear_all_data",), ("wipe:",)),
    "memory": ("🧠 মনে রাখা মেসেজ", ("memory", "forget", "forget_chat", "forget_all"), ("memwipe:",)),
    "modtime": ("⏱ মিউট/ব্যানের সময়", ("modtime", "mutetime"), ("mt:",)),
    "broadcast": ("📣 ব্রডকাস্ট", ("broadcast",), ()),
    "emergency": ("🛑 Emergency Stop", ("emergency_stop", "emergency_resume", "emergency_status"), ()),
    "offers": ("🏷 অফার ও ঘোষণা", ("offer", "vipoffer", "flash", "announce", "postlink", "besttime", "dashboard",
                                    "setguide", "wm", "proofread", "speed", "userdelay"), ()),
    "ai": ("🤖 AI নিয়ন্ত্রণ", ("ai_persona", "ai_agents", "ai_instruction", "ai_master", "ai_group", "ai_usage"), ()),
    "sms": ("📲 SMS পেমেন্ট", ("smssetup", "smsstatus"), ()),
    "logs": ("🧾 অ্যাডমিন লগ ও নিরাপত্তা", ("adminlog", "security_confirm"), ()),
    "pay": ("💳 বিকাশ/নগদ সেটিংস", (), ()),
    "whatsapp": ("📱 WhatsApp নম্বর", (), ()),
    "data": ("📊 ডেটা ও রিপোর্ট", ("monitor", "errors", "dbcheck", "testmode", "update_check"), ()),
}


# মূলত শুধু-Owner বিভাগ → যে ক্ষমতা দিলে খোলে
SECTION_POWER = {"backup": "backup", "pay": "pay", "whatsapp": "whatsapp", "sms": "sms", "data": "data",
                 "security": "logs"}


def section_granted(user_id, section: str) -> bool:
    return section in SECTION_POWER and has(user_id, SECTION_POWER[section])


def key_granted(user_id, key: str) -> bool:
    """কোনো ক্ষমতার ভেতরে পড়া সেটিং। এআই কী শুধু "API কী" ক্ষমতায়।"""
    import botset
    item = botset.BY_KEY.get(key)
    if not item:
        return False
    if item.secret:
        return has(user_id, "keys")
    return section_granted(user_id, item.section) or (item.section == "ai" and has(user_id, "ai"))


def has(user_id, name: str) -> bool:
    from admins import ADMIN_IDS
    if user_id is None or int(user_id) not in ADMIN_IDS:
        return False
    row = db.execute("SELECT allowed FROM admin_permissions WHERE user_id=? AND section=?",
                     (int(user_id), PREFIX + name)).fetchone()
    return bool(row and row[0])


def command_allowed(user_id, command: str) -> bool:
    command = command.lstrip("/").split("@", 1)[0]
    return any(command in commands and has(user_id, name) for name, (_, commands, _) in POWERS.items())


def event_allowed(event) -> bool:
    """এই মেসেজ/বোতামের কাজটি কি Owner এই অ্যাডমিনকে দিয়েছেন?"""
    uid = getattr(getattr(event, "from_user", None), "id", None)
    data = getattr(event, "data", None)
    if isinstance(data, str):
        return any(data.startswith(prefixes) and has(uid, name)
                   for name, (_, _, prefixes) in POWERS.items() if prefixes)
    text = getattr(event, "text", None) or getattr(event, "caption", None)
    if isinstance(text, str) and text.startswith("/") and text.split():
        return command_allowed(uid, text.split()[0])
    return False


def mine(user_id) -> list:
    return [name for name in POWERS if has(user_id, name)]


def set_power(user_id: int, name: str, allowed: bool, by: int) -> bool:
    from admins import ADMIN_IDS, is_owner
    if not is_owner(by) or is_owner(user_id) or user_id not in ADMIN_IDS or name not in POWERS:
        return False
    db.execute("INSERT INTO admin_permissions(user_id,section,allowed,updated_by,updated) VALUES(?,?,?,?,?) "
               "ON CONFLICT(user_id,section) DO UPDATE SET allowed=excluded.allowed,updated_by=excluded.updated_by,updated=excluded.updated",
               (int(user_id), PREFIX + name, int(bool(allowed)), int(by), time.time()))
    return True
