import json
from aiogram import Router, F
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove
from aiogram.utils.keyboard import InlineKeyboardBuilder

import bot.database as db
from bot.states import TrainerEdit, RegTrainer
from bot.utils import stars_display
from bot.keyboards import get_location_keyboard

router = Router()


@router.message(F.text == "👤 Profilim")
async def profile_menu(msg: Message):
    user = db.get_user(msg.from_user.id)
    if not user:
        return

    if user["role"] == "trainer":
        trainer = db.get_trainer_by_user(user["id"])
        if not trainer:
            return await msg.answer("❗ Trener profili topilmadi.")

        specs = json.loads(trainer["specializations"] or "[]")
        certs = json.loads(trainer["certificates"] or "[]")
        text = (
            f"👤 *{user['full_name']}* (Trener)\n"
            f"📱 {user['phone']}\n\n"
            f"🏅 Mutaxassislik: {', '.join(specs) or '—'}\n"
            f"🎓 Sertifikatlar: {', '.join(certs) if certs else '—'}\n"
            f"📍 Zal: {trainer['gym_address'] or '—'}\n"
            f"☎️ Zal tel: {trainer['gym_phone'] or '—'}\n"
            f"💰 Narx: {trainer['price_per_hour']:,.0f} so'm/soat\n"
            f"{stars_display(trainer['rating'], trainer['rating_count'])}\n"
            f"{'🟢 Faol' if trainer['is_active'] else '🔴 Faol emas'}"
        )
        builder = InlineKeyboardBuilder()
        builder.button(text="✏️ Bio o'zgartirish", callback_data="edit:bio")
        builder.button(text="💰 Narx o'zgartirish", callback_data="edit:price")
        builder.button(text="📍 Zal manzili", callback_data="edit:gym_address")
        builder.button(
            text="🔴 Faolsizlantirish" if trainer["is_active"] else "🟢 Faollashtirish",
            callback_data="toggle_active"
        )
        builder.adjust(2)
        await msg.answer(text, reply_markup=builder.as_markup(), parse_mode=ParseMode.MARKDOWN)
    else:
        text = (
            f"👤 *{user['full_name']}* (Mijoz)\n"
            f"📱 {user['phone'] or '—'}"
        )
        await msg.answer(text, parse_mode=ParseMode.MARKDOWN)


@router.callback_query(F.data == "toggle_active")
async def toggle_active(cb: CallbackQuery):
    user = db.get_user(cb.from_user.id)
    trainer = db.get_trainer_by_user(user["id"])
    if not trainer:
        return await cb.answer("Trener topilmadi.", show_alert=True)

    new_val = db.toggle_trainer_active(trainer["id"])
    status = "faollashtirildi 🟢" if new_val else "faolsizlantirildi 🔴"
    await cb.answer(f"Profil {status}", show_alert=True)
    await cb.message.delete()


@router.callback_query(F.data.startswith("edit:"))
async def edit_field_start(cb: CallbackQuery, state: FSMContext):
    field = cb.data.split(":")[1]
    labels = {"bio": "Bio", "price": "Narx (so'm)", "gym_address": "Zal manzili"}
    await state.update_data(edit_field=field)
    await state.set_state(TrainerEdit.value)
    await cb.message.answer(f"✏️ Yangi *{labels.get(field, field)}* ni kiriting:", parse_mode=ParseMode.MARKDOWN)
    await cb.answer()


@router.message(TrainerEdit.value)
async def edit_field_save(msg: Message, state: FSMContext):
    data = await state.get_data()
    field = data["edit_field"]
    user = db.get_user(msg.from_user.id)
    trainer = db.get_trainer_by_user(user["id"])
    if not trainer:
        await state.clear()
        return

    value = msg.text.strip()

    if field == "price":
        try:
            value = float(value.replace(" ", ""))
        except ValueError:
            return await msg.answer("❗ Raqam kiriting.")

    db.update_trainer_field(trainer["id"], field, value)
    await state.clear()
    await msg.answer(f"✅ Yangilandi!")


@router.message(F.text == "📊 Statistika")
async def trainer_stats(msg: Message):
    user = db.get_user(msg.from_user.id)
    if not user or user["role"] != "trainer":
        return
    trainer = db.get_trainer_by_user(user["id"])
    if not trainer:
        return

    stats = db.get_trainer_statistics(trainer["id"])

    text = (
        f"📊 *Statistika*\n\n"
        f"📋 Jami bronlar: {stats['total']}\n"
        f"✅ Tasdiqlangan: {stats['confirmed']}\n"
        f"🏁 Yakunlangan: {stats['completed']}\n"
        f"💰 Taxminiy daromad: {stats['income']:,.0f} so'm\n"
        f"{stars_display(trainer['rating'], trainer['rating_count'])}"
    )
    await msg.answer(text, parse_mode=ParseMode.MARKDOWN)


@router.message(F.text == "⚙️ Sozlamalar")
async def trainer_settings(msg: Message):
    user = db.get_user(msg.from_user.id)
    if not user or user["role"] != "trainer":
        return

    builder = InlineKeyboardBuilder()
    builder.button(text="📍 Zal lokatsiyasini yangilash", callback_data="update_location")
    builder.button(text="🎓 Sertifikatlarni yangilash", callback_data="update_certs")
    builder.button(text="🏅 Mutaxassisliklarni yangilash", callback_data="update_specs")
    builder.adjust(1)
    await msg.answer("⚙️ Sozlamalar:", reply_markup=builder.as_markup())


@router.callback_query(F.data == "update_location")
async def update_location_req(cb: CallbackQuery, state: FSMContext):
    kb = get_location_keyboard()
    await state.set_state(RegTrainer.gym_location)
    await cb.message.answer("📍 Yangi lokatsiyani ulashing:", reply_markup=kb)
    await cb.answer()


@router.message(RegTrainer.gym_location, F.location)
async def update_location_save(msg: Message, state: FSMContext):
    user = db.get_user(msg.from_user.id)
    trainer = db.get_trainer_by_user(user["id"])
    if not trainer:
        await state.clear()
        return

    db.update_trainer_field(trainer["id"], "gym_lat", msg.location.latitude)
    db.update_trainer_field(trainer["id"], "gym_lon", msg.location.longitude)

    await state.clear()
    await msg.answer("✅ Lokatsiya yangilandi!", reply_markup=ReplyKeyboardRemove())
