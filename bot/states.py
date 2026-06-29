from aiogram.fsm.state import State, StatesGroup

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
