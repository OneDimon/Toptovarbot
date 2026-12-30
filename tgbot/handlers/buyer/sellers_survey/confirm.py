from aiogram import types
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from database.system.categories_product import CategoriesProductDatabase as DB_categories_product
from handlers.base_handler_class import  StepsBase
from config_data.config import *
import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo


def queued_survey_message(survey):
    if survey.get('status') != 'queued':
        return 'Опрос отправлен продавцам. Результаты появятся в истории опросов.'
    scheduled_at = survey.get('scheduled_at')
    if scheduled_at:
        try:
            scheduled = datetime.fromisoformat(scheduled_at.replace('Z', '+00:00'))
            if scheduled.tzinfo is not None:
                planned = scheduled.astimezone(ZoneInfo('Europe/Moscow')).strftime('%d.%m.%Y в %H:%M')
                return f'Опрос поставлен в очередь. Рассылка продавцам запланирована на {planned} МСК.'
        except (TypeError, ValueError):
            pass
    return 'Опрос поставлен в очередь. Время рассылки появится в истории опросов.'

class Confirm(StepsBase):
    def __init__(self):
        name = 'confirm'
        module = 'seller_survey'
        super().__init__(name, module)
    
    async def _get_text_for_question(self, call: types.CallbackQuery|types.Message, state: FSMContext) -> str:
        return "Проверьте данные, которые вы ввели"
        
    async def _get_builder_inline_keyboard_for_question(self, call: types.CallbackQuery|types.Message, state: FSMContext) -> InlineKeyboardBuilder:
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="📩 Отправить запрос продавцам", callback_data="send_seller_survey"))
        builder.row(types.InlineKeyboardButton(text="⬅️ Назад", callback_data="back_seller_survey"))

        return builder

    async def _after_get_answer(self, call: types.CallbackQuery | types.Message, state: FSMContext):
        from handlers.buyer.sellers_survey.core_client import SurveyCoreClient

        await self.__get_sellers_id(call, state)
        data_state = await state.get_data()
        core_client = SurveyCoreClient()
        if core_client.enabled:
            sellers_raw = data_state.get("seller_survey_sellers_id") or []
            flat_sellers = [int(s) for sub in sellers_raw for s in (sub if isinstance(sub, list) else [sub])]
            category_name = data_state["seller_survey_category_three_level"]
            category_id = await DB_categories_product.get_category_id(
                data_state["seller_survey_category_one_level"],
                data_state["seller_survey_category_two_level"],
                category_name,
            )
            survey = await core_client.create_survey(
                buyer_id=call.from_user.id,
                category_id=category_id,
                category_name=category_name,
                product_name=str(data_state.get("seller_survey_name_product", "")),
                photo_url=data_state.get("seller_survey_photo") or None,
                seller_ids=flat_sellers,
            )
            if survey is None:
                await self.message_answer(call, 'Не удалось создать опрос. Попробуйте ещё раз.')
                return
            await self.__message_answer_buyer(call, state, queued_survey_message(survey))
            await state.clear()
            return
        await self.__message_answer_buyer(call, state)
        hash_result = await self.__send_query_to_seller(call, state)
        await state.clear()
        await asyncio.sleep(900)
        await self.__message_answer_15_min(call, state, hash_result)
        await asyncio.sleep(900)
        await self.__message_answer_30_min(call, state, hash_result)

    async def __message_answer_buyer(self, call: types.CallbackQuery | types.Message, state: FSMContext, text=None):
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="🔙 Вернуться в меню покупателя", callback_data="buyer"))
        builder.row(types.InlineKeyboardButton(text="✅ на сегодня все", callback_data="main_menu"))
        builder.row(types.InlineKeyboardButton(text="🔍 искать еще", callback_data="seller_survey"))
        text = text or 'Результат запроса будет Вам предоставлен через 15 минут(предварительный) и еще 15 минут будет пополняться'
        await self.message_answer(call, text, builder.as_markup())

    async def __get_sellers_id(self, call: types.CallbackQuery | types.Message, state: FSMContext):
        data_state = await state.get_data()
        users_id = await DB_categories_product.get_user_id_from_categories(data_state['seller_survey_category_one_level'], 
                                                                           data_state['seller_survey_category_two_level'], 
                                                                           data_state['seller_survey_category_three_level'])
        data_state['seller_survey_sellers_id'] = []
        data_state['seller_survey_sellers_id'].append([x[0] for x in users_id])

        await state.update_data(data_state)

    async def __send_query_to_seller(self, call: types.CallbackQuery | types.Message, state: FSMContext):
        from datetime import datetime
        from handlers.seller.request_response_seller import request_seller
        data_state = await state.get_data()
        request_seller_obj = request_seller.RequestSeller()
        now = datetime.now()
        hash_request = await request_seller_obj.set_request_seller(call.from_user.id,
                                                    data_state['seller_survey_sellers_id']['id'], 
                                                    data_state['seller_survey_name_product'],
                                                    now.strftime("%Y-%m-%d %H:%M:%S"),
                                                    data_state['seller_survey_category_three_level'],
                                                    data_state['seller_survey_photo'])
        return hash_request
    

    async def __message_answer_15_min(self, call: types.CallbackQuery | types.Message, state: FSMContext, hash_result):
        text = "по данной ссылке вы можете посмтреть промежуточный результат опроса продавцов: " + 'http://tovartest.ru/catalog/?hash=' + hash_result
        await self.message_answer(call, text)

    async def __message_answer_30_min(self, call: types.CallbackQuery | types.Message, state: FSMContext, hash_result):
        text = "по данной ссылке вы можете посмтреть окнчательный результат опроса продавцов: " + 'http://tovartest.ru/catalog/?hash=' + hash_result
        await self.message_answer(call, text)
        
