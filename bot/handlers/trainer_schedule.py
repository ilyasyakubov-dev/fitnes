from datetime import datetime
from aiogram import Router, F
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

import bot.database as db
from bot.states import AddSchedule
from bot.utils import DAYS_UZ

router = Router()


@router.message(F.text == "📅 Mening jadvalim")
async def trainer_schedule_menu(msg: Message):
    user = db.get_user(msg.from_user.id)
    if not user or user["role"] != "trainer":
        return await msg.answer("❗ Bu bo'lim faqat trenerlar uchun.")
    trainer = db.get_trainer_by_user(user["id"])
    if not trainer:
        return await msg.answer("❗ Trener profili topilmadi.")

    schedules = db.get_schedules(trainer["id"])

    if not schedules:
        text = "📅 Hali ish vaqtlari qo'shilmagan."
    else:
        text = "📅 *Sizning ish jadvalingiz:*\n\n"
        for s in schedules:
            text += (f"• {DAYS_UZ[s['day_of_week']]}: "
                     f"{s['start_time']} – {s['end_time']} "
                     f"({s['slot_min']} daqiqalik seansi)\n")

    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Yangi vaqt qo'shish", callback_data="add_schedule")
    builder.button(text="🗑️ Vaqtni o'chirish", callback_data="del_schedule")
    builder.adjust(1)

    await msg.answer(text, reply_markup=builder.as_markup(), parse_mode=ParseMode.MARKDOWN)


@router.callback_query(F.data == "add_schedule")
async def add_schedule_start(cb: CallbackQuery, state: FSMContext):
    builder = InlineKeyboardBuilder()
    for i, day in enumerate(DAYS_UZ):
        builder.button(text=day, callback_data=f"day:{i}")
    builder.adjust(2)
    await state.set_state(AddSchedule.day)
    await cb.message.answer("📆 Qaysi kun?", reply_markup=builder.as_markup())
    await cb.answer()


@router.callback_query(AddSchedule.day, F.data.startswith("day:"))
async def add_schedule_day(cb: CallbackQuery, state: FSMContext):
    day = int(cb.data.split(":")[1])
    await state.update_data(day=day)
    await state.set_state(AddSchedule.start)
    await cb.message.answer(
        f"🕐 {DAYS_UZ[day]} uchun ish *boshlanish* vaqtini kiriting\n(masalan: 09:00):",
        parse_mode=ParseMode.MARKDOWN
    )
    await cb.answer()


@router.message(AddSchedule.start)
async def add_schedule_start_time(msg: Message, state: FSMContext):
    try:
        datetime.strptime(msg.text.strip(), "%H:%M")
    except ValueError:
        return await msg.answer("❗ Format: HH:MM (masalan: 09:00)")
    await state.update_data(start=msg.text.strip())
    await state.set_state(AddSchedule.end)
    await msg.answer("🕕 Ish *tugash* vaqtini kiriting (masalan: 20:00):", parse_mode=ParseMode.MARKDOWN)


@router.message(AddSchedule.end)
async def add_schedule_end_time(msg: Message, state: FSMContext):
    try:
        datetime.strptime(msg.text.strip(), "%H:%M")
    except ValueError:
        return await msg.answer("❗ Format: HH:MM (masalan: 20:00)")
    data = await state.get_data()
    if msg.text.strip() <= data["start"]:
        return await msg.answer("❗ Tugash vaqti boshlanishdan keyin bo'lishi kerak.")
    await state.update_data(end=msg.text.strip())
    builder = InlineKeyboardBuilder()
    for d in [30, 45, 60, 90]:
        builder.button(text=f"{d} daqiqa", callback_data=f"dur:{d}")
    builder.adjust(2)
    await state.set_state(AddSchedule.slot_dur)
    await msg.answer("⏱️ Seansning davomiyligini tanlang:", reply_markup=builder.as_markup())


@router.callback_query(AddSchedule.slot_dur, F.data.startswith("dur:"))
async def add_schedule_dur(cb: CallbackQuery, state: FSMContext):
    dur = int(cb.data.split(":")[1])
    data = await state.get_data()
    user = db.get_user(cb.from_user.id)
    trainer = db.get_trainer_by_user(user["id"])

    db.add_schedule(trainer["id"], data["day"], data["start"], data["end"], dur)

    await state.clear()
    await cb.message.answer(
        f"✅ {DAYS_UZ[data['day']]}: {data['start']}–{data['end']} "
        f"({dur} daqiqalik seanslar) jadvalga qo'shildi!"
    )
    await cb.answer()


@router.callback_query(F.data == "del_schedule")
async def del_schedule_show(cb: CallbackQuery):
    user = db.get_user(cb.from_user.id)
    trainer = db.get_trainer_by_user(user["id"])
    schedules = db.get_schedules(trainer["id"])

    if not schedules:
        return await cb.answer("Hali jadval qo'shilmagan.", show_alert=True)

    builder = InlineKeyboardBuilder()
    for s in schedules:
        label = f"🗑 {DAYS_UZ[s['day_of_week']]} {s['start_time']}–{s['end_time']}"
        builder.button(text=label, callback_data=f"delsch:{s['id']}")
    builder.adjust(1)
    await cb.message.answer("Qaysi vaqtni o'chirmoqchisiz?", reply_markup=builder.as_markup())
    await cb.answer()


@router.callback_query(F.data.startswith("delsch:"))
async def del_schedule_confirm(cb: CallbackQuery):
    sch_id = int(cb.data.split(":")[1])
    db.delete_schedule(sch_id)
    await cb.message.edit_text("✅ Jadval o'chirildi.")
    await cb.answer()
