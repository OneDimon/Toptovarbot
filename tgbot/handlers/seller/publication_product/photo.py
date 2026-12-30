import uuid

import httpx
from aiogram import types
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from handlers.base_handler_class import StepsBase
from config_data.config import *
from services.bot.client import CoreClient

class Photo (StepsBase):
    def __init__(self):
        name = 'photo'
        module = 'publication_product'
        super().__init__(name, module)
    
    async def _get_text_for_question(self, call: types.CallbackQuery | types.Message, state: FSMContext) -> str:
        text = 'Прикрепите фото'
        return text
    
    async def _get_builder_inline_keyboard_for_question(self, call: types.CallbackQuery | types.Message, state: FSMContext) -> InlineKeyboardBuilder:
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="⬅️ Назад", callback_data="back_publication_product"))
        return builder
    
    async def _before_get_answer(self, call: types.Message, state: FSMContext):
        data_state = await state.get_data()
        if "number_of_attempts" in data_state:
            data_state["number_of_attempts"] += 1
        else:
            data_state["number_of_attempts"] = 1
        await state.update_data(data_state)
        from modules.photo_verification_modules import PhotoVerificationModules
        photo_id = await PhotoVerificationModules.photo_verification(call, data_state["number_of_attempts"])
        if photo_id:
            data_state['location_photo_id'] = photo_id
            await state.update_data(data_state)
            return
        else:
            return True
        
    async def _save_answer_data(self, call: types.Message, state: FSMContext):
       data_state = await state.get_data()
       if 'location_photo_id' not in data_state:
           return
       await call.bot.download(data_state['location_photo_id'], F"img/{data_state['location_photo_id']}.jpg")
       data_state[self.key_data_in_state] = F"img/{data_state['location_photo_id']}.jpg"
       await state.update_data(data_state)

    async def _after_get_answer(self, call: types.Message, state: FSMContext):
        published = await self.__publish_via_core(call, state)
        if published:
            await self.__response_finish(call, state)

    async def __response_finish(self, call: types.Message, state: FSMContext):
        text = await self.__get_respronse_finish_text() 
        keyboard = await self.__get_inline_keyboard_for_finish(call, state)
        await self.message_answer(call, text, keyboard)

    async def __get_respronse_finish_text(self):
        return "Ваше объявление опубликовано"
    
    async def __get_inline_keyboard_for_finish(self, call: types.Message, state: FSMContext):
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="❌ на сегодня все", callback_data="main_menu"))
        builder.row(types.InlineKeyboardButton(text="📝 опубликовать еще", callback_data="publication_product"))
        return builder.as_markup()

    async def __publish_via_core(self, call: types.Message, state: FSMContext) -> bool:
        data_state = await state.get_data()
        core_client = CoreClient()
        headers = core_client._headers(call.from_user.id)
        headers["Idempotency-Key"] = str(uuid.uuid4())
        payload = {
            "name": data_state["publication_product_name"],
            "description": data_state["publication_product_description"],
            "category": data_state["publication_product_category_one_level"] or "",
            "category_two": data_state["publication_product_category_two_level"] or "",
            "category_three": data_state["publication_product_category_three_level"] or "",
            "price": int(data_state["publication_product_price"]),
            "photo": data_state["publication_product_photo"],
        }
        async with httpx.AsyncClient(timeout=core_client.timeout) as client:
            resp = await client.post(
                f"{core_client.base_url}/internal/v1/products/publish",
                headers=headers,
                json=payload,
            )
        if resp.status_code == 429:
            await self.message_answer(
                call,
                "Вы уже публиковали свой товар сегодня! Оплатите подписку или приходите завтра.",
            )
            return False
        duplicate = (
            resp.status_code == 409 and resp.json().get("error", {}).get("code") == "product_duplicate"
        ) or (resp.status_code == 200 and resp.json().get("idempotent_replay"))
        if duplicate:
            await self.message_answer(
                call,
                "Такая карточка уже есть в вашем прайс-листе. Откройте её в Mini App для повторной публикации "
                "или измените параметры нового товара.",
            )
            return False
        resp.raise_for_status()
        return True
              
