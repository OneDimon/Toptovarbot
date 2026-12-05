from aiogram import types
from aiogram.fsm.context import FSMContext
from handlers.base_handler_class import BaseHandler
from handlers.seller.core_client import CoreClient


class Location (BaseHandler):
    @staticmethod
    async def if_location(user_id : int) -> bool:
        profile = await CoreClient().get_profile(user_id)
        return profile.get("location") is not None
        
    @staticmethod
    async def get_location(user_id : int) -> dict | None:
        profile = await CoreClient().get_profile(user_id)
        return profile.get("location")
        
    @staticmethod
    async def back_location(call : types.CallbackQuery, state : FSMContext):
        data_state = await state.get_data()
        data_state['ar_func_location'].pop()
        func = data_state['ar_func_location'][-1]
        await func(call, state)





