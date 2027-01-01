"""Catch drift between the Pydantic API models and frontend TypeScript interfaces."""
import re
import os
from pathlib import Path

from models.bookings import Event
from models.core import Dog, DogIn, Profile, ProfileUpdate
from models.payments import PaymentStatus


FRONTEND_TYPES = Path(os.environ.get(
    "WH_FRONTEND_TYPES_PATH",
    str(Path(__file__).resolve().parents[4] / "frontend" / "src" / "lib" / "types.ts"),
))


def _typescript_fields(source: str, interface: str) -> set[str]:
    match = re.search(
        rf"export interface {re.escape(interface)}(?: extends (\w+))?\s*\{{(.*?)^\}}",
        source,
        re.MULTILINE | re.DOTALL,
    )
    assert match, f"TypeScript interface {interface} is missing"
    fields = set(re.findall(r"^\s*([A-Za-z_$][\w$]*)\??\s*:", match.group(2), re.MULTILINE))
    if match.group(1):
        fields |= _typescript_fields(source, match.group(1))
    return fields


def test_frontend_api_interfaces_match_backend_models():
    source = FRONTEND_TYPES.read_text()
    contracts = [
        (Profile, "Profile", {"photo_path"}, {"has_photo"}),
        (ProfileUpdate, "ProfileUpdate", set(), set()),
        (DogIn, "DogIn", set(), set()),
        (Dog, "Dog", set(), set()),
        (PaymentStatus, "PaymentStatus", set(), set()),
        (Event, "WhcEvent", set(), set()),
    ]

    for model, interface, excluded, added in contracts:
        backend_fields = (set(model.model_fields) - excluded) | added
        frontend_fields = _typescript_fields(source, interface)
        assert frontend_fields == backend_fields, (
            f"{interface} differs from {model.__name__}: "
            f"missing in TypeScript={sorted(backend_fields - frontend_fields)}, "
            f"missing in backend={sorted(frontend_fields - backend_fields)}"
        )
