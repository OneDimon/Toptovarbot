from states.states import StateUser
import re
from aiogram import types
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from database.general.users import UsersDatabase as DB_users
from database.general.referral_program import ReferralDatabase as DB_referral
from handlers.base_handler_class import BaseHandler
from config_data.config import *
from aiogram import types
from aiogram.types import BotCommand, BotCommandScopeDefault
from aiogram import Bot
from globals.event_dispatcher import event_dispatcher


class User (BaseHandler):
    @staticmethod
    async def start(start : types.Message, state : FSMContext):
        await state.clear()
        # Обработка deep link верификации: /start verify_TOKEN
        if start.text and start.text.startswith('/start verify_'):
            token = start.text.split('verify_')[1].strip()
            from handlers.general.verification.verifier_flow import handle_verify_start
            await handle_verify_start(start, state, token)
            return
        if start.text and start.text.startswith('/start login_'):
            code = start.text.split('login_', 1)[1].strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", code):
                await User.message_answer(start, "Некорректный код входа. Запросите новую ссылку на сайте.")
                return
            from services.bot.client import CoreClient
            try:
                await CoreClient().confirm_bot_login(start.from_user.id, code)
                await User.message_answer(start, "Вход на сайте подтверждён. Вернитесь в браузер.")
            except Exception:
                await User.message_answer(start, "Не удалось подтвердить вход. Ссылка устарела или уже использована.")
            return
        if start.text and start.text.strip() == '/start share_contact':
            await User._get_t_phone(start, state)
            return
        userData = await User._search_user(start.from_user.id)
        await User.__get_bot_command(start.bot)
        if not userData:
            await User.__add_user(start, state)
        elif userData['offerta'] == False:
            await User._get_offerta(start, state)
        elif userData['tfone'] == None or userData['tfone'] == '' or  userData['tfone'] == 'None':
            await User._get_t_phone(start, state)
        else:
            await User.__response_main_menu(start)
 
    @staticmethod
    async def start_callback(call : types.CallbackQuery, state : FSMContext):
        await state.clear()
        userData = await User._search_user(call.from_user.id)
        await User.__get_bot_command(call.bot)
        if userData['offerta'] == False:
            await User._get_offerta(call, state)
        elif userData['tfone'] == None:
            await User._get_t_phone(call, state)
        else:
            await User.__response_main_menu(call)

    @staticmethod
    async def main_menu(start : types.CallbackQuery, state : FSMContext):
        await state.clear()
        await User.__get_bot_command(start.bot)
        await User.__response_main_menu(start)

    @staticmethod
    async def seller(seller : types.CallbackQuery|types.Message, state : FSMContext):
        if isinstance(seller, types.CallbackQuery):
            state_data = await state.get_data()
            if state_data.get("active_role") == "buyer":
                await seller.answer(
                    "Вы уже находитесь в меню покупателя. Для перехода в меню продавца используйте /seller_menu.",
                    show_alert=True,
                )
                return
        from handlers.seller.location.location_class import Location      
        from handlers.seller.contacts.contacts_class import Contacts
        from handlers.seller.organization.organization_class import Organization
        from handlers.seller.location.name import Name
        await state.clear()
        if_location = await Location.if_location(seller.from_user.id)
        if_contact = await Contacts.if_contacts(seller.from_user.id)
        if_organization = await Organization.if_organization(seller.from_user.id)
        if not if_location:
            await Name().start_of_step(seller, state)
            return
        elif not if_contact:
            await Contacts().contacts_menu(seller, state)
            return
        elif not if_organization:
            await Organization().start_of_step(seller, state)
            return
        else:
            keyboard = await User.__get_seller_menu()
            await User.message_answer(seller, "Вы вошли как Продавец!", keyboard)
            return

    @staticmethod
    async def buyer(call : types.CallbackQuery|types.Message, state : FSMContext):
        await state.clear()
        await state.update_data(active_role="buyer")
        userData = await User._search_user(call.from_user.id)
        if not userData['city']:
            await User.get_city_states(call, state)
        else:
            buyer_keyboard = await User.__get_buyer_menu()
            await User.message_answer(call, "Вы вошли как Покупатель!", buyer_keyboard)

    @staticmethod
    async def loader(call : types.CallbackQuery|types.Message, state : FSMContext):
        from handlers.loader.location import Location, Name
        await state.clear()
        if_location = await Location.if_location(call.from_user.id)
        if not if_location:
            await Name().start_of_step(call, state)
            return
        else:
            keyboard = await User.__get_loader_menu()
            await User.message_answer(call, "Вы вошли как Грузчик!", keyboard)
            return

    @staticmethod
    async def profile(call : types.CallbackQuery, state : FSMContext):
        from handlers.seller.contacts.contacts_class import Contacts
        from handlers.seller.location.location_class import Location
        userData = await User._search_user(call.from_user.id)  
        contacts_all = await Contacts.get_all_contacts(call.from_user.id)    
        Location_data = await Location.get_location(call.from_user.id)    
        text_profile = await User.__get_text_profile(userData, contacts_all, Location_data)   
        inline_builder = await User.__get_inline_keyboard_profile()        
        await User.message_answer(call, text_profile, inline_builder)

    @staticmethod
    async def get_city_states(call : types.CallbackQuery, state : FSMContext):
        await state.set_state(StateUser.register_buyer_get_city)
        await User.message_answer(call, "Из какого вы города?")

    @staticmethod
    async def get_city_confirm(call : types.CallbackQuery, state : FSMContext):
        data_state = await state.get_data()
        await DB_users.set_user_city(call.from_user.id, data_state["city"])
        await state.set_state(None)
        await state.update_data(active_role="buyer")
        buyer_keyboard = await User.__get_buyer_menu()
        await User.message_answer(call, "Вы вошли как Покупатель!", buyer_keyboard)

    @staticmethod
    async def set_user_city(message : types.Message, state : FSMContext):
        city = (message.text or "").strip()
        if not city or len(city) > 120 or not any(ch.isalnum() for ch in city):
            await User.message_answer(
                message,
                "Пожалуйста, введите корректное название города (от 1 до 120 символов, с буквами или цифрами).",
            )
            return
        await state.set_state(StateUser.register_buyer_get_city_process)
        await state.set_data({"city": city})
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="✅ Правильно", callback_data="get_city_confirm"))
        builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="get_city_cancel"))
        state_data = await state.get_data()
        await User.message_answer(message, "Вы из города " + state_data["city"] + "?", builder.as_markup())
    
    @staticmethod
    async def confirm_offerta(call : types.CallbackQuery, state : FSMContext):
        await DB_users.set_user_offerta(call.from_user.id, True)
        await event_dispatcher.dispatch('new_set_offerta', call=call, state = state)
        await User.start_callback(call, state)
 
    @staticmethod
    async def set_t_phone(message : types.Message, state : FSMContext):
        if message.contact.user_id != message.from_user.id:
            await User.message_answer(message, "Отправьте свой контакт кнопкой «📱 Отправить».")
            return
        await DB_users.set_t_phone(message.from_user.id, message.contact.phone_number)
        try:
            from services.bot.client import CoreClient
            await CoreClient().sync_contact(
                acting_user_id=message.from_user.id,
                phone=message.contact.phone_number,
                name=message.from_user.full_name,
            )
        except Exception:
            pass
        await User.message_answer(message, "Ваш контакт добавлен", reply_markup=types.ReplyKeyboardRemove())
        await event_dispatcher.dispatch('new_set_t_phone', call=message, state = state)
        await User.start(message, state)

    @staticmethod
    async def onboarding_text_fallback(message : types.Message, state : FSMContext):
        userData = await User._search_user(message.from_user.id)
        if not userData:
            return
        if userData.get('offerta') == False:
            await User.message_answer(
                message,
                "Пожалуйста, нажмите кнопку «✔️ Согласен с условиями пользовательского соглашения» под сообщением выше.",
            )
            return
        if userData.get('tfone') in (None, '', 'None'):
            await User.message_answer(
                message,
                "Пожалуйста, отправьте ваш контакт, нажав кнопку «📱 Отправить» ниже.",
            )
            return

    @staticmethod
    async def get_contacts_helpers(call : types.CallbackQuery, state : FSMContext):
        text = ("Нужна помощь? Свяжитесь с нами одним из спсобов:\n"
                "Telegram - @opttovar_support\n"
                "WhatsApp - https://wa.me/your_number\n"
                "почта - support@opttovar.ru")
        await call.answer(text)

    @staticmethod
    async def if_admin(user_id : int):
        user_info = await DB_users.get_user_from_user_id(user_id)
        return user_info['rights'] == 'admin'
    
    @staticmethod
    async def _search_user(user_id : int):
        user_data = await DB_users.get_user_from_user_id(user_id)
        if not user_data:
            return False
        return user_data
    
    @staticmethod
    async def about_bot(call : types.CallbackQuery):
        text = ("⏳ Успей присоединиться к революционной системе! 👥🌟\n"
                "🔒 Количество мест ограничено.\n"
                "Последующие подписки на @OptTovarBot платные.\n\n"

                "💡 Наш бот - это самый короткий путь между\n"
                "оптовыми продавцами и покупателями. 🚀\n\n"

                "⏱️ Это сотни часов ⏳ и тысячи средств 💰💰,сэкономленных на поисках"
                " товаров для покупателей или\n"
                "рекламе товаров для продавцов.\n\n"

                "📚 Бот - это база-каталог с новинками в канале, прямыми контактами и возможностью "
                "в несколько кликов:\n\n"

                "🔎 Для покупателя:\n"
                "💬 Выдаст вам контакты и местоположение оптовых продавцов с ценой и наличием товара "
                "на данный момент\n"
                "по нажатию кнопки\n"
                '"Онлайн запрос продавцам" 💲\n'
                "🔍 Выдаст возможных продавцов искомого товара по запрашиваемой категории. 🛍️\n\n"

                "💼 Для продавцов:\n"
                "📢 Отрекламирует ваши товары и новинки в стержневом канале, "
                "и вы получите массу онлайн запросов на товары\n"
                "или обращений через ваши контакты конкретно по вашим категориям товаров. 💪\n\n"

                "🎯 Успей получить доступ к нашему боту и упростить свои оптовые сделки! 🤝💼\n")
        
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="🛍️ В меню продавца", callback_data="seller"))
        builder.row(types.InlineKeyboardButton(text="👤 В меню покупателя", callback_data="buyer"))
        builder.row(types.InlineKeyboardButton(text="🚚 Грузчик", callback_data="loader"))
        builder.row(types.InlineKeyboardButton(text="🏠 В главное меню", callback_data="main_menu"))
        await User.message_answer(call, text, builder.as_markup())

    @staticmethod
    async def _if_subscribshed(user_id : int):
        from datetime import datetime
        cur_date = datetime.now()  # уже является datetime.datetime
        data_user = await User._search_user(user_id)
        data_user_date = datetime.min if data_user['date_end_subscription'] is None else datetime.combine(data_user['date_end_subscription'], datetime.min.time())
        return (bool(data_user['subscription']) and (data_user_date > cur_date))
    @staticmethod
    async def _add_subscribtion(user_id : int, date):
        await DB_users.add_subscription(user_id, date)
        
    @staticmethod
    async def __add_user(start : types.Message, state : FSMContext):
        if " " in start.text:
            referer_id = start.text.split()[1]
        if not ('referer_id' in locals()):
            if (start.from_user.id == 641074145):
                referer_id = 1
            else:
                referer_id = 641074145
        referral_link = LINK_BOT + "?start=" + str(start.from_user.id)
        await DB_users.add_user(start.from_user.id, start.from_user.full_name)
        await DB_referral.add_referral(start.from_user.id, referral_link, referer_id)
        # Уведомить спонсора о новом реферале (риалтайм)
        try:
            from modules.notification_service import NotificationService
            notif = NotificationService(start.bot)
            new_name = start.from_user.full_name or f'Пользователь {start.from_user.id}'
            await notif.notify_new_referral(
                sponsor_id=referer_id,
                new_user_name=new_name,
                new_user_id=start.from_user.id,
            )
        except Exception:
            pass

        await event_dispatcher.dispatch('new_user_add', call=start, state = state)
        
        await User.start(start, state)


    @staticmethod
    async def _get_offerta(start : types.Message, state : FSMContext):
        text = "Продолжая пользоваться вы соглашаетесь с <b><a href='https://vk.com/@kotovskiy-otzyv'>пользовательским соглашением</a></b> и <b>политикой конфиденциальности</b>."
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="✔️ Согласен с условиями пользовательского соглашения", callback_data="confirm_offerta"))

        if type(start) == types.CallbackQuery:
            await start.message.answer(text, reply_markup=builder.as_markup())
        else:
            await start.answer(text, reply_markup=builder.as_markup())

    @staticmethod
    async def _get_t_phone(start : types.Message|types.CallbackQuery, state : FSMContext):
        text = 'Нажмите на кнопку, чтоб отправить контакт'

        keyboard = [
            [types.KeyboardButton(text="📱 Отправить", request_contact=True)],
            [types.KeyboardButton(text="Назад")]
        ]
        markup = types.ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)
        await User.message_answer(start, text, markup)
            
    @staticmethod
    async def __response_main_menu(start : types.Message|types.CallbackQuery):
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(
            text="🛒 Продавец", callback_data="seller")
        )
        builder.row(types.InlineKeyboardButton(
            text="🛍️ Покупатель", callback_data="buyer")
        )
        builder.row(types.InlineKeyboardButton(
            text="🚚 Грузчик", callback_data="loader")
        )
        if (await User.if_admin(start.from_user.id)):
            builder.row(types.InlineKeyboardButton(
                text="👑 Админ", callback_data="admin")
        )
        await User.message_answer(start, "Вы вошли как <b>Продавец</b> или <b>Покупатель</b>?", builder.as_markup())

    @staticmethod
    async def __get_seller_menu():
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(
            text="📺 Посмотреть тестовый канал", url="https://t.me/tovartest ")
        )
        builder.row(types.InlineKeyboardButton(
            text="📺 Посмотреть канал", url="https://t.me/optovi4ekchannel")
        )
        builder.add(types.InlineKeyboardButton(
            text="👥 Профиль", callback_data="profile")
        )
        builder.row(types.InlineKeyboardButton(
            text="👤 Мой профиль", callback_data="my_profile")
        )
        builder.add(types.InlineKeyboardButton(
            text="🤖 О боте", callback_data="about_bot")
        )
        builder.add(types.InlineKeyboardButton(
            text="💬 Чат", url="https://t.me/+iWuEszVObmw2ZmRi")
        )
        builder.row(types.InlineKeyboardButton(
            text="📞 Контакты поддержки", callback_data="contacts_supports") 
        )
        builder.add(types.InlineKeyboardButton(
            text="📈 Оформить подписку", callback_data="subscription_menu")
        )
        builder.row(types.InlineKeyboardButton(
            text="📦 Опубликовать Ваши товары (новинки)", callback_data="publication_product")
        )
        builder.row(types.InlineKeyboardButton(
            text="🔐 Верификация аккаунта", callback_data="request_verification")
        )
        builder.row(types.InlineKeyboardButton(
            text="👫 Реферальная программа", callback_data="referral_program")
        )
        builder.row(types.InlineKeyboardButton(text="💸 перейти к балансу", callback_data="balance_menu"))
        builder.row(types.InlineKeyboardButton(
            text="🔙 Основное меню", callback_data="main_menu")
        )
        return builder.as_markup()
    
    @staticmethod
    async def __get_loader_menu():
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(
            text="📺 Посмотреть тестовый канал", url="https://t.me/tovartest ")
        )
        builder.row(types.InlineKeyboardButton(
            text="📺 Посмотреть канал", url="https://t.me/optovi4ekchannel")
        )
        builder.add(types.InlineKeyboardButton(
            text="👥 Профиль", callback_data="profile")
        )
        builder.row(types.InlineKeyboardButton(
            text="👤 Мой профиль", callback_data="my_profile")
        )
        builder.add(types.InlineKeyboardButton(
            text="🤖 О боте", callback_data="about_bot")
        )
        builder.add(types.InlineKeyboardButton(
            text="💬 Чат", url="https://t.me/+iWuEszVObmw2ZmRi")
        )
        builder.row(types.InlineKeyboardButton(
            text="📞 Контакты поддержки", callback_data="contacts_supports") 
        )
        builder.add(types.InlineKeyboardButton(
            text="📈 Оформить подписку", callback_data="subscription_menu")
        )
        builder.row(types.InlineKeyboardButton(
            text="👫 Реферальная программа", callback_data="referral_program")
        )
        builder.row(types.InlineKeyboardButton(
            text="📦 Заявки на отгрузку", callback_data="delivery_open_orders")
        )
        builder.add(types.InlineKeyboardButton(
            text="📋 Мои заказы", callback_data="delivery_my_orders")
        )
        builder.row(types.InlineKeyboardButton(
            text="🔍 Задания верификации", callback_data="verification_tasks_list")
        )
        builder.row(types.InlineKeyboardButton(
            text="👫 Подтвердить локацию продавца", callback_data="confirm_location_seller")
        )
        builder.row(types.InlineKeyboardButton(text="💸 перейти к балансу", callback_data="balance_menu"))
        builder.row(types.InlineKeyboardButton(
            text="🔙 Основное меню", callback_data="main_menu")
        )
        return builder.as_markup()

    @staticmethod
    async def __get_buyer_menu():
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(
            text="📊 Опросить продавцов онлайн", callback_data="seller_survey")
        )
        builder.row(types.InlineKeyboardButton(
            text="📰 Новинки в тестовом канале",
            url="https://t.me/tovartest")
        )
        builder.row(types.InlineKeyboardButton(
            text="📰 Новинки в канале",
            url="https://t.me/optovi4ekchannel")
        )
        builder.add(types.InlineKeyboardButton(
            text="👥 Продавцы по категориям", callback_data="categories_search")
        )
        builder.row(types.InlineKeyboardButton(
            text="🚛 Заказать отгрузку", callback_data="buyer_create_delivery")
        )
        builder.add(types.InlineKeyboardButton(
            text="📋 Мои заявки на отгрузку", callback_data="buyer_my_deliveries")
        )
        builder.row(types.InlineKeyboardButton(
            text="👤 Мой профиль", callback_data="my_profile")
        )
        builder.add(types.InlineKeyboardButton(
            text="🤖 О боте", callback_data="about_bot")
        )
        builder.add(types.InlineKeyboardButton(
            text="📈 Оформить подписку", callback_data="subscription_menu")
        )
        builder.add(types.InlineKeyboardButton(
            text="📞 Контакты поддержки", callback_data="contacts_supports") 
        )
        builder.row(types.InlineKeyboardButton(
            text="👫 Реферальная программа", callback_data="referral_program")
        )
        builder.row(types.InlineKeyboardButton(text="💸 перейти к балансу", callback_data="balance_menu"))
        builder.row(types.InlineKeyboardButton(
            text="🔙 Назад", callback_data="main_menu") 
        )
        return builder.as_markup()
            
    @staticmethod
    async def __get_text_profile(userData, contacts_all, Location_data):
        text_contacts = await User.__get_text_contacts(contacts_all)
        text_organization = await User.__get_text_organization(userData)
        text_location = await User.__get_text_location(Location_data)

        text_all = f"{text_organization} \n \n \n {text_contacts}\n \n Местоположение: \n {text_location}"

        return text_all

    @staticmethod
    async def __get_text_contacts(all_contacts):
        telegram = ''
        whatsapp_link = ''
        admin_vk_link = ''
        if 'telegram' in all_contacts and all_contacts['telegram']:
            for contact_telegram in all_contacts['telegram']:
                telegram += ' ' + contact_telegram['contacts']

        if 'whatsapplink' in all_contacts and all_contacts['whatsapplink']:
            for contact_whatsapp_link in all_contacts['whatsapplink']:
                whatsapp_link += ' ' + contact_whatsapp_link['contacts']

        if 'adminvklink' in all_contacts and all_contacts['adminvklink']:
            for contact_phone in all_contacts['adminvklink']:
                admin_vk_link += ' ' + contact_phone['contacts']

        return f"Телеграм: {telegram} \n WhatsAppLink: {whatsapp_link} \n ссылка на админ страницу вк: {admin_vk_link}"
    
    @staticmethod
    async def __get_text_organization(userData):
        return f"Организация: {userData['organization']}"
    
    @staticmethod
    async def __get_text_location(location_data):
        text = ''
        text += f'корпус: {location_data["name_of_place"]} ' if location_data["name_of_place"]  else ''
        text += f'сектор: {location_data["sector"]}' if location_data['sector'] else ''
        text += f'здание: {location_data["building"]} ' if location_data['building'] else ''
        text += f'этаж: {location_data["floar"]} ' if location_data['floar'] else ''
        text += f'ряд: {location_data["line"]} ' if location_data['line'] else ''
        text += f'место: {location_data["place"]} ' if location_data['place'] else ''
        text += f'адрес: {location_data["address"]} ' if location_data['address'] else ''

        return text

    @staticmethod
    async def __get_inline_keyboard_profile():
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="🏢 Организация", callback_data="organization"))
        builder.row(types.InlineKeyboardButton(text="📞 Контактные данные", callback_data="contacts_menu") )
        builder.row(types.InlineKeyboardButton(text="📍 Место", callback_data="location"))
        builder.row(types.InlineKeyboardButton(text="↩️ Назад в меню", callback_data="seller"))
        builder.row()
        return builder.as_markup()

    @staticmethod
    async def __get_bot_command(bot: Bot):
        return
        commands = [
            BotCommand(
                command='start',
                description='Основное меню'
            ),
            BotCommand(
                command='seller_menu',
                description='Меню продавца'
            ),
            BotCommand(
                command='buyer_menu',
                description='Меню покупаетеля'
            ),
            BotCommand(
                command='loader_menu',
                description='Меню грузчика'
            ),
        ]
        await bot.set_my_commands(commands, BotCommandScopeDefault())
