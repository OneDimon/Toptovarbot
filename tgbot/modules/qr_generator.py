"""Генерация QR-кода для верификации продавца.

QR содержит deep link: t.me/BOT_USERNAME?start=verify_TOKEN
Возвращает BytesIO с PNG-изображением QR-кода.
"""
import io
from typing import Optional

try:
    import qrcode
    QR_AVAILABLE = True
except ImportError:
    QR_AVAILABLE = False


def generate_verification_qr(bot_username: str, token: str) -> Optional[bytes]:
    """Генерирует PNG QR-код с deep link для верификации.
    
    Args:
        bot_username: имя бота без @ (например 'OptTovarBot')
        token: UUID-токен из location.qr_token
    
    Returns:
        bytes: PNG-изображение QR-кода или None если qrcode не установлен
    """
    if not QR_AVAILABLE:
        return None

    deep_link = f"https://t.me/{bot_username}?start=verify_{token}"

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(deep_link)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.read()


def get_verification_deep_link(bot_username: str, token: str) -> str:
    """Возвращает текстовую ссылку (если qrcode недоступен)."""
    return f"https://t.me/{bot_username}?start=verify_{token}"
