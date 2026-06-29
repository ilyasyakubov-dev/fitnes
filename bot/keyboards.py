from aiogram.types import ReplyKeyboardMarkup, KeyboardButton


def get_role_selection_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🏋️ Men trener bo'laman")],
            [KeyboardButton(text="🏃 Men mijozman (sportchi)")],
        ],
        resize_keyboard=True,
    )


def get_trainer_main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📅 Mening jadvalim"), KeyboardButton(text="📋 Bronlar")],
            [KeyboardButton(text="👤 Profilim"), KeyboardButton(text="⚙️ Sozlamalar")],
            [KeyboardButton(text="📊 Statistika")],
        ],
        resize_keyboard=True,
    )


def get_client_main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔍 Trener qidirish"), KeyboardButton(text="📋 Mening bronlarim")],
            [KeyboardButton(text="👤 Profilim"), KeyboardButton(text="⭐ Reytinglar")],
        ],
        resize_keyboard=True,
    )


def get_phone_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Raqamni ulashish", request_contact=True)]],
        resize_keyboard=True,
    )


def get_location_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📍 Lokatsiyani ulashish", request_location=True)]],
        resize_keyboard=True,
    )


def get_skip_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="⏩ O'tkazib yuborish")]],
        resize_keyboard=True,
    )


def get_no_comment_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="⏩ Izohsiz")]],
        resize_keyboard=True,
    )
