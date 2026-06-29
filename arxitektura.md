"""
🏋️ GymBook Bot — Sport zali mashg'ulot bron qilish tizimi
Aiogram 3.x + SQLite
"""

import asyncio
import logging
import sqlite3
import os
from datetime import datetime, timedelta, date
from typing import Optional
from contextlib import asynccontextmanager

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardRemove,
    KeyboardButtonRequestContact, KeyboardButtonPollType,
    Location, Contact, BotCommand
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

# ─── TOKEN ────────────────────────────────────────────────────────────────────
BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")

# ─── LOGGING ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ─── DATABASE ─────────────────────────────────────────────────────────────────
DB_PATH = "gymbook.db"


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()

    # Foydalanuvchilar
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id          INTEGER PRIMARY KEY,
            tg_id       INTEGER UNIQUE NOT NULL,
            full_name   TEXT NOT NULL,
            phone       TEXT,
            role        TEXT NOT NULL DEFAULT 'client',  -- 'client' | 'trainer'
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Trenerlar profili
    cur.execute("""
        CREATE TABLE IF NOT EXISTS trainers (
            id              INTEGER PRIMARY KEY,
            user_id         INTEGER UNIQUE REFERENCES users(id) ON DELETE CASCADE,
            bio             TEXT,
            specializations TEXT,   -- JSON array
            certificates    TEXT,   -- JSON array
            gym_address     TEXT,
            gym_lat         REAL,
            gym_lon         REAL,
            gym_phone       TEXT,
            price_per_hour  REAL,
            is_active       INTEGER DEFAULT 1,
            rating          REAL DEFAULT 0.0,
            rating_count    INTEGER DEFAULT 0
        )
    """)

    # Trener ish vaqtlari (har kun uchun bo'sh slotlar)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS schedules (
            id          INTEGER PRIMARY KEY,
            trainer_id  INTEGER REFERENCES trainers(id) ON DELETE CASCADE,
            day_of_week INTEGER NOT NULL,  -- 0=Dushanba .. 6=Yakshanba
            start_time  TEXT NOT NULL,     -- 'HH:MM'
            end_time    TEXT NOT NULL,     -- 'HH:MM'
            slot_min    INTEGER DEFAULT 60 -- daqiqa (60 yoki 90)
        )
    """)

    # Bronlar
    cur.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id              INTEGER PRIMARY KEY,
            client_id       INTEGER REFERENCES users(id),
            trainer_id      INTEGER REFERENCES trainers(id),
            book_date       TEXT NOT NULL,   -- 'YYYY-MM-DD'
            start_time      TEXT NOT NULL,   -- 'HH:MM'
            end_time        TEXT NOT NULL,   -- 'HH:MM'
            status          TEXT DEFAULT 'pending',  -- pending|confirmed|rejected|cancelled|completed
            client_note     TEXT,
            trainer_note    TEXT,
            created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Reytinglar
    cur.execute("""
        CREATE TABLE IF NOT EXISTS reviews (
            id          INTEGER PRIMARY KEY,
            booking_id  INTEGER UNIQUE REFERENCES bookings(id),
            client_id   INTEGER REFERENCES users(id),
            trainer_id  INTEGER REFERENCES trainers(id),
            stars       INTEGER NOT NULL CHECK(stars BETWEEN 1 AND 5),
            comment     TEXT,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()
    logger.info("✅ Database initialized.")


# ─── HELPERS ──────────────────────────────────────────────────────────────────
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

import json


def get_user(tg_id: int) -> Optional[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,)).fetchone()


def get_trainer_by_user(user_id: int) -> Optional[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute("SELECT * FROM trainers WHERE user_id=?", (user_id,)).fetchone()


def update_trainer_rating(trainer_id: int):
    with get_db() as conn:
        row = conn.execute(
            "SELECT AVG(stars) as avg, COUNT(*) as cnt FROM reviews WHERE trainer_id=?",
            (trainer_id,)
        ).fetchone()
        conn.execute(
            "UPDATE trainers SET rating=?, rating_count=? WHERE id=?",
            (round(row["avg"] or 0, 1), row["cnt"], trainer_id)
        )
        conn.commit()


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


def get_booked_slots(trainer_id: int, book_date: str):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT start_time, end_time FROM bookings "
            "WHERE trainer_id=? AND book_date=? AND status IN ('pending','confirmed')",
            (trainer_id, book_date)
        ).fetchall()
    return [(r["start_time"], r["end_time"]) for r in rows]


