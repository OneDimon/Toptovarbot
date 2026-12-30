from tests.bot_e2e.driver import _bootstrap_env

_bootstrap_env()

from handlers.buyer.sellers_survey.confirm import queued_survey_message  # noqa: E402


def test_queued_survey_ack_shows_moscow_time():
    message = queued_survey_message({'status': 'queued', 'scheduled_at': '2026-12-24T03:00:00Z'})
    assert '24.12.2026 в 06:00 МСК' in message


def test_active_survey_ack_does_not_claim_queue():
    message = queued_survey_message({'status': 'active', 'scheduled_at': None})
    assert 'отправлен' in message
    assert 'очеред' not in message


def test_queued_survey_without_valid_time_does_not_invent_schedule():
    for scheduled_at in (None, 'invalid', '2026-12-24T03:00:00'):
        message = queued_survey_message({'status': 'queued', 'scheduled_at': scheduled_at})
        assert 'Время рассылки появится' in message
