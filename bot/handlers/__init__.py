# pyrefly: ignore [missing-import]
from aiogram import Router
from bot.handlers.common import router as common_router
from bot.handlers.start import router as start_router
from bot.handlers.trainer_schedule import router as schedule_router
from bot.handlers.trainer_bookings import router as trainer_bookings_router
from bot.handlers.trainer_profile import router as trainer_profile_router
from bot.handlers.client_search import router as client_search_router
from bot.handlers.client_bookings import router as client_bookings_router
from bot.handlers.reviews import router as reviews_router

router = Router()

# Registering routers in order
router.include_router(start_router)
router.include_router(schedule_router)
router.include_router(trainer_bookings_router)
router.include_router(trainer_profile_router)
router.include_router(client_search_router)
router.include_router(client_bookings_router)
router.include_router(reviews_router)
router.include_router(common_router)  # common is last for help/cancel fallbacks if needed