def slots_overlap(s1, e1, s2, e2) -> bool:
    return s1 < e2 and s2 < e1


# ─── FSM STATES ───────────────────────────────────────────────────────────────
class RegClient(StatesGroup):
    full_name = State()
    phone = State()


class RegTrainer(StatesGroup):
    full_name = State()
    phone = State()
    bio = State()
    specializations = State()
    certificates = State()
    gym_address = State()
    gym_location = State()
    gym_phone = State()
    price = State()


class AddSchedule(StatesGroup):
    day = State()
    start = State()
    end = State()
    slot_dur = State()


class BookSession(StatesGroup):
    choose_trainer = State()
    choose_date = State()
    choose_slot = State()
    note = State()
    confirm = State()


class LeaveReview(StatesGroup):
    stars = State()
    comment = State()


class TrainerEdit(StatesGroup):
    field = State()
    value = State()


# ─── ROUTERS ──────────────────────────────────────────────────────────────────
router = Router()


# ══════════════════════════════════════════════════════════════════════════════
#  START
# ══════════════════════════════════════════════════════════════════════════════
@router.message(CommandStart())
async def cmd_start(msg: Message, state: FSMContext):
    await state.clear()
    user = get_user(msg.from_user.id)
    if user:
        await show_main_menu(msg, user)
        return

    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🏋️ Men trener bo'laman")],
            [KeyboardButton(text="🏃 Men mijozman (sportchi)")],
        ],
        resize_keyboard=True,
    )
    await msg.answer(
        "👋 *GymBook Bot*ga xush kelibsiz!\n\n"
        "Sport zali mashg'ulotlarini oson bron qiling.\n\n"
        "Siz kim sifatida ro'yxatdan o'tasiz?",
        reply_markup=kb,
        parse_mode=ParseMode.MARKDOWN,
    )


async def show_main_menu(msg: Message, user: sqlite3.Row):
    if user["role"] == "trainer":
        kb = ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text="📅 Mening jadvalim"), KeyboardButton(text="📋 Bronlar")],
                [KeyboardButton(text="👤 Profilim"), KeyboardButton(text="⚙️ Sozlamalar")],
                [KeyboardButton(text="📊 Statistika")],
            ],
            resize_keyboard=True,
        )
        await msg.answer(
            f"✅ Xush kelibsiz, *{user['full_name']}* (Trener)!\n\nNimadan boshlaysiz?",
            reply_markup=kb, parse_mode=ParseMode.MARKDOWN,
        )
    else:
        kb = ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text="🔍 Trener qidirish"), KeyboardButton(text="📋 Mening bronlarim")],
                [KeyboardButton(text="👤 Profilim"), KeyboardButton(text="⭐ Reytinglar")],
            ],
            resize_keyboard=True,
        )
        await msg.answer(
            f"✅ Xush kelibsiz, *{user['full_name']}*!\n\nNimadan boshlaysiz?",
            reply_markup=kb, parse_mode=ParseMode.MARKDOWN,
        )


# ══════════════════════════════════════════════════════════════════════════════
#  ROLE SELECTION
# ══════════════════════════════════════════════════════════════════════════════
@router.message(F.text == "🏃 Men mijozman (sportchi)")
async def reg_client_start(msg: Message, state: FSMContext):
    await state.set_state(RegClient.full_name)
    await msg.answer("📝 Ism-familyangizni kiriting:", reply_markup=ReplyKeyboardRemove())


@router.message(RegClient.full_name)
async def reg_client_name(msg: Message, state: FSMContext):
    if len(msg.text.strip()) < 3:
        return await msg.answer("❗ Iltimos, to'liq ism-familyangizni kiriting.")
    await state.update_data(full_name=msg.text.strip())
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Raqamni ulashish", request_contact=True)]],
        resize_keyboard=True,
    )
    await state.set_state(RegClient.phone)
    await msg.answer("📱 Telefon raqamingizni ulashing:", reply_markup=kb)


