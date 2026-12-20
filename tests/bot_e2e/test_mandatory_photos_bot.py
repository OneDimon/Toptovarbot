from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from aiogram import Bot, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from tests.bot_e2e.driver import DEFAULT_FAKE_TOKEN, TG_ID_MIN, _bootstrap_env
from tests.bot_e2e.mock_session import MockBotSession

_bootstrap_env()

from database.seller.location_seller import LocationSellerDatabase as DB_location  # noqa: E402
from handlers.buyer.sellers_survey.photo import Photo as BuyerSurveyPhoto  # noqa: E402
from handlers.seller.location.photo import Photo as SellerLocationPhoto  # noqa: E402
from states.states import Location as StateLocation  # noqa: E402
from states.states import SellerSurvey as StateSellerSurvey  # noqa: E402


USER_ID = TG_ID_MIN + 303


def _make_bot_and_state() -> tuple[Bot, MockBotSession, FSMContext]:
    session = MockBotSession()
    bot = Bot(token=DEFAULT_FAKE_TOKEN, parse_mode="HTML", session=session)
    storage = MemoryStorage()
    state = FSMContext(
        storage=storage,
        key=StorageKey(bot_id=bot.id, chat_id=USER_ID, user_id=USER_ID),
    )
    return bot, session, state


def _make_user() -> types.User:
    return types.User(id=USER_ID, is_bot=False, first_name="TestUser", username="tov030")


def _make_chat() -> types.Chat:
    return types.Chat(id=USER_ID, type="private", first_name="TestUser", username="tov030")


def _make_message(bot: Bot, message_id: int = 10, text: str | None = None, with_photo: bool = False) -> types.Message:
    photos = None
    if with_photo:
        photos = [
            types.PhotoSize(
                file_id="photo_file_123",
                file_unique_id="uniq_123",
                width=800,
                height=600,
                file_size=1024,
            )
        ]
    return types.Message(
        message_id=message_id,
        date=datetime.now(timezone.utc),
        chat=_make_chat(),
        from_user=_make_user(),
        text=text,
        photo=photos,
    ).as_(bot)


def _make_callback(bot: Bot, data: str, message_id: int) -> types.CallbackQuery:
    msg = types.Message(
        message_id=message_id,
        date=datetime.now(timezone.utc),
        chat=_make_chat(),
        from_user=types.User(id=bot.id, is_bot=True, first_name="TestBot"),
        text="...",
    ).as_(bot)
    return types.CallbackQuery(
        id="cb_1",
        from_user=_make_user(),
        chat_instance=str(USER_ID),
        message=msg,
        data=data,
    ).as_(bot)


def _seed_seller_location_state() -> dict[str, str]:
    return {
        "location_name": "р-к Садовод",
        "location_sector": "Сектор А",
        "location_building": "Корпус 1",
        "location_floar": "1",
        "location_line": "10",
        "location_place": "25",
        "location_address": "",
    }


@pytest.mark.asyncio
async def test_seller_location_photo_keyboard_has_no_skip_and_requires_photo() -> None:
    """POS/NEU: seller location photo prompt omits skip button and states photo is mandatory."""
    bot, session, state = _make_bot_and_state()
    handler = SellerLocationPhoto()
    trigger_cb = _make_callback(bot, data="next", message_id=1)

    await handler.start_of_step(trigger_cb, state)

    sent = session.last_message()
    assert sent is not None
    callbacks = [b.callback_data for b in sent.flat_buttons()]
    assert "skip" not in callbacks
    assert "current" not in callbacks
    assert "back_location" in callbacks
    assert "обязательно" in sent.display_text.lower()


