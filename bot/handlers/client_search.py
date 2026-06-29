import json
from datetime import date, timedelta
# pyrefly: ignore [missing-import]
from aiogram import Router, F, Bot
# pyrefly: ignore [missing-import]
from aiogram.enums import ParseMode
# pyrefly: ignore [missing-import]
from aiogram.fsm.context import FSMContext
# pyrefly: ignore [missing-import]
from aiogram.types import Message, CallbackQuery
# pyrefly: ignore [missing-import]
from aiogram.utils.keyboard import InlineKeyboardBuilder

import bot.database as db
from bot.states import BookSession
from bot.utils import (
    DAYS_UZ,
    SPECIALIZATIONS,
    stars_display,
    generate_time_slots,
    slots_overlap,
    _notify_client
)
from bot.keyboards import get_skip_keyboard

router = Router()


@router.message(F.text == "🔍 Trener qidirish")
async def search_trainer(msg: Message, state: FSMContext):
    user = db.get_user(msg.from_user.id)
    if not user or user["role"] != "client":
        return

    builder = InlineKeyboardBuilder()
    for sp in SPECIALIZATIONS:
        builder.button(text=sp, callback_data=f"filter_sp:{sp}")
    builder.button(text="👁 Hammasini ko'rish", callback_data="filter_sp:all")
    builder.adjust(2)
    await state.set_state(BookSession.choose_trainer)
    await msg.answer("🔍 Mutaxassislik bo'yicha filtrlang:", reply_markup=builder.as_markup())


@router.callback_query(BookSession.choose_trainer, F.data.startswith("filter_sp:"))
async def filter_trainers(cb: CallbackQuery, state: FSMContext):
    sp_filter = cb.data.split(":", 1)[1]
    rows = db.get_active_trainers_by_specialization(sp_filter)

    if not rows:
        return await cb.answer("Bu bo'yicha trener topilmadi.", show_alert=True)

    await cb.message.answer(f"🏋️ *{len(rows)} ta trener topildi:*", parse_mode=ParseMode.MARKDOWN)
    for t in rows:
        specs = json.loads(t["specializations"] or "[]")
        text = (
            f"👤 *{t['full_name']}*\n"
            f"🏅 {', '.join(specs)}\n"
            f"📍 {t['gym_address'] or '—'}\n"
            f"💰 {t['price_per_hour']:,.0f} so'm/soat\n"
            f"{stars_display(t['rating'], t['rating_count'])}"
        )
        builder = InlineKeyboardBuilder()
        builder.button(text="📅 Bron qilish", callback_data=f"book:{t['id']}")
        builder.button(text="📍 Lokatsiya", callback_data=f"location:{t['id']}")
        builder.adjust(2)
        await cb.message.answer(text, reply_markup=builder.as_markup(), parse_mode=ParseMode.MARKDOWN)

    await cb.answer()


@router.callback_query(F.data.startswith("location:"))
async def send_trainer_location(cb: CallbackQuery):
    t_id = int(cb.data.split(":")[1])
    t = db.get_trainer_by_id(t_id)
    if t and t["gym_lat"] and t["gym_lon"]:
        await cb.message.answer_location(latitude=t["gym_lat"], longitude=t["gym_lon"])
        await cb.message.answer(f"📍 {t['gym_address']}\n☎️ {t['gym_phone'] or '—'}")
    else:
        await cb.answer("Lokatsiya kiritilmagan.", show_alert=True)
    await cb.answer()


@router.callback_query(F.data.startswith("book:"))
async def book_trainer_date(cb: CallbackQuery, state: FSMContext):
    t_id = int(cb.data.split(":")[1])
    await state.update_data(trainer_id=t_id)

    # Keyingi 14 kun
    today = date.today()
    builder = InlineKeyboardBuilder()
    available_days = db.get_trainer_schedule_days(t_id)

    for i in range(14):
        d = today + timedelta(days=i)
        dow = d.weekday()  # 0=Monday
        if dow in available_days:
            label = f"{DAYS_UZ[dow]} ({d.strftime('%d.%m')})"
            builder.button(text=label, callback_data=f"date:{d.isoformat()}")

    if not builder._button_grid and not builder._inline_keyboard:
        return await cb.answer("Trenerda ish vaqtlari belgilanmagan.", show_alert=True)

    builder.adjust(2)
    await state.set_state(BookSession.choose_date)
    await cb.message.answer("📅 Qaysi kuni mashg'ulot qilmoqchisiz?", reply_markup=builder.as_markup())
    await cb.answer()


