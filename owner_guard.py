"""Owner-কে কোনো অবস্থাতেই ব্যান/মিউট করা যাবে না: টেলিগ্রামে অনুরোধ যাওয়ার আগেই আটকায়।"""
import logging

from aiogram.methods import BanChatMember, RestrictChatMember

from owner_lock import is_real_owner


async def middleware(make_request, bot, method):
    if isinstance(method, (BanChatMember, RestrictChatMember)) and is_real_owner(method.user_id):
        logging.warning("Owner-কে ব্যান/মিউট করার চেষ্টা আটকানো হয়েছে")
        return True
    return await make_request(bot, method)
