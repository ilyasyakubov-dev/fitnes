from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, ReplyKeyboardRemove
from aiogram.enums import ParseMode
import bot.database as db

router = Router()


@router.message(Command("help"))
async def cmd_help(msg: Message):
    text = (
        "📖 <b>GymBook Bot — Yordam</b>\n\n"
        "<b>Mijozlar uchun:</b>\n"
        "• 🔍 Trener qidirish — mutaxassislik bo'yicha filtrlash\n"
        "• 📅 Bron qilish — bo'sh vaqtni tanlash\n"
        "• 📋 Mening bronlarim — bron tarixini ko'rish\n"
        "• ⭐ Reytinglar — top trenerlar\n\n"
        "<b>Trenerlar uchun:</b>\n"
        "• 📅 Jadval — ish kunlari va vaqtlarni belgilash\n"
        "• 📋 Bronlar — so'rovlarni ko'rish va tasdiqlash\n"
        "• 📊 Statistika — daromad va bronlar hisobi\n"
        "• ⚙️ Sozlamalar — profil ma'lumotlarini yangilash\n\n"
        "🆘 Muammo bo'lsa: @support_username"
    )
    await msg.answer(text, parse_mode=ParseMode.HTML)


@router.message(Command("cancel"))
async def cmd_cancel(msg: Message, state: FSMContext):
    await state.clear()
    user = db.get_user(msg.from_user.id)
    if user:
        from bot.handlers.start import show_main_menu
        await show_main_menu(msg, user)
    else:
        await msg.answer("✅ Bekor qilindi.", reply_markup=ReplyKeyboardRemove())