@router.callback_query(BookSession.choose_date, F.data.startswith("date:"))
async def book_choose_slot(cb: CallbackQuery, state: FSMContext):
    chosen_date = cb.data.split(":")[1]
    await state.update_data(book_date=chosen_date)
    data = await state.get_data()
    t_id = data["trainer_id"]

    d = date.fromisoformat(chosen_date)
    dow = d.weekday()

    schedules = db.get_schedules_by_day(t_id, dow)
    booked = db.get_booked_slots(t_id, chosen_date)

    builder = InlineKeyboardBuilder()
    found = False
    for sch in schedules:
        slots = generate_time_slots(sch["start_time"], sch["end_time"], sch["slot_min"])
        for (s, e) in slots:
            is_busy = any(slots_overlap(s, e, bs, be) for bs, be in booked)
            if not is_busy:
                builder.button(text=f"{s}–{e}", callback_data=f"slot:{s}:{e}")
                found = True

    if not found:
        return await cb.answer("Bu kunda bo'sh vaqt yo'q.", show_alert=True)

    builder.adjust(3)
    await state.set_state(BookSession.choose_slot)
    await cb.message.answer(
        f"🕐 {chosen_date} uchun bo'sh vaqtni tanlang:",
        reply_markup=builder.as_markup()
    )
    await cb.answer()


@router.callback_query(BookSession.choose_slot, F.data.startswith("slot:"))
async def book_slot_chosen(cb: CallbackQuery, state: FSMContext):
    _, start, end = cb.data.split(":")
    await state.update_data(start_time=start, end_time=end)
    await state.set_state(BookSession.note)
    kb = get_skip_keyboard()
    await cb.message.answer(
        "📝 Trenerga izoh qoldiring (maqsad, muammolar, savollar):\n"
        "Yoki o'tkazib yuboring.",
        reply_markup=kb
    )
    await cb.answer()


@router.message(BookSession.note)
async def book_note(msg: Message, state: FSMContext):
    note = None if msg.text == "⏩ O'tkazib yuborish" else msg.text.strip()
    await state.update_data(note=note)
    data = await state.get_data()

    t = db.get_trainer_by_id(data["trainer_id"])
    if not t:
        await state.clear()
        return

    text = (
        f"📋 *Bron ma'lumotlari:*\n\n"
        f"👤 Trener: {t['full_name']}\n"
        f"📅 Sana: {data['book_date']}\n"
        f"🕐 Vaqt: {data['start_time']}–{data['end_time']}\n"
        f"💰 Narx: {t['price_per_hour']:,.0f} so'm\n"
        f"📝 Izoh: {note or '—'}\n\n"
        f"Tasdiqlaysizmi?"
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Ha, bron qilish", callback_data="confirm_book")
    builder.button(text="❌ Bekor qilish", callback_data="cancel_book")
    builder.adjust(2)
    await state.set_state(BookSession.confirm)
    await msg.answer(text, reply_markup=builder.as_markup(), parse_mode=ParseMode.MARKDOWN)


@router.callback_query(BookSession.confirm, F.data == "confirm_book")
async def book_confirmed(cb: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    user = db.get_user(cb.from_user.id)
    if not user:
        await state.clear()
        return

    book_id = db.create_booking(
        client_id=user["id"],
        trainer_id=data["trainer_id"],
        book_date=data["book_date"],
        start_time=data["start_time"],
        end_time=data["end_time"],
        client_note=data.get("note")
    )

    t_row = db.get_trainer_by_id(data["trainer_id"])

    await state.clear()
    await cb.message.edit_text(
        "✅ Bron yuborildi! Trener tasdiqlashini kuting.\n"
        f"Bron raqami: #{book_id}"
    )

    # Trenerga bildirishnoma
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Tasdiqlash", callback_data=f"bconf:{book_id}")
    builder.button(text="❌ Rad etish", callback_data=f"brej:{book_id}")
    builder.adjust(2)
    if t_row:
        try:
            await bot.send_message(
                t_row["tg_id"],
                f"🔔 *Yangi bron so'rovi!*\n\n"
                f"👤 Mijoz: {user['full_name']} ({user['phone']})\n"
                f"📅 {data['book_date']} | {data['start_time']}–{data['end_time']}\n"
                f"📝 {data.get('note') or '—'}",
                reply_markup=builder.as_markup(),
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception as e:
            pass


@router.callback_query(BookSession.confirm, F.data == "cancel_book")
async def book_cancelled(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text("🚫 Bron bekor qilindi.")
    await cb.answer()