@router.message(RegClient.phone, F.contact)
async def reg_client_phone(msg: Message, state: FSMContext):
    data = await state.get_data()
    phone = msg.contact.phone_number
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (tg_id, full_name, phone, role) VALUES (?,?,?,?)",
            (msg.from_user.id, data["full_name"], phone, "client")
        )
        conn.commit()
    await state.clear()
    user = get_user(msg.from_user.id)
    await msg.answer("🎉 Ro'yxatdan muvaffaqiyatli o'tdingiz!", reply_markup=ReplyKeyboardRemove())
    await show_main_menu(msg, user)


@router.message(F.text == "🏋️ Men trener bo'laman")
async def reg_trainer_start(msg: Message, state: FSMContext):
    await state.set_state(RegTrainer.full_name)
    await msg.answer("📝 Ism-familyangizni kiriting:", reply_markup=ReplyKeyboardRemove())


@router.message(RegTrainer.full_name)
async def reg_trainer_name(msg: Message, state: FSMContext):
    if len(msg.text.strip()) < 3:
        return await msg.answer("❗ To'liq ism-familyangizni kiriting.")
    await state.update_data(full_name=msg.text.strip())
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Raqamni ulashish", request_contact=True)]],
        resize_keyboard=True,
    )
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
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📍 Lokatsiyani ulashish", request_location=True)]],
        resize_keyboard=True,
    )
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
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT OR IGNORE INTO users (tg_id, full_name, phone, role) VALUES (?,?,?,?)",
            (msg.from_user.id, data["full_name"], data["phone"], "trainer")
        )
        conn.commit()
        user_row = conn.execute("SELECT id FROM users WHERE tg_id=?", (msg.from_user.id,)).fetchone()
        cur.execute(
            "INSERT OR REPLACE INTO trainers "
            "(user_id, bio, specializations, certificates, gym_address, gym_lat, gym_lon, gym_phone, price_per_hour) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (
                user_row["id"],
                data.get("bio"),
                json.dumps(data.get("specs", []), ensure_ascii=False),
                json.dumps(data.get("certificates", []), ensure_ascii=False),
                data.get("gym_address"),
                data.get("gym_lat"),
                data.get("gym_lon"),
                data.get("gym_phone"),
                price,
            )
        )
        conn.commit()

    await state.clear()
    user = get_user(msg.from_user.id)
    await msg.answer(
        "🎉 Trener profili muvaffaqiyatli yaratildi!\n\n"
        "Endi «📅 Mening jadvalim» bo'limidan ish vaqtlaringizni qo'shing.",
    )
    await show_main_menu(msg, user)


# ══════════════════════════════════════════════════════════════════════════════
#  TRENER — JADVAL BOSHQARUVI
# ══════════════════════════════════════════════════════════════════════════════
@router.message(F.text == "📅 Mening jadvalim")
async def trainer_schedule_menu(msg: Message):
    user = get_user(msg.from_user.id)
    if not user or user["role"] != "trainer":
        return await msg.answer("❗ Bu bo'lim faqat trenerlar uchun.")
    trainer = get_trainer_by_user(user["id"])
    if not trainer:
        return await msg.answer("❗ Trener profili topilmadi.")

    with get_db() as conn:
        schedules = conn.execute(
            "SELECT * FROM schedules WHERE trainer_id=? ORDER BY day_of_week, start_time",
            (trainer["id"],)
        ).fetchall()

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
    user = get_user(cb.from_user.id)
    trainer = get_trainer_by_user(user["id"])

    with get_db() as conn:
        conn.execute(
            "INSERT INTO schedules (trainer_id, day_of_week, start_time, end_time, slot_min) VALUES (?,?,?,?,?)",
            (trainer["id"], data["day"], data["start"], data["end"], dur)
        )
        conn.commit()

    await state.clear()
    await cb.message.answer(
        f"✅ {DAYS_UZ[data['day']]}: {data['start']}–{data['end']} "
        f"({dur} daqiqalik seanslar) jadvalga qo'shildi!"
    )
    await cb.answer()


@router.callback_query(F.data == "del_schedule")
async def del_schedule_show(cb: CallbackQuery):
    user = get_user(cb.from_user.id)
    trainer = get_trainer_by_user(user["id"])
    with get_db() as conn:
        schedules = conn.execute(
            "SELECT * FROM schedules WHERE trainer_id=? ORDER BY day_of_week, start_time",
            (trainer["id"],)
        ).fetchall()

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
    with get_db() as conn:
        conn.execute("DELETE FROM schedules WHERE id=?", (sch_id,))
        conn.commit()
    await cb.message.edit_text("✅ Jadval o'chirildi.")
    await cb.answer()


