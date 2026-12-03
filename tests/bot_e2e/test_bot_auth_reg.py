from __future__ import annotations

from typing import Any, Optional
from unittest.mock import AsyncMock

import pytest

from tests.bot_e2e.driver import BotTestDriver, TG_ID_MIN


class InMemoryUserStore:
    """Minimal in-memory replacement for DB_users and DB_referral for isolated E2E tests."""

    def __init__(self) -> None:
        self.users: dict[int, dict[str, Any]] = {}
        self.referrals: list[tuple[int, str, Any]] = []

    async def get_user(self, user_id: int) -> Optional[dict[str, Any]]:
        return self.users.get(user_id)

    async def add_user(self, user_id: int, full_name: str) -> None:
        self.users[user_id] = {
            "id": user_id,
            "name": full_name,
            "offerta": False,
            "tfone": None,
            "city": None,
            "is_admin": False,
        }

    async def set_user_offerta(self, user_id: int, value: bool) -> None:
        if user_id in self.users:
            self.users[user_id]["offerta"] = value

    async def set_t_phone(self, user_id: int, phone: str) -> None:
        if user_id in self.users:
            self.users[user_id]["tfone"] = phone

    async def set_user_city(self, user_id: int, city: str) -> None:
        if user_id in self.users:
            self.users[user_id]["city"] = city

    async def add_referral(self, user_id: int, referral_link: str, referer_id: Any) -> None:
        self.referrals.append((user_id, referral_link, referer_id))


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> InMemoryUserStore:
    mem = InMemoryUserStore()

    from tests.bot_e2e.driver import _bootstrap_env
    _bootstrap_env()

    from handlers.general.user.user_class import User  # type: ignore[import-not-found]
    from database.general.users import UsersDatabase as DB_users  # type: ignore[import-not-found]
    from database.general.referral_program import ReferralDatabase as DB_referral  # type: ignore[import-not-found]

    monkeypatch.setattr(User, "_search_user", staticmethod(mem.get_user))
    monkeypatch.setattr(User, "if_admin", staticmethod(AsyncMock(return_value=False)))
    monkeypatch.setattr(DB_users, "add_user", staticmethod(mem.add_user))
    monkeypatch.setattr(DB_users, "set_user_offerta", staticmethod(mem.set_user_offerta))
    monkeypatch.setattr(DB_users, "set_t_phone", staticmethod(mem.set_t_phone))
    monkeypatch.setattr(DB_users, "set_user_city", staticmethod(mem.set_user_city))
    monkeypatch.setattr(DB_referral, "add_referral", staticmethod(mem.add_referral))

    return mem


@pytest.fixture
def driver(store: InMemoryUserStore) -> BotTestDriver:
    return BotTestDriver(tg_id=TG_ID_MIN + 101, username="e2e_auth_user", first_name="E2E")


@pytest.mark.asyncio
async def test_start_new_user_requests_offerta(driver: BotTestDriver, store: InMemoryUserStore) -> None:
    """REG-01: /start for a new user creates record and asks for offerta."""
    calls = await driver.send("/start")
    assert driver.tg_id in store.users
    texts = [c.display_text for c in calls if c.display_text]
    assert any("пользовательским соглашением" in t for t in texts)
    buttons = [b.callback_data for c in calls for b in c.flat_buttons()]
    assert "confirm_offerta" in buttons


@pytest.mark.asyncio
async def test_start_existing_user_shows_main_menu(driver: BotTestDriver, store: InMemoryUserStore) -> None:
    """Existing user with offerta=True and phone set gets main menu."""
    await store.add_user(driver.tg_id, "Existing")
    await store.set_user_offerta(driver.tg_id, True)
    await store.set_t_phone(driver.tg_id, "+79990001122")

    calls = await driver.send("/start")
    texts = [c.display_text for c in calls if c.display_text]
    assert any("Продавец" in t and "Покупатель" in t for t in texts)
    buttons = [b.callback_data for c in calls for b in c.flat_buttons()]
    assert {"seller", "buyer", "loader"}.issubset(set(buttons))


