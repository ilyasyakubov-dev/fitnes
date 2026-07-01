import sqlite3
import os
import json
import logging
from typing import Optional, List, Dict, Any
from bot.config import DB_PATH

logger = logging.getLogger(__name__)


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


def get_user(tg_id: int) -> Optional[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,)).fetchone()


def create_user(tg_id: int, full_name: str, phone: str, role: str) -> sqlite3.Row:
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (tg_id, full_name, phone, role) VALUES (?,?,?,?)",
            (tg_id, full_name, phone, role)
        )
        conn.commit()
    return get_user(tg_id)


def get_trainer_by_user(user_id: int) -> Optional[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute("SELECT * FROM trainers WHERE user_id=?", (user_id,)).fetchone()


def get_trainer_by_id(trainer_id: int) -> Optional[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute(
            "SELECT t.*, u.full_name, u.phone FROM trainers t "
            "JOIN users u ON t.user_id=u.id WHERE t.id=?",
            (trainer_id,)
        ).fetchone()


def create_or_update_trainer(user_id: int, bio: str, specializations: list, certificates: list,
                             gym_address: str, gym_lat: float, gym_lon: float, gym_phone: str,
                             price_per_hour: float):
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO trainers "
            "(user_id, bio, specializations, certificates, gym_address, gym_lat, gym_lon, gym_phone, price_per_hour) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (
                user_id,
                bio,
                json.dumps(specializations, ensure_ascii=False),
                json.dumps(certificates, ensure_ascii=False),
                gym_address,
                gym_lat,
                gym_lon,
                gym_phone,
                price_per_hour
            )
        )
        conn.commit()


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


def get_booked_slots(trainer_id: int, book_date: str) -> List[tuple]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT start_time, end_time FROM bookings "
            "WHERE trainer_id=? AND book_date=? AND status IN ('pending','confirmed')",
            (trainer_id, book_date)
        ).fetchall()
    return [(r["start_time"], r["end_time"]) for r in rows]


def get_schedules(trainer_id: int) -> List[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM schedules WHERE trainer_id=? ORDER BY day_of_week, start_time",
            (trainer_id,)
        ).fetchall()


def add_schedule(trainer_id: int, day: int, start: str, end: str, slot_min: int):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO schedules (trainer_id, day_of_week, start_time, end_time, slot_min) VALUES (?,?,?,?,?)",
            (trainer_id, day, start, end, slot_min)
        )
        conn.commit()