# ══════════════════════════════════════════════════════════════════════════════
#  TRENER — BRONLAR
# ══════════════════════════════════════════════════════════════════════════════
@router.message(F.text == "📋 Bronlar")
async def trainer_bookings(msg: Message):
    user = get_user(msg.from_user.id)
    if not user or user["role"] != "trainer":
        return
    trainer = get_trainer_by_user(user["id"])

    builder = InlineKeyboardBuilder()
    builder.button(text="🕐 Kutilayotgan", callback_data="blist:pending")
    builder.button(text="✅ Tasdiqlangan", callback_data="blist:confirmed")
    builder.button(text="📜 Tarix", callback_data="blist:history")
    builder.adjust(2)
    await msg.answer("📋 Qaysi bronlarni ko'rmoqchisiz?", reply_markup=builder.as_markup())


@router.callback_query(F.data.startswith("blist:"))
async def trainer_booking_list(cb: CallbackQuery):
    filter_type = cb.data.split(":")[1]
    user = get_user(cb.from_user.id)
    trainer = get_trainer_by_user(user["id"])

    with get_db() as conn:
        if filter_type == "pending":
            rows = conn.execute(
                "SELECT b.*, u.full_name, u.phone FROM bookings b "
                "JOIN users u ON b.client_id=u.id "
                "WHERE b.trainer_id=? AND b.status='pending' ORDER BY b.book_date, b.start_time",
                (trainer["id"],)
            ).fetchall()
        elif filter_type == "confirmed":
            rows = conn.execute(
                "SELECT b.*, u.full_name, u.phone FROM bookings b "
                "JOIN users u ON b.client_id=u.id "
                "WHERE b.trainer_id=? AND b.status='confirmed' ORDER BY b.book_date, b.start_time",
                (trainer["id"],)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT b.*, u.full_name, u.phone FROM bookings b "
                "JOIN users u ON b.client_id=u.id "
                "WHERE b.trainer_id=? AND b.status IN ('rejected','cancelled','completed') "
                "ORDER BY b.book_date DESC LIMIT 20",
                (trainer["id"],)
            ).fetchall()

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
        await cb.message.answer(text, reply_markup=builder.as_markup() if row["status"] in ("pending", "confirmed") else None)

    await cb.answer()


async def _notify_client(bot: Bot, client_tg_id: int, text: str):
    try:
        await bot.send_message(client_tg_id, text, parse_mode=ParseMode.MARKDOWN)
    except Exception:
        pass


@router.callback_query(F.data.startswith("bconf:"))
async def booking_confirm(cb: CallbackQuery, bot: Bot):
    book_id = int(cb.data.split(":")[1])
    with get_db() as conn:
        conn.execute("UPDATE bookings SET status='confirmed' WHERE id=?", (book_id,))
        conn.commit()
        row = conn.execute(
            "SELECT b.*, u.tg_id, u.full_name, t_u.full_name as trainer_name "
            "FROM bookings b JOIN users u ON b.client_id=u.id "
            "JOIN trainers t ON b.trainer_id=t.id JOIN users t_u ON t.user_id=t_u.id "
            "WHERE b.id=?", (book_id,)
        ).fetchone()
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
    with get_db() as conn:
        conn.execute("UPDATE bookings SET status='rejected' WHERE id=?", (book_id,))
        conn.commit()
        row = conn.execute(
            "SELECT b.*, u.tg_id, t_u.full_name as trainer_name "
            "FROM bookings b JOIN users u ON b.client_id=u.id "
            "JOIN trainers t ON b.trainer_id=t.id JOIN users t_u ON t.user_id=t_u.id "
            "WHERE b.id=?", (book_id,)
        ).fetchone()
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
    with get_db() as conn:
        conn.execute("UPDATE bookings SET status='completed' WHERE id=?", (book_id,))
        conn.commit()
        row = conn.execute(
            "SELECT b.*, u.tg_id FROM bookings b JOIN users u ON b.client_id=u.id WHERE b.id=?", (book_id,)
        ).fetchone()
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
    with get_db() as conn:
        conn.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (book_id,))
        conn.commit()
        row = conn.execute(
            "SELECT b.*, u.tg_id FROM bookings b JOIN users u ON b.client_id=u.id WHERE b.id=?", (book_id,)
        ).fetchone()
    await cb.message.edit_text("🚫 Bron bekor qilindi.")
    await _notify_client(bot, row["tg_id"], "🚫 Trener bronni bekor qildi. Boshqa vaqt tanlashingiz mumkin.")
    await cb.answer()


