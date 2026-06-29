# pyrefly: ignore [missing-import]
from aiogram import Router, F, Bot
# pyrefly: ignore [missing-import]
from aiogram.enums import ParseMode
# pyrefly: ignore [missing-import]
from aiogram.types import Message, CallbackQuery
# pyrefly: ignore [missing-import]
from aiogram.utils.keyboard import InlineKeyboardBuilder

import bot.database as db
from bot.utils import STATUS_EMOJI, _notify_client

# pyrefly: ignore [unknown-name]
router = Router()


# pyrefly: ignore [unknown-name]
@router.message(F.text == "📋 Mening bronlarim")
async def client_bookings(msg: Message):
    user = db.get_user(msg.from_user.id)
    if not user or user["role"] != "client":
        return

    rows = db.get_client_bookings(user["id"])

    if not rows:
        return await msg.answer("📋 Hali bronlar yo'q.")

    for row in rows:
        text = (
            f"🏋️ *{row['trainer_name']}*\n"
            f"📅 {row['book_date']} | {row['start_time']}–{row['end_time']}\n"
            f"Status: {STATUS_EMOJI.get(row['status'], row['status'])}"
        )
        builder = InlineKeyboardBuilder()
        if row["status"] in ("pending", "confirmed"):
            builder.button(text="🚫 Bekor qilish", callback_data=f"client_cancel:{row['id']}")
        await msg.answer(
            text,
            reply_markup=builder.as_markup() if row["status"] in ("pending", "confirmed") else None,
            parse_mode=ParseMode.MARKDOWN,
        )


# pyrefly: ignore [unknown-name]
@router.callback_query(F.data.startswith("client_cancel:"))
# pyrefly: ignore [unknown-name]
async def client_cancel_booking(cb: CallbackQuery, bot: Bot):
    book_id = int(cb.data.split(":")[1])
    db.update_booking_status(book_id, 'cancelled')
    row = db.get_booking_for_trainer_notification(book_id)
    await cb.message.edit_text("🚫 Bron bekor qilindi.")
    if row:
        await _notify_client(bot, row["tg_id"], f"🚫 Mijoz bron #{book_id}ni bekor qildi.")
    await cb.answer()