def delete_schedule(sch_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM schedules WHERE id=?", (sch_id,))
        conn.commit()


def get_bookings_for_trainer(trainer_id: int, filter_type: str) -> List[sqlite3.Row]:
    with get_db() as conn:
        if filter_type == "pending":
            return conn.execute(
                "SELECT b.*, u.full_name, u.phone FROM bookings b "
                "JOIN users u ON b.client_id=u.id "
                "WHERE b.trainer_id=? AND b.status='pending' ORDER BY b.book_date, b.start_time",
                (trainer_id,)
            ).fetchall()
        elif filter_type == "confirmed":
            return conn.execute(
                "SELECT b.*, u.full_name, u.phone FROM bookings b "
                "JOIN users u ON b.client_id=u.id "
                "WHERE b.trainer_id=? AND b.status='confirmed' ORDER BY b.book_date, b.start_time",
                (trainer_id,)
            ).fetchall()
        else:
            return conn.execute(
                "SELECT b.*, u.full_name, u.phone FROM bookings b "
                "JOIN users u ON b.client_id=u.id "
                "WHERE b.trainer_id=? AND b.status IN ('rejected','cancelled','completed') "
                "ORDER BY b.book_date DESC LIMIT 20",
                (trainer_id,)
            ).fetchall()


def get_booking_details(book_id: int) -> Optional[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute(
            "SELECT b.*, u.tg_id, u.full_name, t_u.full_name as trainer_name "
            "FROM bookings b JOIN users u ON b.client_id=u.id "
            "JOIN trainers t ON b.trainer_id=t.id JOIN users t_u ON t.user_id=t_u.id "
            "WHERE b.id=?",
            (book_id,)
        ).fetchone()


def get_booking_for_client_notification(book_id: int) -> Optional[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute(
            "SELECT b.*, u.tg_id FROM bookings b JOIN users u ON b.client_id=u.id WHERE b.id=?",
            (book_id,)
        ).fetchone()


def get_booking_for_trainer_notification(book_id: int) -> Optional[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute(
            "SELECT b.*, u.tg_id FROM bookings b JOIN trainers t ON b.trainer_id=t.id "
            "JOIN users u ON t.user_id=u.id WHERE b.id=?",
            (book_id,)
        ).fetchone()


def update_booking_status(book_id: int, status: str):
    with get_db() as conn:
        conn.execute("UPDATE bookings SET status=? WHERE id=?", (status, book_id))
        conn.commit()


def update_trainer_field(trainer_id: int, field: str, value: Any):
    with get_db() as conn:
        conn.execute(f"UPDATE trainers SET {field}=? WHERE id=?", (value, trainer_id))
        conn.commit()


def toggle_trainer_active(trainer_id: int) -> int:
    with get_db() as conn:
        trainer = conn.execute("SELECT is_active FROM trainers WHERE id=?", (trainer_id,)).fetchone()
        new_val = 0 if trainer["is_active"] else 1
        conn.execute("UPDATE trainers SET is_active=? WHERE id=?", (new_val, trainer_id))
        conn.commit()
    return new_val


def get_trainer_statistics(trainer_id: int) -> Dict[str, Any]:
    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) as c FROM bookings WHERE trainer_id=?", (trainer_id,)).fetchone()["c"]
        confirmed = conn.execute(
            "SELECT COUNT(*) as c FROM bookings WHERE trainer_id=? AND status='confirmed'", (trainer_id,)
        ).fetchone()["c"]
        completed = conn.execute(
            "SELECT COUNT(*) as c FROM bookings WHERE trainer_id=? AND status='completed'", (trainer_id,)
        ).fetchone()["c"]
        price_row = conn.execute("SELECT price_per_hour FROM trainers WHERE id=?", (trainer_id,)).fetchone()
        price = price_row["price_per_hour"] if price_row else 0
        income = completed * price
    return {"total": total, "confirmed": confirmed, "completed": completed, "income": income}


def get_active_trainers_by_specialization(sp_filter: str) -> List[sqlite3.Row]:
    with get_db() as conn:
        if sp_filter == "all":
            return conn.execute(
                "SELECT t.*, u.full_name, u.phone FROM trainers t JOIN users u ON t.user_id=u.id "
                "WHERE t.is_active=1 ORDER BY t.rating DESC"
            ).fetchall()
        else:
            return conn.execute(
                "SELECT t.*, u.full_name, u.phone FROM trainers t JOIN users u ON t.user_id=u.id "
                "WHERE t.is_active=1 AND t.specializations LIKE ? ORDER BY t.rating DESC",
                (f"%{sp_filter}%",)
            ).fetchall()


def get_trainer_schedule_days(trainer_id: int) -> set[int]:
    with get_db() as conn:
        schedules = conn.execute(
            "SELECT DISTINCT day_of_week FROM schedules WHERE trainer_id=?", (trainer_id,)
        ).fetchall()
    return {s["day_of_week"] for s in schedules}


def get_schedules_by_day(trainer_id: int, day_of_week: int) -> List[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM schedules WHERE trainer_id=? AND day_of_week=?", (trainer_id, day_of_week)
        ).fetchall()


def create_booking(client_id: int, trainer_id: int, book_date: str, start_time: str, end_time: str,
                   client_note: Optional[str]) -> int:
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO bookings (client_id, trainer_id, book_date, start_time, end_time, client_note) "
            "VALUES (?,?,?,?,?,?)",
            (client_id, trainer_id, book_date, start_time, end_time, client_note)
        )
        conn.commit()
        return cur.lastrowid


def get_client_bookings(client_id: int) -> List[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute(
            "SELECT b.*, u.full_name as trainer_name FROM bookings b "
            "JOIN trainers t ON b.trainer_id=t.id JOIN users u ON t.user_id=u.id "
            "WHERE b.client_id=? ORDER BY b.book_date DESC LIMIT 15",
            (client_id,)
        ).fetchall()


def get_review_existence(booking_id: int) -> Optional[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute("SELECT id FROM reviews WHERE booking_id=?", (booking_id,)).fetchone()


def add_review(booking_id: int, client_id: int, trainer_id: int, stars: int, comment: Optional[str]):
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO reviews (booking_id, client_id, trainer_id, stars, comment) VALUES (?,?,?,?,?)",
            (booking_id, client_id, trainer_id, stars, comment)
        )
        conn.commit()


def get_top_trainers() -> List[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute(
            "SELECT t.*, u.full_name FROM trainers t JOIN users u ON t.user_id=u.id "
            "WHERE t.is_active=1 AND t.rating_count > 0 ORDER BY t.rating DESC LIMIT 10"
        ).fetchall()
