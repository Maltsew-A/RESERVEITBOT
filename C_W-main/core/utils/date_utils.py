from __future__ import annotations

from datetime import date, datetime
from typing import Union


_MONTHS_RU_GENITIVE = {
    1: "января",
    2: "февраля",
    3: "марта",
    4: "апреля",
    5: "мая",
    6: "июня",
    7: "июля",
    8: "августа",
    9: "сентября",
    10: "октября",
    11: "ноября",
    12: "декабря",
}


DateLike = Union[str, date, datetime]


def format_date_ru(value: DateLike) -> str:
    """Format date to: '<day> <month name>' in Russian (genitive), e.g. '20 декабря'.

    Input:
      - ISO string 'YYYY-MM-DD'
      - date
      - datetime
    """
    if isinstance(value, str):
        d = datetime.strptime(value, "%Y-%m-%d").date()
    elif isinstance(value, datetime):
        d = value.date()
    elif isinstance(value, date):
        d = value
    else:
        raise TypeError(f"Unsupported type for date formatting: {type(value)!r}")

    return f"{d.day} {_MONTHS_RU_GENITIVE[d.month]}"
