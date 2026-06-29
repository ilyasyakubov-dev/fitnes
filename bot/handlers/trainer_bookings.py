from aiogram import Router, F, Bot
from aiogram.enums import ParseMode
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

import bot.database as db
from bot.utils import STATUS_EMOJI, _notify_client

router = Router()


@router.message(F.text == "📋 Bronlar")
async def trainer_bookings(msg: Message):
    user = db.get_user(msg.from_user.id)
    if not user or user["role"] != "trainer":
        return
    trainer = db.get_trainer_by_user(user["id"])
    if not trainer:
        return

    builder = InlineKeyboardBuilder()
    builder.button(text="🕐 Kutilayotgan", callback_data="blist:pending")
    builder.button(text="✅ Tasdiqlangan", callback_data="blist:confirmed")
    builder.button(text="📜 Tarix", callback_data="blist:history")
    builder.adjust(2)
    await msg.answer("📋 Qaysi bronlarni ko'rmoqchisiz?", reply_markup=builder.as_markup())


@router.callback_query(F.data.startswith("blist:"))
async def trainer_booking_list(cb: CallbackQuery):
    filter_type = cb.data.split(":")[1]
    user = db.get_user(cb.from_user.id)
    trainer = db.get_trainer_by_user(user["id"])
    if not trainer:
        return await cb.answer("Trener topilmadi.", show_alert=True)

    rows = db.get_bookings_for_trainer(trainer["id"], filter_type)

    if not rows:
        return await cb.answer("Bronlar yo'q.", show_alert=True)

    for row in rows:
        text = (
            f"👤 {row['full_name']} ({row['phone']})\n"
            f"📅 {row['book_date']} | {row['start_time']}–{row['end_time']}\n"
            f"📝 {row['client_note'] or '—'}\n"
            f"Status: {STATUS_EMOJI.get(row['status'], row['status'])}"
        )
        builder = InlineKeyboardBuilder()
        if row["status"] == "pending":
            builder.button(text="✅ Tasdiqlash", callback_data=f"bconf:{row['id']}")
            builder.button(text="❌ Rad etish", callback_data=f"brej:{row['id']}")
            builder.adjust(2)
        elif row["status"] == "confirmed":
            builder.button(text="🏁 Yakunlash", callback_data=f"bcomp:{row['id']}")
            builder.button(text="🚫 Bekor qilish", callback_data=f"bcan:{row['id']}")
            builder.adjust(2)
        await cb.message.answer(
            text,
            reply_markup=builder.as_markup() if row["status"] in ("pending", "confirmed") else None
        )

    await cb.answer()


@router.callback_query(F.data.startswith("bconf:"))
async def booking_confirm(cb: CallbackQuery, bot: Bot):
    book_id = int(cb.data.split(":")[1])
    db.update_booking_status(book_id, 'confirmed')
    row = db.get_booking_details(book_id)
    if row:
        await cb.message.edit_text(f"✅ Bron #{book_id} tasdiqlandi!")
        await _notify_client(
            bot, row["tg_id"],
            f"✅ *Broniz tasdiqlandi!*\n\n"
            f"🏋️ Trener: {row['trainer_name']}\n"
            f"📅 {row['book_date']} soat {row['start_time']}–{row['end_time']}"
        )
    await cb.answer()


@router.callback_query(F.data.startswith("brej:"))
async def booking_reject(cb: CallbackQuery, bot: Bot):
    book_id = int(cb.data.split(":")[1])
    db.update_booking_status(book_id, 'rejected')
    row = db.get_booking_details(book_id)
    if row:
        await cb.message.edit_text(f"❌ Bron #{book_id} rad etildi.")
        await _notify_client(
            bot, row["tg_id"],
            f"❌ *Afsuski, broniz rad etildi.*\n\n"
            f"🏋️ Trener: {row['trainer_name']}\n"
            f"📅 {row['book_date']} soat {row['start_time']}–{row['end_time']}\n\n"
            f"Iltimos, boshqa vaqtni tanlang."
        )
    await cb.answer()


@router.callback_query(F.data.startswith("bcomp:"))
async def booking_complete(cb: CallbackQuery, bot: Bot):
    book_id = int(cb.data.split(":")[1])
    db.update_booking_status(book_id, 'completed')
    row = db.get_booking_for_client_notification(book_id)
    if row:
        await cb.message.edit_text(f"🏁 Bron #{book_id} yakunlandi!")
        # Mijozga reyting so'rash
        builder = InlineKeyboardBuilder()
        for i in range(1, 6):
            builder.button(text="⭐" * i, callback_data=f"rate:{book_id}:{i}")
        builder.adjust(1)
        try:
            await bot.send_message(
                row["tg_id"],
                "🏁 Mashg'ulot yakunlandi! Treneringizni baholang:",
                reply_markup=builder.as_markup()
            )
        except Exception:
            pass
    await cb.answer()


@router.callback_query(F.data.startswith("bcan:"))
async def booking_cancel_trainer(cb: CallbackQuery, bot: Bot):
    book_id = int(cb.data.split(":")[1])
    db.update_booking_status(book_id, 'cancelled')
    row = db.get_booking_for_client_notification(book_id)
    if row:
        await cb.message.edit_text("🚫 Bron bekor qilindi.")
        await _notify_client(bot, row["tg_id"], "🚫 Trener bronni bekor qildi. Boshqa vaqt tanlashingiz mumkin.")
    await cb.answer()
