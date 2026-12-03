from pydantic import BaseModel, Field


class TelegramWebAppRequest(BaseModel):
    init_data: str = Field(min_length=1)


class AuthUserSummary(BaseModel):
    user_id: int
    name: str | None = None
    city: str | None = None
    role: str
    rights: str
    onboarding_required: bool


class TelegramWebAppResponse(BaseModel):
    user: AuthUserSummary
    onboarding_required: bool


class BotLoginResponse(BaseModel):
    request_id: str
    deep_link: str
    expires_in: int = 300


class BotLoginStatusResponse(BaseModel):
    status: str


class BotLoginConfirmRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)


class BotLoginConfirmResponse(BaseModel):
    status: str
    request_id: str


class LogoutResponse(BaseModel):
    status: str = "ok"
