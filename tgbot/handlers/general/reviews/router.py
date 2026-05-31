from aiogram import Router
from handlers.general.reviews.main_class import router as review_router

reviews_router = Router()
reviews_router.include_router(review_router)
