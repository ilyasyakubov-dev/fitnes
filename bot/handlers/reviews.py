import json
from aiogram import Router, F
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove
from aiogram.utils.keyboard import InlineKeyboardBuilder

import bot.database as db
from bot.states import LeaveReview
from bot.utils import stars_display
from bot.keyboards import get_no_comment_keyboard

router = Router()


@router.callback_query(F.data.startswith("rate:"))
async def leave_review(cb: CallbackQuery, state: FSMContext):
    _, book_id, stars = cb.data.split(":")
    book_id, stars = int(book_id), int(stars)

    existing = db.get_review_existence(book_id)
    if existing:
        return await cb.answer("Siz allaqachon baho bergansiz.", show_alert=True)

    booking = db.get_booking_details(book_id)
    if not booking:
        return await cb.answer("Bron topilmadi.", show_alert=True)

    await state.update_data(book_id=book_id, stars=stars, trainer_id=booking["trainer_id"])
    await state.set_state(LeaveReview.comment)
    kb = get_no_comment_keyboard()
    await cb.message.answer(
        f"{'⭐' * stars} — Rahmat! Izoh qoldirmoqchimisiz?",
        reply_markup=kb
    )
    await cb.answer()


@router.message(LeaveReview.comment)
async def save_review(msg: Message, state: FSMContext):
    data = await state.get_data()
    comment = None if msg.text == "⏩ Izohsiz" else msg.text.strip()
    user = db.get_user(msg.from_user.id)
    if not user:
        await state.clear()
        return

    db.add_review(data["book_id"], user["id"], data["trainer_id"], data["stars"], comment)
    db.update_trainer_rating(data["trainer_id"])

    await state.clear()
    await msg.answer(
        f"⭐ Bahoyingiz saqlandi! {'⭐' * data['stars']}",
        reply_markup=ReplyKeyboardRemove()
    )


@router.message(F.text == "⭐ Reytinglar")
async def top_trainers(msg: Message):
    rows = db.get_top_trainers()

    if not rows:
        return await msg.answer("⭐ Hali baholangan trenerlar yo'q.")

    text = "⭐ *Top trenerlar:*\n\n"
    for i, t in enumerate(rows, 1):
        specs = json.loads(t["specializations"] or "[]")
        text += (
            f"{i}. *{t['full_name']}* — {', '.join(specs[:2])}\n"
            f"   {stars_display(t['rating'], t['rating_count'])}\n"
            f"   💰 {t['price_per_hour']:,.0f} so'm/soat\n\n"
        )
    await msg.answer(text, parse_mode=ParseMode.MARKDOWN)
