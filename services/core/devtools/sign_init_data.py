import argparse
import hashlib
import hmac
import json
import os
import time
from urllib.parse import urlencode


def build_init_data(
    user_id: int,
    bot_token: str,
    expired: bool = False,
    bad_sig: bool = False,
    first_name: str = "Test",
    username: str = "test_user",
) -> str:
    auth_date = int(time.time()) - (90000 if expired else 0)
    user_json = json.dumps(
        {"id": user_id, "first_name": first_name, "username": username},
        separators=(",", ":"),
    )
    fields = {
        "auth_date": str(auth_date),
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": user_json,
    }
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    sig = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    if bad_sig:
        sig = "0" * 64
    fields["hash"] = sig
    return urlencode(fields)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sign Telegram WebApp initData for tests")
    parser.add_argument("--user-id", type=int, required=True)
    parser.add_argument("--bot-token", type=str, default=os.getenv("BOT_TOKEN", "test-bot-token"))
    parser.add_argument("--expired", action="store_true")
    parser.add_argument("--bad-sig", action="store_true")
    args = parser.parse_args()
    print(
        build_init_data(
            user_id=args.user_id,
            bot_token=args.bot_token,
            expired=args.expired,
            bad_sig=args.bad_sig,
        )
    )


if __name__ == "__main__":
    main()
