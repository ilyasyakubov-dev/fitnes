import json
import sqlite3
from aiogram import Router, F
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove
from aiogram.utils.keyboard import InlineKeyboardBuilder

import bot.database as db
from bot.states import RegClient, RegTrainer
from bot.utils import SPECIALIZATIONS
from bot.keyboards import (
    get_role_selection_keyboard,
    get_trainer_main_menu,
    get_client_main_menu,
    get_phone_keyboard,
    get_location_keyboard
)

router = Router()


async def show_main_menu(msg: Message, user: sqlite3.Row):
    if user["role"] == "trainer":
        kb = get_trainer_main_menu()
        await msg.answer(
            f"✅ Xush kelibsiz, *{user['full_name']}* (Trener)!\n\nNimadan boshlaysiz?",
            reply_markup=kb,
            parse_mode=ParseMode.MARKDOWN,
        )
    else:
        kb = get_client_main_menu()
        await msg.answer(
            f"✅ Xush kelibsiz, *{user['full_name']}*!\n\nNimadan boshlaysiz?",
            reply_markup=kb,
            parse_mode=ParseMode.MARKDOWN,
        )


@router.message(CommandStart())
async def cmd_start(msg: Message, state: FSMContext):
    await state.clear()
    user = db.get_user(msg.from_user.id)
    if user:
        await show_main_menu(msg, user)
        return

    kb = get_role_selection_keyboard()
    await msg.answer(
        "👋 *GymBook Bot*ga xush kelibsiz!\n\n"
        "Sport zali mashg'ulotlarini oson bron qiling.\n\n"
        "Siz kim sifatida ro'yxatdan o'tasiz?",
        reply_markup=kb,
        parse_mode=ParseMode.MARKDOWN,
    )


@router.message(F.text == "🏃 Men mijozman (sportchi)")
async def reg_client_start(msg: Message, state: FSMContext):
    await state.set_state(RegClient.full_name)
    await msg.answer("📝 Ism-familyangizni kiriting:", reply_markup=ReplyKeyboardRemove())


@router.message(RegClient.full_name)
async def reg_client_name(msg: Message, state: FSMContext):
    if len(msg.text.strip()) < 3:
        return await msg.answer("❗ Iltimos, to'liq ism-familyangizni kiriting.")
    await state.update_data(full_name=msg.text.strip())
    kb = get_phone_keyboard()
    await state.set_state(RegClient.phone)
    await msg.answer("📱 Telefon raqamingizni ulashing:", reply_markup=kb)


@router.message(RegClient.phone, F.contact)
async def reg_client_phone(msg: Message, state: FSMContext):
    data = await state.get_data()
    phone = msg.contact.phone_number
    db.create_user(msg.from_user.id, data["full_name"], phone, "client")
    await state.clear()
    user = db.get_user(msg.from_user.id)
    await msg.answer("🎉 Ro'yxatdan muvaffaqiyatli o'tdingiz!", reply_markup=ReplyKeyboardRemove())
    await show_main_menu(msg, user)


@router.message(RegClient.phone, F.text)
async def reg_client_phone_text(msg: Message, state: FSMContext):
    phone = msg.text.strip()
    clean_phone = "".join(c for c in phone if c.isdigit())
    if len(clean_phone) < 7:
        return await msg.answer("❗ Telefon raqami yaroqsiz. Iltimos, raqamni to'liq kiriting yoki pastdagi tugmani bosing.")
    
    data = await state.get_data()
    db.create_user(msg.from_user.id, data["full_name"], phone, "client")
    await state.clear()
    user = db.get_user(msg.from_user.id)
    await msg.answer("🎉 Ro'yxatdan muvaffaqiyatli o'tdingiz!", reply_markup=ReplyKeyboardRemove())
    await show_main_menu(msg, user)


@router.message(RegClient.phone)
async def reg_client_phone_invalid(msg: Message):
    await msg.answer("❗ Iltimos, telefon raqamingizni kiriting yoki pastdagi tugma orqali ulashing.")



@router.message(F.text == "🏋️ Men trener bo'laman")
async def reg_trainer_start(msg: Message, state: FSMContext):
    await state.set_state(RegTrainer.full_name)
    await msg.answer("📝 Ism-familyangizni kiriting:", reply_markup=ReplyKeyboardRemove())


@router.message(RegTrainer.full_name)
async def reg_trainer_name(msg: Message, state: FSMContext):
    if len(msg.text.strip()) < 3:
        return await msg.answer("❗ To'liq ism-familyangizni kiriting.")
    await state.update_data(full_name=msg.text.strip())
    kb = get_phone_keyboard()
    await state.set_state(RegTrainer.phone)
    await msg.answer("📱 Telefon raqamingizni ulashing:", reply_markup=kb)


@router.message(RegTrainer.phone, F.contact)
async def reg_trainer_phone(msg: Message, state: FSMContext):
    await state.update_data(phone=msg.contact.phone_number)
    await state.set_state(RegTrainer.bio)
    await msg.answer(
        "📖 O'zingiz haqida qisqacha bio yozing\n"
        "(tajriba, yutuqlar, yondashuv):",
        reply_markup=ReplyKeyboardRemove()
    )