@pytest.mark.asyncio
async def test_seller_location_stale_skip_and_unknown_callback_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    """NEG: stale skip or arbitrary callback on seller location photo is blocked with show_alert=True."""
    bot, session, state = _make_bot_and_state()
    add_mock = AsyncMock()
    monkeypatch.setattr(DB_location, "add_location", add_mock)

    handler = SellerLocationPhoto()
    await state.update_data(_seed_seller_location_state())
    await handler.start_of_step(_make_callback(bot, data="next", message_id=1), state)
    prompt_msg = session.last_message()
    assert prompt_msg is not None and prompt_msg.message_id is not None

    for cb_data in ("skip", "unexpected_cb"):
        session.clear()
        cb = _make_callback(bot, data=cb_data, message_id=prompt_msg.message_id)
        await handler.get_answer(cb, state)

        alerts = [c for c in session.calls if c.method_name == "answerCallbackQuery"]
        assert len(alerts) == 1
        assert alerts[0].show_alert is True
        assert "обязательна" in (alerts[0].text or "").lower()
        assert await state.get_state() == StateLocation.photo.state
        add_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_seller_location_current_blocked_without_photo_and_proceeds_with_photo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """POS/NEG: current without photo is blocked; current with existing photo proceeds to Description."""
    bot, session, state = _make_bot_and_state()
    add_mock = AsyncMock()
    monkeypatch.setattr(DB_location, "add_location", add_mock)

    handler = SellerLocationPhoto()
    await state.update_data(_seed_seller_location_state())
    await handler.start_of_step(_make_callback(bot, data="next", message_id=1), state)
    prompt_msg = session.last_message()
    assert prompt_msg is not None and prompt_msg.message_id is not None

    # NEG: current with no photo in state
    session.clear()
    await handler.get_answer(_make_callback(bot, data="current", message_id=prompt_msg.message_id), state)
    alerts = [c for c in session.calls if c.method_name == "answerCallbackQuery"]
    assert len(alerts) == 1
    assert alerts[0].show_alert is True
    assert await state.get_state() == StateLocation.photo.state
    add_mock.assert_not_awaited()

    # POS: current when photo already exists in state
    existing_photo = tmp_path / "existing_loc.jpg"
    existing_photo.write_bytes(b"fake-jpg")
    await state.update_data(location_photo=str(existing_photo))

    session.clear()
    await handler.start_of_step(_make_callback(bot, data="next", message_id=2), state)
    prompt_with_photo = session.last_message()
    assert prompt_with_photo is not None and prompt_with_photo.message_id is not None
    assert "current" in [b.callback_data for b in prompt_with_photo.flat_buttons()]

    session.clear()
    await handler.get_answer(_make_callback(bot, data="current", message_id=prompt_with_photo.message_id), state)
    assert [c for c in session.calls if c.method_name == "answerCallbackQuery"] == []
    add_mock.assert_awaited_once()
    assert await state.get_state() == StateLocation.description.state


