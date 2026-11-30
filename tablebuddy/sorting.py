"""Display-only sorting; never modify the underlying cell values."""
import re
from decimal import Decimal, InvalidOperation

NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?', re.ASCII)


def sort_key(value):
    if not isinstance(value, bool):
        text = str(value).strip()
        if NUMBER.fullmatch(text):
            try:
                number = Decimal(text)
                if number.is_finite():
                    return (0, number)
            except (InvalidOperation, ValueError):
                pass
    return (1, str(value).casefold())


def sort_rows(rows, column, descending=False):
    present = [r for r in rows if r[column] is not None and r[column] != '']
    missing = [r for r in rows if r[column] is None or r[column] == '']
    return sorted(present, key=lambda r: sort_key(r[column]), reverse=descending) + missing