@router.message(RegTrainer.phone, F.text)
async def reg_trainer_phone_text(msg: Message, state: FSMContext):
    phone = msg.text.strip()
    clean_phone = "".join(c for c in phone if c.isdigit())
    if len(clean_phone) < 7:
        return await msg.answer("❗ Telefon raqami yaroqsiz. Iltimos, raqamni to'liq kiriting yoki pastdagi tugmani bosing.")
    
    await state.update_data(phone=phone)
    await state.set_state(RegTrainer.bio)
    await msg.answer(
        "📖 O'zingiz haqida qisqacha bio yozing\n"
        "(tajriba, yutuqlar, yondashuv):",
        reply_markup=ReplyKeyboardRemove()
    )


@router.message(RegTrainer.phone)
async def reg_trainer_phone_invalid(msg: Message):
    await msg.answer("❗ Iltimos, telefon raqamingizni kiriting yoki pastdagi tugma orqali ulashing.")



@router.message(RegTrainer.bio)
async def reg_trainer_bio(msg: Message, state: FSMContext):
    await state.update_data(bio=msg.text.strip())
    # Mutaxassislik tanlash
    builder = InlineKeyboardBuilder()
    for sp in SPECIALIZATIONS:
        builder.button(text=sp, callback_data=f"sp_add:{sp}")
    builder.button(text="✅ Tayyor", callback_data="sp_done")
    builder.adjust(2)
    await state.update_data(specs=[])
    await state.set_state(RegTrainer.specializations)
    await msg.answer(
        "🏅 Mutaxassisliklaringizni tanlang (bir nechtasini):",
        reply_markup=builder.as_markup()
    )


@router.callback_query(RegTrainer.specializations, F.data.startswith("sp_add:"))
async def reg_trainer_spec_add(cb: CallbackQuery, state: FSMContext):
    sp = cb.data.split(":", 1)[1]
    data = await state.get_data()
    specs = data.get("specs", [])
    if sp not in specs:
        specs.append(sp)
    else:
        specs.remove(sp)
    await state.update_data(specs=specs)
    chosen = ", ".join(specs) if specs else "hech biri"
    await cb.answer(f"✅ Tanlangan: {chosen}", show_alert=False)


@router.callback_query(RegTrainer.specializations, F.data == "sp_done")
async def reg_trainer_spec_done(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data.get("specs"):
        return await cb.answer("❗ Kamida bitta mutaxassislik tanlang!", show_alert=True)
    await cb.message.delete()
    await state.set_state(RegTrainer.certificates)
    await cb.message.answer(
        "🎓 Sertifikatlaringizni yozing (har birini yangi qatorga):\n"
        "Agar yo'q bo'lsa — «Yo'q» deb yozing:"
    )


@router.message(RegTrainer.certificates)
async def reg_trainer_certs(msg: Message, state: FSMContext):
    txt = msg.text.strip()
    certs = [] if txt.lower() in ("yo'q", "yoq", "-", "none") else [c.strip() for c in txt.split("\n") if c.strip()]
    await state.update_data(certificates=certs)
    await state.set_state(RegTrainer.gym_address)
    await msg.answer("📍 Zal manzilingizni yozing (shahar, ko'cha, bino):")


@router.message(RegTrainer.gym_address)
async def reg_trainer_gym_addr(msg: Message, state: FSMContext):
    await state.update_data(gym_address=msg.text.strip())
    kb = get_location_keyboard()
    await state.set_state(RegTrainer.gym_location)
    await msg.answer(
        "🗺️ Zal joylashuvini (GPS) ulashing — mijozlar oson topishi uchun:",
        reply_markup=kb
    )


@router.message(RegTrainer.gym_location, F.location)
async def reg_trainer_location(msg: Message, state: FSMContext):
    await state.update_data(gym_lat=msg.location.latitude, gym_lon=msg.location.longitude)
    await state.set_state(RegTrainer.gym_phone)
    await msg.answer("☎️ Zal telefon raqamini kiriting:", reply_markup=ReplyKeyboardRemove())


@router.message(RegTrainer.gym_phone)
async def reg_trainer_gym_phone(msg: Message, state: FSMContext):
    await state.update_data(gym_phone=msg.text.strip())
    await state.set_state(RegTrainer.price)
    await msg.answer("💰 1 soatlik mashg'ulot narxini kiriting (so'm):")


@router.message(RegTrainer.price)
async def reg_trainer_price(msg: Message, state: FSMContext):
    try:
        price = float(msg.text.replace(" ", "").replace(",", ""))
    except ValueError:
        return await msg.answer("❗ Raqam kiriting (masalan: 50000)")
    data = await state.get_data()

    # DB ga saqlash
    user = db.create_user(msg.from_user.id, data["full_name"], data["phone"], "trainer")
    db.create_or_update_trainer(
        user_id=user["id"],
        bio=data.get("bio"),
        specializations=data.get("specs", []),
        certificates=data.get("certificates", []),
        gym_address=data.get("gym_address"),
        gym_lat=data.get("gym_lat"),
        gym_lon=data.get("gym_lon"),
        gym_phone=data.get("gym_phone"),
        price_per_hour=price
    )

    await state.clear()
    user = db.get_user(msg.from_user.id)
    await msg.answer(
        "🎉 Trener profili muvaffaqiyatli yaratildi!\n\n"
        "Endi «📅 Mening jadvalim» bo'limidan ish vaqtlaringizni qo'shing.",
    )
    await show_main_menu(msg, user)
