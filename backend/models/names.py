"""Small normalization helpers for member-provided names."""
import re


_NAME_INITIAL = re.compile(r"(^|[\s'’\-])([^\W\d_])", re.UNICODE)


def capitalize_name(value: str) -> str:
    """Capitalize name initials while preserving the rest of each name as entered."""
    return _NAME_INITIAL.sub(lambda match: match.group(1) + match.group(2).upper(), value.strip())