# ══════════════════════════════════════════════════════════════════════════════
#  TRENER — PROFIL VA STATISTIKA
# ══════════════════════════════════════════════════════════════════════════════
@router.message(F.text == "👤 Profilim")
async def profile_menu(msg: Message):
    user = get_user(msg.from_user.id)
    if not user:
        return

    if user["role"] == "trainer":
        trainer = get_trainer_by_user(user["id"])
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
    user = get_user(cb.from_user.id)
    trainer = get_trainer_by_user(user["id"])
    new_val = 0 if trainer["is_active"] else 1
    with get_db() as conn:
        conn.execute("UPDATE trainers SET is_active=? WHERE id=?", (new_val, trainer["id"]))
        conn.commit()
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
    user = get_user(msg.from_user.id)
    trainer = get_trainer_by_user(user["id"])
    value = msg.text.strip()

    if field == "price":
        try:
            value = float(value.replace(" ", ""))
        except ValueError:
            return await msg.answer("❗ Raqam kiriting.")

    with get_db() as conn:
        conn.execute(f"UPDATE trainers SET {field}=? WHERE id=?", (value, trainer["id"]))
        conn.commit()

    await state.clear()
    await msg.answer(f"✅ Yangilandi!")


@router.message(F.text == "📊 Statistika")
async def trainer_stats(msg: Message):
    user = get_user(msg.from_user.id)
    if not user or user["role"] != "trainer":
        return
    trainer = get_trainer_by_user(user["id"])

    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) as c FROM bookings WHERE trainer_id=?", (trainer["id"],)).fetchone()["c"]
        confirmed = conn.execute(
            "SELECT COUNT(*) as c FROM bookings WHERE trainer_id=? AND status='confirmed'", (trainer["id"],)
        ).fetchone()["c"]
        completed = conn.execute(
            "SELECT COUNT(*) as c FROM bookings WHERE trainer_id=? AND status='completed'", (trainer["id"],)
        ).fetchone()["c"]
        income = conn.execute(
            "SELECT COUNT(*) as c FROM bookings WHERE trainer_id=? AND status='completed'", (trainer["id"],)
        ).fetchone()["c"] * (trainer["price_per_hour"] or 0)

    text = (
        f"📊 *Statistika*\n\n"
        f"📋 Jami bronlar: {total}\n"
        f"✅ Tasdiqlangan: {confirmed}\n"
        f"🏁 Yakunlangan: {completed}\n"
        f"💰 Taxminiy daromad: {income:,.0f} so'm\n"
        f"{stars_display(trainer['rating'], trainer['rating_count'])}"
    )
    await msg.answer(text, parse_mode=ParseMode.MARKDOWN)


# ══════════════════════════════════════════════════════════════════════════════
#  MIJOZ — TRENER QIDIRISH VA BRON
# ══════════════════════════════════════════════════════════════════════════════
@router.message(F.text == "🔍 Trener qidirish")
async def search_trainer(msg: Message, state: FSMContext):
    user = get_user(msg.from_user.id)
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
    with get_db() as conn:
        if sp_filter == "all":
            rows = conn.execute(
                "SELECT t.*, u.full_name, u.phone FROM trainers t JOIN users u ON t.user_id=u.id "
                "WHERE t.is_active=1 ORDER BY t.rating DESC"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT t.*, u.full_name, u.phone FROM trainers t JOIN users u ON t.user_id=u.id "
                "WHERE t.is_active=1 AND t.specializations LIKE ? ORDER BY t.rating DESC",
                (f"%{sp_filter}%",)
            ).fetchall()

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
    with get_db() as conn:
        t = conn.execute("SELECT * FROM trainers WHERE id=?", (t_id,)).fetchone()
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

    # Keyingi 7 kun
    today = date.today()
    builder = InlineKeyboardBuilder()
    with get_db() as conn:
        schedules = conn.execute(
            "SELECT DISTINCT day_of_week FROM schedules WHERE trainer_id=?", (t_id,)
        ).fetchall()
    available_days = {s["day_of_week"] for s in schedules}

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

    with get_db() as conn:
        schedules = conn.execute(
            "SELECT * FROM schedules WHERE trainer_id=? AND day_of_week=?", (t_id, dow)
        ).fetchall()

    booked = get_booked_slots(t_id, chosen_date)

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
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="⏩ O'tkazib yuborish")]],
        resize_keyboard=True,
    )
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

    with get_db() as conn:
        t = conn.execute(
            "SELECT t.*, u.full_name FROM trainers t JOIN users u ON t.user_id=u.id WHERE t.id=?",
            (data["trainer_id"],)
        ).fetchone()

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
    user = get_user(cb.from_user.id)

    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO bookings (client_id, trainer_id, book_date, start_time, end_time, client_note) "
            "VALUES (?,?,?,?,?,?)",
            (user["id"], data["trainer_id"], data["book_date"],
             data["start_time"], data["end_time"], data.get("note"))
        )
        book_id = cur.lastrowid
        conn.commit()

        # Trenerga xabar
        t_row = conn.execute(
            "SELECT t.*, u.tg_id, u.full_name as t_name FROM trainers t "
            "JOIN users u ON t.user_id=u.id WHERE t.id=?",
            (data["trainer_id"],)
        ).fetchone()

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
        logger.warning(f"Trenerni xabardor qilib bo'lmadi: {e}")


