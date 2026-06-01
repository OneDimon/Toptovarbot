from aiogram import types
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from handlers.base_handler_class import BaseHandler
from database.general.referral_program import ReferralDatabase as DB_referral
from config_data.config import *
from globals.logger_class import CustomLogger

class Subscription (BaseHandler):

    async def subscription_menu(self, call: types.CallbackQuery, state: FSMContext):
        data_user_ref_program = await DB_referral.get_data_user_ref_program(call.from_user.id)
        price_subscription = await self._get_price_subscription(data_user_ref_program['status'])
        builder = await self._get_builder_menu(price_subscription)
        text = await self._get_text_menu(data_user_ref_program)
        await self.message_answer(call, text, builder.as_markup())
        
    async def buy_subscription_1_day(self, call: types.CallbackQuery, state: FSMContext):
        await CustomLogger('logs/acton_log/buy_subscription.log').logging_info_user_action(call.from_user, 'начал покупку подписки 1 день')
        price_subscription = 2
        await self._buy_subscription_start(call, state, price_subscription, 'day')

    async def buy_subscription_month(self, call: types.CallbackQuery, state: FSMContext):
        await CustomLogger('logs/acton_log/buy_subscription.log').logging_info_user_action(call.from_user, 'начал покупку подписки месяц')
        data_user_ref_program = await DB_referral.get_data_user_ref_program(call.from_user.id)
        price_subscription = await self._get_price_subscription(data_user_ref_program['potential_status'])
        await self._buy_subscription_start(call, state, price_subscription, 'month')

    async def _buy_subscription_start(self, call: types.CallbackQuery, state: FSMContext, price_subscription, type_subscription):
        from handlers.general.user.user_class import User
        from database.payment.coins_wallet import CoinsWalletDatabase as DB_wallet
        if_subscription = await User._if_subscribshed(call.from_user.id)

        if if_subscription:
            await self.message_answer(call, "Вы уже оформили подписку!", None)
            await CustomLogger('logs/acton_log/buy_subscription.log').logging_info_user_action(call.from_user, 'пользователь уже оформил подписку')
            return
        # Проверяем баланс из coins_wallet (основной) с фоллбеком на referral.balance
        coins_balance = await DB_wallet.get_balance(call.from_user.id)
        if coins_balance < price_subscription:
            builder = InlineKeyboardBuilder()
            builder.row(types.InlineKeyboardButton(text="💰 Пополнить баланс", callback_data="top_up_balance"))
            await self.message_answer(
                call,
                f"❌ Недостаточно коинов для подписки!\n"
                f"Нужно: {price_subscription} коинов\n"
                f"На балансе: {coins_balance:.2f} коинов",
                builder.as_markup()
            )
            await CustomLogger('logs/acton_log/buy_subscription.log').logging_info_user_action(call.from_user, 'недостаточно коинов для покупки подписки')
            return
        await self._buy_subscription_mid(call, state, price_subscription, type_subscription)

    
    async def _get_text_menu(self, data_user_ref_program)->str:
        text = 'ваш баланс: ' + str(data_user_ref_program['balance'] if data_user_ref_program['balance'] != None else 0) + ' баллов\n'
        text += 'подписка даст вам: \n'
        text += '1. неограниченное количество публикаций в канале\n'
        text += '2. неограниченное количество запросов продавцам онлайн \n'
        text += '3. неограниченное количество запросов по категориям\n'
        text += '4. получать доход с рефферальной программы (необходимо купить месячную подписку)\n'
        return text
    
    async def _get_builder_menu(self, price_subscription: int) -> InlineKeyboardBuilder:
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="⏩ Продолжить пользоваться без подписки", callback_data="main_menu"))
        builder.row(types.InlineKeyboardButton(text=f"💳 Купить месячную подписку за {str(price_subscription)} баллов", callback_data="buy_subscription_month"))
        builder.row(types.InlineKeyboardButton(text="🗓️ Купить подписку на 1 день", callback_data="buy_subscription_1_day"))
        builder.row(types.InlineKeyboardButton(text="💰 Перейти к балансу", callback_data="balance_menu"))
        builder.row(types.InlineKeyboardButton(text="🏠 В главное меню", callback_data="main_menu"))
        return builder
    
    async def _get_price_subscription(self, status):
        """Стоимость подписки из rank_config (динамическая)."""
        from database.system.rank_config import RankConfigDatabase as DB_rank
        cost = await DB_rank.get_subscription_cost(status or 'ASSISTANT')
        if cost and cost > 0:
            return cost
        price_map = {
            'ASSISTANT': 20, 'STAR_1': 20, 'STAR_2': 40,
            'STAR_3': 70, 'DIRECTOR': 70,
        }
        return price_map.get(status, 20)
        
    async def _buy_subscription_mid(self, call: types.CallbackQuery, state: FSMContext, price_subscription, type_subscription):
        from datetime import datetime
        from dateutil.relativedelta import relativedelta
        from handlers.general.user.user_class import User
        
        try:
            await self._buy_subscription_end(call.from_user.id, price_subscription)
        except:
            await self.message_answer(call, "Произошла ошибка при покупке подписки! Мы уже работаем над исправлением, пожалуйста, повторите попытку позже", None)
            return 
        
        if type_subscription == 'month':
            await User._add_subscribtion(call.from_user.id, datetime.now() + relativedelta(months=1))
        if type_subscription == 'day':
            await User._add_subscribtion(call.from_user.id, datetime.now() + relativedelta(days=1))
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="🏠 В главное меню", callback_data="main_menu"))
        await self.message_answer(call, "Подписка оформлена!", builder.as_markup())
        await Subscription().subscription_menu(call, state)

    async def _buy_subscription_end(self, user_id, points = 50):
        all_referrers = await DB_referral.get_all_referrers(user_id)
        all_referrers = [list(referrer) for referrer in all_referrers]
        # Списать коины из coins_wallet
        from database.payment.coins_wallet import CoinsWalletDatabase as DB_wallet
        success, _ = await DB_wallet.spend_coins(
            user_id, points,
            f'Подписка OptTovar: {points} коинов'
        )
        if not success:
            raise ValueError(f'Недостаточно коинов на кошельке у user {user_id}')
        await self._substract_balance(all_referrers[0], points)
        await self._add_LO(all_referrers[0], points)
        await self._add_GO(all_referrers, points)
        await self._add_SOP(all_referrers, points)
        await self._update_referrer_points(all_referrers)
        await DB_referral.update_data_ref_program_after_buy(all_referrers)
        await CustomLogger('logs/acton_log/buy_subscription.log').logging_system_info(f'данные о пользователе обновлены в бд {user_id}')
        # Уведомить прямого спонсора о покупке подписки
        try:
            from modules.notification_service import NotificationService
            from database.system.rank_config import RankConfigDatabase as DB_rank
            from database.general.users import UsersDatabase
            if len(all_referrers) > 1:  # есть спонсор
                sponsor = all_referrers[1]  # индекс 1 = прямой спонсор
                sponsor_id = sponsor[1] if isinstance(sponsor, (list, tuple)) else sponsor['user_id']
                buyer_user = await UsersDatabase.get_user_from_user_id(user_id)
                buyer_name = buyer_user[7] if buyer_user else f'Пользователь {user_id}'
                sponsor_go = (sponsor[5] or 0) if isinstance(sponsor, (list, tuple)) else (sponsor.get('group_points') or 0)
                sponsor_status = (sponsor[7] or 'ASSISTANT') if isinstance(sponsor, (list, tuple)) else (sponsor.get('status') or 'ASSISTANT')
                next_rank = await DB_rank.get_next_rank(sponsor_status)
                go_needed = 0
                next_name = ''
                if next_rank:
                    go_needed = max(0, next_rank[1] - sponsor_go)
                    next_name = next_rank[0]
                from loader import bot as _bot
                notif = NotificationService(_bot)
                await notif.notify_referral_subscribed(
                    sponsor_id=sponsor_id,
                    referral_name=buyer_name,
                    lo_amount=points,
                    current_go=sponsor_go,
                    next_rank=next_name,
                    go_needed=go_needed,
                )
        except Exception as e:
            pass
    
    async def _substract_balance(self, data_user_ref_program, points = 50):
        data_user_ref_program['balance'] -= points
        await CustomLogger('logs/acton_log/buy_subscription.log').logging_system_info(f"у пользователя {data_user_ref_program['user_id']} сняли {points} баллов с баланса")

    async def _add_LO(self, data_user_ref_program, points = 50):
        if data_user_ref_program['points'] == None:
            data_user_ref_program['points'] = points
        else:
            data_user_ref_program['points'] += points
        
        await CustomLogger('logs/acton_log/buy_subscription.log').logging_system_info(f"Пользователю {data_user_ref_program['user_id']} добавили {points} баллов к личному объему")
    
    async def _add_GO(self, all_referrers, points = 50):
        for referrer in all_referrers:
            if referrer['group_points'] == None:
                referrer['group_points'] = points
            else:
                referrer['group_points'] += points
            await CustomLogger('logs/acton_log/buy_subscription.log').logging_system_info(f"Пользователю {referrer['user_id']} добавили {points} баллов к групповому объему")
            if referrer['status'] != 'ASSISTANT':
                return
            
    async def _add_SOP(self, all_referrers, points = 50):
        for referrer in all_referrers:
            if referrer['sop'] == None:
                referrer['sop'] = points
            else:
                referrer['sop'] += points
            await CustomLogger('logs/acton_log/buy_subscription.log').logging_system_info(f"Пользователю {referrer['user_id']} добавили {points} баллов к общему объему")

    async def _update_referrer_points(self, all_referrers):
        for referrer in all_referrers:
            if referrer['points'] == None:
                referrer['points'] = 0
            if referrer['group_points'] == None:
                referrer['group_points'] = 0
            if referrer['sop'] == None:
                referrer['sop'] = 0