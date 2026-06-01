from aiogram import Router
from handlers.general.verification.verifier_flow import router as vflow_router

verification_router = Router()
verification_router.include_router(vflow_router)
