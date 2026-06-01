from aiogram.fsm.state import StatesGroup, State

class StateUser(StatesGroup):
    register_buyer_get_city = State()
    register_buyer_get_city_process = State()


class Location(StatesGroup):
    name = State()
    sector = State()
    building = State()
    floar = State()
    line = State()
    place = State()
    address = State()
    photo = State()
    description = State()

class LocationLoader(StatesGroup):
    name = State()
    sector = State()
    building = State()
    floar = State()
    line = State()
    address = State()
    description = State()

class Contacts(StatesGroup):
    telegram = State()
    whatsapplink = State()
    adminvklink = State()
    add = State()
    edit = State()
    delete = State()
    edit_or_delete = State()


class Organization(StatesGroup):
    organization = State()

class PublicationProduct(StatesGroup):
    name = State()
    description = State()
    categories_inline = State()
    price = State()
    photo = State()

class CategoriesSearch(StatesGroup):
    category_one_level = State()
    category_two_level = State()
    category_three_level = State()
    confirm = State()
    inline = State()

class SellerSurvey(StatesGroup):
    categories_inline = State()
    confirm_category = State()
    photo = State()
    name_product = State()
    confirm = State()

class Balance(StatesGroup):
    menu = State()
    top_up = State()
    out = State()
    transaction_history = State()

class ConfirmLocationSeller(StatesGroup):
    photo = State()
    name_seller = State()
    text_address = State()
    comment = State()

class Admin(StatesGroup):
    rejection_comment = State()

class LocationConfirmation(StatesGroup):
    confirmation = State()
    comment = State()

class AddingAdminRights(StatesGroup):
    add = State()

class DeliveryOrderCreate(StatesGroup):
    """Покупатель создаёт заявку на отгрузку."""
    description  = State()
    address_from = State()
    address_to   = State()
    confirm      = State()

class DeliveryOrderComplete(StatesGroup):
    """Грузчик завершает заявку."""
    photo   = State()
    comment = State()

class LeaveReview(StatesGroup):
    """FSM для оставления отзыва (покупатель, продавец, грузчик — универсальный)."""
    rating       = State()   # пользователь выбирает 1-5 звёзд
    review_text  = State()   # текст отзыва (необязательный)
    confirm      = State()   # подтверждение перед отправкой

class SellerVerification(StatesGroup):
    """Продавец инициирует верификацию."""
    confirm_start   = State()   # подтверждение начала процесса

class VerifierFlow(StatesGroup):
    """Верификатор проверяет продавца."""
    enter_telegram  = State()   # ввод TG-контакта продавца
    enter_whatsapp  = State()   # ввод WhatsApp продавца
    enter_vk        = State()   # ввод VK продавца (если есть)
    take_photo      = State()   # фото места (ряд/место видно)
    confirm         = State()   # итоговое подтверждение
