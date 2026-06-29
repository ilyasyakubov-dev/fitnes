# GymBook Bot — Sport Zali Mashg'ulot Bron Qilish Tizimi (Modulli Versiya)

Ushbu loyiha professional va oson kengaytiriladigan modulli arxitektura asosida refaktoring qilingan.

## 📂 Loyiha Tuzilishi
- **[main.py](file:///c:/Users/user/Desktop/Fitnes%20Bot/main.py)** — Tizimni ishga tushiruvchi asosiy fayl (Entrypoint). Database initialization va barcha handlerlarni ro'yxatdan o'tkazadi.
- **`bot/`** — Loyiha paketi:
  - **[bot/config.py](file:///c:/Users/user/Desktop/Fitnes%20Bot/bot/config.py)** — Sozlamalar va environment o'zgaruvchilarini yuklash.
  - **[bot/database.py](file:///c:/Users/user/Desktop/Fitnes%20Bot/bot/database.py)** — SQL so'rovlarini to'liq o'z ichiga olgan ma'lumotlar bazasi bilan ishlash qatlami (Repository). Handlers bazaga faqat funksiyalar orqali murojaat qiladi.
  - **[bot/states.py](file:///c:/Users/user/Desktop/Fitnes%20Bot/bot/states.py)** — FSM (Finite State Machine) holatlari.
  - **[bot/keyboards.py](file:///c:/Users/user/Desktop/Fitnes%20Bot/bot/keyboards.py)** — Reply va Inline klaviatura shablonlari.
  - **[bot/utils.py](file:///c:/Users/user/Desktop/Fitnes%20Bot/bot/utils.py)** — Formatlash va vaqt/reyting hisob-kitoblari bo'yicha yordamchi funksiyalar.
  - **`bot/handlers/`** — Logik guruhlarga bo'lingan handlarlar (Routers):
    - `__init__.py` — Routerlarni jamlovchi fayl.
    - `start.py` — Boshlash, rol tanlash va ro'yxatdan o'tish logikasi.
    - `trainer_schedule.py` — Trener ish jadvali boshqaruvi.
    - `trainer_bookings.py` — Trenerning bronlarni tasdiqlash va rad etish so'rovlari.
    - `trainer_profile.py` — Profil sozlamalari va statistika.
    - `client_search.py` — Mijozlarning trener qidirishi va seans band qilishi.
    - `client_bookings.py` — Mijozlarning o'z bronlarini boshqarishi va bekor qilishi.
    - `reviews.py` — Trenerlarni baholash va reytinglar bo'limi.
    - `common.py` — `/help`, `/cancel` va umumiy komandalar.
- **[bot_legacy.py](file:///c:/Users/user/Desktop/Fitnes%20Bot/bot_legacy.py)** — Eskirgan bitta faylli monolithic kod arxivi.
- **[arxitektura.md](file:///c:/Users/user/Desktop/Fitnes%20Bot/arxitektura.md)** — Loyihaning asl strukturasi bayoni.

---

## 🚀 Ishga Tushirish Yo'riqnomasi

### 1. Kutubxonalarni o'rnatish
Terminalda quyidagi komandani ishga tushiring:
```bash
pip install -r requirements.txt
```
*(yoki `py -m pip install -r requirements.txt`)*

### 2. Sozlamalarni sozlash
1. `.env.example` faylini nusxalab, nomini `.env` deb o'zgartiring.
2. `.env` faylini ochib, `your_telegram_bot_token_here` o'rniga `@BotFather` orqali olingan tokeningizni yozing:
   ```env
   BOT_TOKEN=1234567890:ABCdefGhIJKlmNoPQRsTUVwxyZ
   ```

### 3. Botni ishga tushirish
Quyidagi komanda orqali botni ishga tushiring:
```bash
python main.py
```
*(yoki `py main.py`)*