@router.callback_query(BookSession.confirm, F.data == "cancel_book")
async def book_cancelled(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text("🚫 Bron bekor qilindi.")
    await cb.answer()


# ══════════════════════════════════════════════════════════════════════════════
#  MIJOZ — MENING BRONLARIM
# ══════════════════════════════════════════════════════════════════════════════
@router.message(F.text == "📋 Mening bronlarim")
async def client_bookings(msg: Message):
    user = get_user(msg.from_user.id)
    if not user or user["role"] != "client":
        return

    with get_db() as conn:
        rows = conn.execute(
            "SELECT b.*, u.full_name as trainer_name FROM bookings b "
            "JOIN trainers t ON b.trainer_id=t.id JOIN users u ON t.user_id=u.id "
            "WHERE b.client_id=? ORDER BY b.book_date DESC LIMIT 15",
            (user["id"],)
        ).fetchall()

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


@router.callback_query(F.data.startswith("client_cancel:"))
async def client_cancel_booking(cb: CallbackQuery, bot: Bot):
    book_id = int(cb.data.split(":")[1])
    with get_db() as conn:
        conn.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (book_id,))
        conn.commit()
        row = conn.execute(
            "SELECT b.*, u.tg_id FROM bookings b JOIN trainers t ON b.trainer_id=t.id "
            "JOIN users u ON t.user_id=u.id WHERE b.id=?", (book_id,)
        ).fetchone()
    await cb.message.edit_text("🚫 Bron bekor qilindi.")
    await _notify_client(bot, row["tg_id"], f"🚫 Mijoz bron #{book_id}ni bekor qildi.")
    await cb.answer()


# ══════════════════════════════════════════════════════════════════════════════
#  REYTING
# ══════════════════════════════════════════════════════════════════════════════
@router.callback_query(F.data.startswith("rate:"))
async def leave_review(cb: CallbackQuery, state: FSMContext):
    _, book_id, stars = cb.data.split(":")
    book_id, stars = int(book_id), int(stars)
    user = get_user(cb.from_user.id)

    with get_db() as conn:
        booking = conn.execute("SELECT * FROM bookings WHERE id=?", (book_id,)).fetchone()
        existing = conn.execute("SELECT id FROM reviews WHERE booking_id=?", (book_id,)).fetchone()

    if existing:
        return await cb.answer("Siz allaqachon baho bergansiz.", show_alert=True)

    await state.update_data(book_id=book_id, stars=stars, trainer_id=booking["trainer_id"])
    await state.set_state(LeaveReview.comment)
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="⏩ Izohsiz")]],
        resize_keyboard=True
    )
    await cb.message.answer(
        f"{'⭐' * stars} — Rahmat! Izoh qoldirmoqchimisiz?",
        reply_markup=kb
    )
    await cb.answer()


