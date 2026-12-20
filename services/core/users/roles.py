from collections.abc import Callable

from psycopg import Connection

from core.errors import CoreError
from core.seller import repository as seller_repository
from core.seller.operations import validate_contact_value
from core.seller.schemas import ContactResponse, LocationResponse
from core.users.operations import get_user_profile
from core.users.schemas import (
    AllowedRole,
    BuyerRoleSettings,
    LoaderLocation,
    LoaderLocationUpdate,
    LoaderRoleSettings,
    RoleReadiness,
    RoleSettingsResponse,
    SellerRoleSettings,
    UserProfileResponse,
    is_valid_city,
)


_MARKET_COORDINATES = {
    "садовод": "sector",
    "р-к садовод": "sector",
    "рынок садовод": "sector",
    "тяк москва": "building",
    "южные ворота": "building",
    "р-к южные ворота": "building",
    "рынок южные ворота": "building",
}
_PLACEHOLDERS = {"не указан", "не указана", "не указано", "не заполнено", "нет данных"}


def _filled(value: str | None) -> bool:
    value = (value or "").strip()
    return any(char.isalnum() for char in value) and value.casefold() not in _PLACEHOLDERS


def _account_missing(profile: UserProfileResponse) -> list[str]:
    fields = {"offerta": profile.offerta, "tfone": _filled(profile.tfone)}
    return [field for field, complete in fields.items() if not complete]


def _buyer_settings(_: Connection, profile: UserProfileResponse) -> BuyerRoleSettings:
    missing = _account_missing(profile)
    if not is_valid_city(profile.city):
        missing.append("city")
    return BuyerRoleSettings(ready=not missing, missing=missing, city=profile.city)


def _seller_location_missing(location: LocationResponse | None) -> list[str]:
    if location is None:
        return ["name_of_place", "address", "location_photo"]

    missing: list[str] = []
    name = " ".join((location.name_of_place or "").casefold().split())
    if not _filled(name):
        missing.append("name_of_place")

    address = " ".join((location.address or "").casefold().split())
    market_field = _MARKET_COORDINATES.get(name)
    if _filled(address) and address != name and address not in _MARKET_COORDINATES:
        pass
    elif market_field is None:
        missing.append("address")
    else:
        if not _filled(getattr(location, market_field)):
            missing.append(market_field)
        if not (_filled(location.line) or _filled(location.place)):
            missing.append("line")

    if location.photo_media_id is None and not _filled(location.photo):
        missing.append("location_photo")
    return missing


def _valid_contact(contact: ContactResponse) -> bool:
    try:
        validate_contact_value(contact.contacts_type, contact.contacts)
    except CoreError:
        return False
    return True


def _seller_settings(conn: Connection, profile: UserProfileResponse) -> SellerRoleSettings:
    location_row = seller_repository.get_location(conn, profile.user_id)
    location = LocationResponse(**location_row) if location_row else None
    contacts = [ContactResponse(**row) for row in seller_repository.list_contacts(conn, profile.user_id)]
    missing = [*_account_missing(profile), *_seller_location_missing(location)]
    if not _filled(profile.organization):
        missing.append("organization")
    if not any(_valid_contact(contact) for contact in contacts):
        missing.append("contacts")
    return SellerRoleSettings(
        ready=not missing,
        missing=missing,
        organization=profile.organization,
        location=location,
        contacts=contacts,
    )


def _loader_location_missing(location: LoaderLocation | None) -> list[str]:
    if location is None:
        return ["name_of_place", "address"]

    missing: list[str] = []
    name = " ".join((location.name_of_place or "").casefold().split())
    if not _filled(name):
        missing.append("name_of_place")

    market_field = _MARKET_COORDINATES.get(name)
    if market_field is None:
        if not _filled(location.address):
            missing.append("address")
        return missing

    if not _filled(getattr(location, market_field)):
        missing.append(market_field)
    if not _filled(location.floar):
        missing.append("floar")
    if not location.lines or not all(
        line.strip().isascii() and line.strip().isdigit() for line in location.lines
    ):
        missing.append("lines")
    return missing


