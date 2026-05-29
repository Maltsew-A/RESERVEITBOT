from dataclasses import dataclass


POLICY_URL = "https://example.com/privacy/politika_obrabotki_personalnyh_dannyh_tg_bot_restoran.pdf"
POLICY_VERSION = "1.0 от 21.03.2026"


@dataclass
class Config:
    token: str
    admin_id: int


def load_config(path: str = "token.txt") -> Config:
    with open(path, "r", encoding="utf-8") as f:
        data = f.read().splitlines()

    token = data[0].split("=")[1]
    admin_id = int(data[1].split("=")[1])

    return Config(token=token, admin_id=admin_id)