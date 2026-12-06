from aiogram import types
from aiogram.fsm.context import FSMContext
import httpx

from handlers.base_handler_class import StepsBase
from services.bot.client import CoreClient


class Add(StepsBase):
    def __init__(self):
        name = 'add'
        module = 'adding_admin_rights'
        super().__init__(name, module)

    async def _get_text_for_question(self, call, state):
        return 'Введите id пользователя, которому хотите дать права администратора'

    async def _before_get_answer(self, mess: types.Message, state: FSMContext):
        raw = (mess.text or '').strip()
        if not raw.isdigit() or int(raw) <= 0:
            await mess.answer('Введите корректный числовой Telegram ID пользователя.')
            return True

        client = CoreClient()
        try:
            res = await client.grant_admin_rights(mess.from_user.id, int(raw))
            await state.update_data(grant_admin_result=res)
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 403:
                await mess.answer('Доступ запрещён: требуются права администратора.')
            elif status == 404:
                await mess.answer('Пользователь не найден.')
            else:
                await mess.answer('Не удалось выдать права администратора.')
            return True

    async def _save_answer_data(self, mess: types.Message, state: FSMContext):
        return await super()._save_answer_data(mess, state)

    async def _after_get_answer(self, call, state):
        data = await state.get_data()
        res = data.get('grant_admin_result') or {}
        if res.get('already_admin'):
            await self.message_answer(call, 'У пользователя уже есть права администратора')
        else:
            await self.message_answer(call, 'Админ добавлен')
