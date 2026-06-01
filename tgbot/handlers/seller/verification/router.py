from aiogram import Router
from handlers.seller.verification.main_class import router as ver_router

verification_seller_router = Router()
verification_seller_router.include_router(ver_router)