@pytest.mark.asyncio
async def test_start_login_code_success_and_failure(
    driver: BotTestDriver,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """/start login_<code> confirms browser login or reports expired link."""
    from services.bot import client as bot_client  # type: ignore[import-not-found]

    confirm_mock = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(bot_client.CoreClient, "confirm_bot_login", confirm_mock)

    calls = await driver.send("/start login_ABC123")
    confirm_mock.assert_awaited_once_with(driver.tg_id, "ABC123")
    assert any("Вход на сайте подтверждён" in c.display_text for c in calls)

    confirm_fail = AsyncMock(side_effect=RuntimeError("expired"))
    monkeypatch.setattr(bot_client.CoreClient, "confirm_bot_login", confirm_fail)

    calls_fail = await driver.send("/start login_EXPIRED")
    assert any("Не удалось подтвердить вход" in c.display_text for c in calls_fail)


@pytest.mark.asyncio
async def test_start_share_contact_and_send_contact(
    driver: BotTestDriver,
    store: InMemoryUserStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """/start share_contact asks for contact; sending contact saves phone."""
    await store.add_user(driver.tg_id, "ContactUser")
    await store.set_user_offerta(driver.tg_id, True)

    from services.bot import client as bot_client  # type: ignore[import-not-found]
    monkeypatch.setattr(bot_client.CoreClient, "sync_contact", AsyncMock(return_value=None))

    calls = await driver.send("/start share_contact")
    assert any("отправить контакт" in c.display_text for c in calls)
    assert any(b.request_contact for c in calls for b in c.flat_buttons())

    calls_contact = await driver.contact("+79991234567")
    assert store.users[driver.tg_id]["tfone"] == "+79991234567"
    assert any("Ваш контакт добавлен" in c.display_text for c in calls_contact)

    foreign_contact = await driver.contact("+79997654321", owner_id=driver.tg_id + 1)
    assert store.users[driver.tg_id]["tfone"] == "+79991234567"
    assert any("Отправьте свой контакт" in c.display_text for c in foreign_contact)


@pytest.mark.asyncio
async def test_reg_offerta_decline_and_accept_with_sponsor(
    driver: BotTestDriver,
    store: InMemoryUserStore,
) -> None:
    """REG-02 & REG-03: sponsor binding via /start <id>, repeated /start without offerta still asks offerta, confirm_offerta moves to contact."""
    sponsor_id = "641074145"
    await driver.send(f"/start {sponsor_id}")
    assert any(r[0] == driver.tg_id and str(r[2]) == sponsor_id for r in store.referrals)

    # Without accepting offerta, /start again still asks for offerta
    calls_again = await driver.send("/start")
    assert any("пользовательским соглашением" in c.display_text for c in calls_again)

    # Accepting offerta moves to contact request
    calls_ok = await driver.press("confirm_offerta")
    assert store.users[driver.tg_id]["offerta"] is True
    assert any("отправить контакт" in c.display_text for c in calls_ok)


@pytest.mark.asyncio
async def test_reg_buyer_role_and_city_flow(
    driver: BotTestDriver,
    store: InMemoryUserStore,
) -> None:
    """REG-04, REG-05, REG-07: after registration, selecting buyer asks city and confirms it."""
    await store.add_user(driver.tg_id, "BuyerUser")
    await store.set_user_offerta(driver.tg_id, True)
    await store.set_t_phone(driver.tg_id, "+79991112233")

    calls_buyer = await driver.press("buyer")
    assert any("Из какого вы города?" in c.display_text for c in calls_buyer)

    calls_city = await driver.send("Москва")
    assert any("Вы из города Москва?" in c.display_text for c in calls_city)
    assert "get_city_confirm" in [b.callback_data for c in calls_city for b in c.flat_buttons()]

    calls_confirm = await driver.press("get_city_confirm")
    assert store.users[driver.tg_id]["city"] == "Москва"
    assert any("Вы вошли как Покупатель!" in c.display_text for c in calls_confirm)


@pytest.mark.asyncio
async def test_start_login_code_invalid_formats_do_not_crash(
    driver: BotTestDriver,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """BUG-001: invalid /start login_<code> formats return clear message without calling CoreClient."""
    from services.bot import client as bot_client  # type: ignore[import-not-found]

    confirm_mock = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(bot_client.CoreClient, "confirm_bot_login", confirm_mock)

    for payload in ("/start login_", "/start login_a", f"/start login_{'x' * 200}"):
        calls = await driver.send(payload)
        assert any("Некорректный код входа" in c.display_text for c in calls)

    confirm_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_onboarding_text_fallback_for_offerta_and_contact(
    driver: BotTestDriver,
    store: InMemoryUserStore,
) -> None:
    """BUG-002: plain text during offerta or contact step replies with a helpful prompt."""
    await store.add_user(driver.tg_id, "FallbackUser")

    calls_offerta = await driver.send("привет")
    assert any("пользовательского соглашения" in c.display_text for c in calls_offerta)

    await store.set_user_offerta(driver.tg_id, True)
    calls_contact = await driver.send("мой номер 123")
    assert any("отправьте ваш контакт" in c.display_text for c in calls_contact)


@pytest.mark.asyncio
async def test_reg_buyer_rejects_blank_or_invalid_city(
    driver: BotTestDriver,
    store: InMemoryUserStore,
) -> None:
    """BUG-003: whitespace-only or invalid city is rejected and stripped when valid."""
    await store.add_user(driver.tg_id, "CityUser")
    await store.set_user_offerta(driver.tg_id, True)
    await store.set_t_phone(driver.tg_id, "+79991112233")

    await driver.press("buyer")

    calls_blank = await driver.send("   ")
    assert any("корректное название города" in c.display_text for c in calls_blank)
    assert store.users[driver.tg_id]["city"] is None

    calls_valid = await driver.send("  Казань  ")
    assert any("Вы из города Казань?" in c.display_text for c in calls_valid)

    await driver.press("get_city_confirm")
    assert store.users[driver.tg_id]["city"] == "Казань"


@pytest.mark.asyncio
async def test_stale_seller_button_ignored_after_buyer_menu(
    driver: BotTestDriver,
    store: InMemoryUserStore,
) -> None:
    """BUG-004: pressing stale 'seller' inline button after /buyer_menu does not switch role."""
    await store.add_user(driver.tg_id, "RoleUser")
    await store.set_user_offerta(driver.tg_id, True)
    await store.set_t_phone(driver.tg_id, "+79991112233")
    await store.set_user_city(driver.tg_id, "Москва")

    calls_buyer = await driver.send("/buyer_menu")
    assert any("Вы вошли как Покупатель!" in c.display_text for c in calls_buyer)

    calls_stale_seller = await driver.press("seller")
    assert not any("Вы вошли как Продавец!" in c.display_text for c in calls_stale_seller)
    assert any("Вы уже находитесь в меню покупателя" in c.display_text for c in calls_stale_seller)
