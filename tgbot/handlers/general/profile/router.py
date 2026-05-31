from aiogram import Router
from handlers.general.profile.main_class import router as profile_router

profile_router_main = Router()
profile_router_main.include_router(profile_router)
