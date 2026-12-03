from aiogram import types
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from handlers.base_handler_class import StepsBase
from config_data.config import *
from .core_client import CoreClient

class Confirm (StepsBase):
    def __init__(self):
        name = 'confirm'
        module = 'categories_search'
        super().__init__(name, module)
    
    async def _get_text_for_question(self, call: types.CallbackQuery | types.Message, state: FSMContext) -> str:
        text = 'Вы сделали свой выбор'
        data_state = await state.get_data()
        text += '\n' + data_state['categories_search_category_one_level'] + '\n' + data_state['categories_search_category_two_level'] + '\n' + data_state['categories_search_category_three_level']
        return text
    
    async def _get_builder_inline_keyboard_for_question(self, call: types.CallbackQuery | types.Message, state: FSMContext) -> InlineKeyboardBuilder:
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="⬅️ Назад", callback_data="back_categories_search"))
        builder.row(types.InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_categories_search"))
        return builder
    
    async def _save_answer_data(self, call: types.CallbackQuery | types.Message, state: FSMContext):
        await self.__set_result_search_in_database(call, state)
        await self.__response_finish(call, state)

    async def __set_result_search_in_database(self, call: types.CallbackQuery | types.Message, state: FSMContext):
        data_state = await state.get_data()
        result = await CoreClient().search_sellers(
            category_one=data_state['categories_search_category_one_level'],
            category_two=data_state['categories_search_category_two_level'],
            category_three=data_state['categories_search_category_three_level'],
            buyer_id=call.from_user.id,
        )
        data_state['hash_categories_search'] = result.get('link', '')
        await state.update_data(data_state)

    async def __response_finish(self, call: types.CallbackQuery | types.Message, state: FSMContext):
        data_state = await state.get_data()
        link = 'http://tovartest.ru/contact/?link=' + data_state['hash_categories_search']
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="✅ На сегодня всё", callback_data="main_menu"))
        builder.row(types.InlineKeyboardButton(text="🔍 Искать ещё", callback_data="categories_search"))
        await self.message_answer(call, 'Ваш поиск завершен, вы можете посмотреть результаты поиска \n' + link + '', builder.as_markup())