def _loader_settings(conn: Connection, profile: UserProfileResponse) -> LoaderRoleSettings:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT l.name_of_place, l.sector, l.building, l.floar, l.address,
                   ARRAY(SELECT COALESCE(line, '') FROM location_loader_lines
                         WHERE location_loader_id = l.id ORDER BY id) AS lines
            FROM location_loader l
            WHERE l.user_id = %s
            ORDER BY l.id DESC LIMIT 1
            """,
            (profile.user_id,),
        )
        row = cur.fetchone()

    location = LoaderLocation(**row) if row else None
    missing = [*_account_missing(profile), *_loader_location_missing(location)]
    return LoaderRoleSettings(ready=not missing, missing=missing, location=location)


def get_role_settings(conn: Connection, user_id: int) -> RoleSettingsResponse:
    profile = get_user_profile(conn, user_id)
    return RoleSettingsResponse(
        buyer=_buyer_settings(conn, profile),
        seller=_seller_settings(conn, profile),
        loader=_loader_settings(conn, profile),
    )


_READ_ROLE: dict[AllowedRole, Callable[[Connection, UserProfileResponse], RoleReadiness]] = {
    "buyer": _buyer_settings,
    "seller": _seller_settings,
    "loader": _loader_settings,
}


def require_ready_role(conn: Connection, user_id: int, role: AllowedRole) -> None:
    reader = _READ_ROLE.get(role)
    if reader is None:
        raise CoreError("invalid_role", "Неизвестная роль", status_code=422)
    settings = reader(conn, get_user_profile(conn, user_id))
    if not settings.ready:
        raise CoreError(
            "role_incomplete",
            "Заполните обязательные настройки роли",
            status_code=403,
            details={"role": role, "missing": settings.missing},
        )


def update_loader_settings(
    conn: Connection, user_id: int, payload: LoaderLocationUpdate
) -> RoleSettingsResponse:
    location = payload.model_dump(exclude={"lines"})
    fields = {field: (value or "").strip() or None for field, value in location.items()}
    lines = dict.fromkeys(line.lstrip("0") or "0" for line in payload.lines)
    with conn.cursor() as cur:
        # The bot takes the same user-row lock, including the first save of a profile.
        cur.execute("SELECT user_id FROM users WHERE user_id = %s FOR NO KEY UPDATE", (user_id,))
        if cur.fetchone() is None:
            raise CoreError("not_found", "Пользователь не найден", status_code=404)
        cur.execute(
            """
            SELECT id FROM location_loader WHERE user_id = %s ORDER BY id DESC LIMIT 1
            """,
            (user_id,),
        )
        row = cur.fetchone()
        if row is None:
            cur.execute(
                """
                INSERT INTO location_loader (user_id, name_of_place, sector, building, floar, address)
                VALUES (%(user_id)s, %(name_of_place)s, %(sector)s, %(building)s, %(floar)s, %(address)s)
                RETURNING id
                """,
                {"user_id": user_id, **fields},
            )
            row = cur.fetchone()
        else:
            cur.execute(
                """
                UPDATE location_loader SET name_of_place = %(name_of_place)s, sector = %(sector)s,
                    building = %(building)s, floar = %(floar)s, address = %(address)s
                WHERE id = %(id)s
                """,
                {"id": row["id"], **fields},
            )
        assert row is not None
        location_id = row["id"]
        cur.execute("DELETE FROM location_loader_lines WHERE location_loader_id = %s", (location_id,))
        if lines:
            cur.executemany(
                "INSERT INTO location_loader_lines (location_loader_id, line) VALUES (%s, %s)",
                [(location_id, line) for line in lines],
            )
    return get_role_settings(conn, user_id)