@router.message(LeaveReview.comment)
async def save_review(msg: Message, state: FSMContext):
    data = await state.get_data()
    comment = None if msg.text == "⏩ Izohsiz" else msg.text.strip()
    user = get_user(msg.from_user.id)

    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO reviews (booking_id, client_id, trainer_id, stars, comment) VALUES (?,?,?,?,?)",
            (data["book_id"], user["id"], data["trainer_id"], data["stars"], comment)
        )
        conn.commit()

    update_trainer_rating(data["trainer_id"])
    await state.clear()
    await msg.answer(
        f"⭐ Bahoyingiz saqlandi! {'⭐' * data['stars']}",
        reply_markup=ReplyKeyboardRemove()
    )


# ══════════════════════════════════════════════════════════════════════════════
#  REYTINGLAR (MIJOZ UCHUN)
# ══════════════════════════════════════════════════════════════════════════════
@router.message(F.text == "⭐ Reytinglar")
async def top_trainers(msg: Message):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT t.*, u.full_name FROM trainers t JOIN users u ON t.user_id=u.id "
            "WHERE t.is_active=1 AND t.rating_count > 0 ORDER BY t.rating DESC LIMIT 10"
        ).fetchall()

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


# ══════════════════════════════════════════════════════════════════════════════
#  SOZLAMALAR (TRENER)
# ══════════════════════════════════════════════════════════════════════════════
@router.message(F.text == "⚙️ Sozlamalar")
async def trainer_settings(msg: Message):
    user = get_user(msg.from_user.id)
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
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📍 Lokatsiyani ulashish", request_location=True)]],
        resize_keyboard=True,
    )
    await state.set_state(RegTrainer.gym_location)
    await cb.message.answer("📍 Yangi lokatsiyani ulashing:", reply_markup=kb)
    await cb.answer()


@router.message(RegTrainer.gym_location, F.location)
async def update_location_save(msg: Message, state: FSMContext):
    user = get_user(msg.from_user.id)
    trainer = get_trainer_by_user(user["id"])
    if not trainer:
        await state.clear()
        return

    with get_db() as conn:
        conn.execute(
            "UPDATE trainers SET gym_lat=?, gym_lon=? WHERE id=?",
            (msg.location.latitude, msg.location.longitude, trainer["id"])
        )
        conn.commit()
    await state.clear()
    await msg.answer("✅ Lokatsiya yangilandi!", reply_markup=ReplyKeyboardRemove())


# ══════════════════════════════════════════════════════════════════════════════
#  /help KOMANDASI
# ══════════════════════════════════════════════════════════════════════════════
@router.message(Command("help"))
async def cmd_help(msg: Message):
    text = (
        "📖 *GymBook Bot — Yordam*\n\n"
        "*Mijozlar uchun:*\n"
        "• 🔍 Trener qidirish — mutaxassislik bo'yicha filtrlash\n"
        "• 📅 Bron qilish — bo'sh vaqtni tanlash\n"
        "• 📋 Mening bronlarim — bron tarixini ko'rish\n"
        "• ⭐ Reytinglar — top trenerlar\n\n"
        "*Trenerlar uchun:*\n"
        "• 📅 Jadval — ish kunlari va vaqtlarni belgilash\n"
        "• 📋 Bronlar — so'rovlarni ko'rish va tasdiqlash\n"
        "• 📊 Statistika — daromad va bronlar hisobi\n"
        "• ⚙️ Sozlamalar — profil ma'lumotlarini yangilash\n\n"
        "🆘 Muammo bo'lsa: @support_username"
    )
    await msg.answer(text, parse_mode=ParseMode.MARKDOWN)


@router.message(Command("cancel"))
async def cmd_cancel(msg: Message, state: FSMContext):
    await state.clear()
    user = get_user(msg.from_user.id)
    if user:
        await show_main_menu(msg, user)
    else:
        await msg.answer("✅ Bekor qilindi.", reply_markup=ReplyKeyboardRemove())


# ─── MAIN ─────────────────────────────────────────────────────────────────────
async def set_commands(bot: Bot):
    commands = [
        BotCommand(command="start", description="Bosh menyu"),
        BotCommand(command="help", description="Yordam"),
        BotCommand(command="cancel", description="Amalni bekor qilish"),
    ]
    await bot.set_my_commands(commands)


async def main():
    init_db()
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    await set_commands(bot)
    logger.info("🚀 GymBook Bot ishga tushdi...")
    await dp.start_polling(bot, skip_updates=True)


if __name__ == "__main__":
    asyncio.run(main())