@pytest.mark.asyncio
async def test_seller_location_message_photo_safely_increments_attempts_and_non_photo_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POS/NEG: number_of_attempts increments safely even when absent; text rejected, photo succeeds."""
    bot, session, state = _make_bot_and_state()
    add_mock = AsyncMock()
    download_mock = AsyncMock()
    monkeypatch.setattr(DB_location, "add_location", add_mock)
    monkeypatch.setattr(bot, "download", download_mock)

    handler = SellerLocationPhoto()
    await state.update_data(_seed_seller_location_state())
    await state.set_state(StateLocation.photo)

    # NEG: non-photo message increments number_of_attempts from 0 -> 1 without KeyError
    await handler.get_answer(_make_message(bot, message_id=50, text="no photo"), state)
    data = await state.get_data()
    assert data["number_of_attempts"] == 1
    assert await state.get_state() == StateLocation.photo.state
    add_mock.assert_not_awaited()

    # POS: valid photo message increments 1 -> 2, downloads photo, saves DB, advances
    await handler.get_answer(_make_message(bot, message_id=51, with_photo=True), state)
    data = await state.get_data()
    assert data["number_of_attempts"] == 2
    assert data["location_photo"] == "img/photo_file_123.jpg"
    download_mock.assert_awaited_once_with("photo_file_123", "img/photo_file_123.jpg")
    add_mock.assert_awaited_once()
    assert await state.get_state() == StateLocation.description.state


@pytest.mark.asyncio
async def test_buyer_survey_photo_keyboard_has_no_skip_photo_and_requires_photo() -> None:
    """POS/NEU: buyer survey photo prompt omits skip_photo and states photo is required."""
    bot, session, state = _make_bot_and_state()
    handler = BuyerSurveyPhoto()

    await handler.start_of_step(_make_callback(bot, data="confirm_seller_survey", message_id=1), state)

    sent = session.last_message()
    assert sent is not None
    callbacks = [b.callback_data for b in sent.flat_buttons()]
    assert "skip_photo" not in callbacks
    assert "current" not in callbacks
    assert "back_seller_survey" in callbacks
    assert "обязательно" in sent.display_text.lower()


@pytest.mark.asyncio
async def test_buyer_survey_stale_skip_photo_and_non_current_blocked() -> None:
    """NEG: stale skip_photo or arbitrary callback on buyer survey photo is blocked with show_alert=True."""
    bot, session, state = _make_bot_and_state()
    handler = BuyerSurveyPhoto()

    await handler.start_of_step(_make_callback(bot, data="confirm_seller_survey", message_id=1), state)
    prompt_msg = session.last_message()
    assert prompt_msg is not None and prompt_msg.message_id is not None

    for cb_data in ("skip_photo", "other_callback"):
        session.clear()
        await handler.get_answer(_make_callback(bot, data=cb_data, message_id=prompt_msg.message_id), state)

        alerts = [c for c in session.calls if c.method_name == "answerCallbackQuery"]
        assert len(alerts) == 1
        assert alerts[0].show_alert is True
        assert "обязательна" in (alerts[0].text or "").lower()
        assert await state.get_state() == StateSellerSurvey.photo.state
        data = await state.get_data()
        assert "seller_survey_photo" not in data


@pytest.mark.asyncio
async def test_buyer_survey_current_blocked_without_photo_and_proceeds_with_photo(tmp_path: Path) -> None:
    """POS/NEG: buyer survey current blocked when no photo in state; proceeds to NameProduct when present."""
    bot, session, state = _make_bot_and_state()
    handler = BuyerSurveyPhoto()

    await handler.start_of_step(_make_callback(bot, data="confirm_seller_survey", message_id=1), state)
    prompt_msg = session.last_message()
    assert prompt_msg is not None and prompt_msg.message_id is not None

    # NEG: current with empty state
    session.clear()
    await handler.get_answer(_make_callback(bot, data="current", message_id=prompt_msg.message_id), state)
    alerts = [c for c in session.calls if c.method_name == "answerCallbackQuery"]
    assert len(alerts) == 1
    assert alerts[0].show_alert is True
    assert await state.get_state() == StateSellerSurvey.photo.state

    # POS: current with photo in state
    existing_photo = tmp_path / "existing_survey.jpg"
    existing_photo.write_bytes(b"fake-jpg")
    await state.update_data(seller_survey_photo=str(existing_photo))

    session.clear()
    await handler.start_of_step(_make_callback(bot, data="confirm_seller_survey", message_id=2), state)
    prompt_with_photo = session.last_message()
    assert prompt_with_photo is not None and prompt_with_photo.message_id is not None
    assert "current" in [b.callback_data for b in prompt_with_photo.flat_buttons()]

    session.clear()
    await handler.get_answer(_make_callback(bot, data="current", message_id=prompt_with_photo.message_id), state)
    assert [c for c in session.calls if c.method_name == "answerCallbackQuery"] == []
    assert await state.get_state() == StateSellerSurvey.name_product.state


@pytest.mark.asyncio
async def test_buyer_survey_message_photo_proceeds_and_text_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """POS/NEG: text message rejected; valid photo saved and advances to NameProduct."""
    bot, session, state = _make_bot_and_state()
    download_mock = AsyncMock()
    monkeypatch.setattr(bot, "download", download_mock)

    handler = BuyerSurveyPhoto()
    await state.set_state(StateSellerSurvey.photo)

    # NEG: text message
    await handler.get_answer(_make_message(bot, message_id=60, text="not a photo"), state)
    data = await state.get_data()
    assert data["number_of_attempts"] == 1
    assert await state.get_state() == StateSellerSurvey.photo.state

    # POS: photo message
    await handler.get_answer(_make_message(bot, message_id=61, with_photo=True), state)
    data = await state.get_data()
    assert data["number_of_attempts"] == 2
    assert data["seller_survey_photo"] == "img/photo_file_123.jpg"
    download_mock.assert_awaited_once_with("photo_file_123", "img/photo_file_123.jpg")
    assert await state.get_state() == StateSellerSurvey.name_product.state
