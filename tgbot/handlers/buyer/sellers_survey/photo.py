from aiogram import types
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from handlers.base_handler_class import StepsBase
from aiogram.types import FSInputFile
from config_data.config import *


class Photo(StepsBase):
    def __init__(self):
        name = 'photo'
        module = 'seller_survey'
        super().__init__(name, module)

    async def _get_text_for_question(self, call: types.CallbackQuery|types.Message, state: FSMContext) -> str:
        data_state = await state.get_data()
        if self.key_data_in_state in data_state and data_state[self.key_data_in_state]:
            photo = FSInputFile(data_state[self.key_data_in_state])
            await call.bot.send_photo(call.from_user.id, photo)
            return "вы отправили данную фотографию, " "\n" + "Отпрвьте новую фотграфию или оставьте текущую." 
        else:
            return "Отправьте фотографию товара (обязательно для онлайн-опроса, без фото продолжить нельзя)."
            
    async def _get_builder_inline_keyboard_for_question(self, call: types.CallbackQuery|types.Message, state: FSMContext) -> InlineKeyboardBuilder:
        builder = InlineKeyboardBuilder()
        data_state = await state.get_data()
        if self.key_data_in_state in data_state and data_state[self.key_data_in_state]:
            builder.row(types.InlineKeyboardButton(text="💾 Оставить текущее", callback_data="current"))
        builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="back_seller_survey"))
        return builder

    async def _before_get_answer(self, call: types.CallbackQuery | types.Message, state: FSMContext):
        data_state = await state.get_data()
        if isinstance(call, types.CallbackQuery):
            if call.data == "current" and data_state.get(self.key_data_in_state):
                return
            await call.answer(
                "Фотография товара обязательна для онлайн-опроса. Пожалуйста, отправьте фото.",
                show_alert=True,
            )
            return True

        attempts = ((await state.get_data()).get("number_of_attempts", 0) or 0) + 1
        data_state["number_of_attempts"] = attempts
        await state.update_data(data_state)

        from modules.photo_verification_modules import PhotoVerificationModules
        photo_id = await PhotoVerificationModules.photo_verification(call, attempts)

        if photo_id:
            data_state['seller_survey_photo_id'] = photo_id
            await state.update_data(data_state)
            return
        else:
            return True
    
    async def _save_answer_data(self, call: types.CallbackQuery | types.Message, state: FSMContext):
        if isinstance(call, types.CallbackQuery):
            return
        data_state = await state.get_data()
        if 'seller_survey_photo_id' not in data_state:
           return
        await call.bot.download(data_state['seller_survey_photo_id'], F"img/{data_state['seller_survey_photo_id']}.jpg")
        data_state[self.key_data_in_state] = F"img/{data_state['seller_survey_photo_id']}.jpg"
        await state.update_data(data_state)
     
    async def _go_to_next_step(self, call: types.CallbackQuery, state: FSMContext):
        from . import NameProduct
        await NameProduct().start_of_step(call, state)

