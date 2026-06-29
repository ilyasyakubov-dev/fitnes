from datetime import datetime, timedelta
import logging
from aiogram import Bot
from aiogram.enums import ParseMode

logger = logging.getLogger(__name__)

DAYS_UZ = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]
SPECIALIZATIONS = ["Bodibilding 💪", "Krossfit 🔥", "Yoga 🧘", "Pilates 🌸",
                   "Boks 🥊", "Futbol ⚽", "Suzish 🏊", "Yugurish 🏃", "Boshqa 🏅"]

STATUS_EMOJI = {
    "pending": "🕐 Kutilmoqda",
    "confirmed": "✅ Tasdiqlangan",
    "rejected": "❌ Rad etilgan",
    "cancelled": "🚫 Bekor qilindi",
    "completed": "🏁 Yakunlandi",
}


def stars_display(rating: float, count: int) -> str:
    if count == 0:
        return "⭐ Hali baholanmagan"
    filled = round(rating)
    return "⭐" * filled + "☆" * (5 - filled) + f" ({rating}/5, {count} ta baho)"


def generate_time_slots(start: str, end: str, duration_min: int):
    """'HH:MM' formatda slot ro'yxati"""
    slots = []
    fmt = "%H:%M"
    cur = datetime.strptime(start, fmt)
    fin = datetime.strptime(end, fmt)
    delta = timedelta(minutes=duration_min)
    while cur + delta <= fin:
        slots.append((cur.strftime(fmt), (cur + delta).strftime(fmt)))
        cur += delta
    return slots


def slots_overlap(s1, e1, s2, e2) -> bool:
    return s1 < e2 and s2 < e1


async def _notify_client(bot: Bot, client_tg_id: int, text: str):
    try:
        await bot.send_message(client_tg_id, text, parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        logger.warning(f"Mijozni xabardor qilib bo'lmadi ({client_tg_id}): {e}")
