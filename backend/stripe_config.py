"""Private, per-installation Stripe settings for the combined image."""
import json
import os
import sys
from getpass import getpass
from pathlib import Path
from tempfile import NamedTemporaryFile

CONFIG = Path("/data/.stripe.json")


def credentials(key, webhook):
    if not isinstance(key, str) or not key.startswith(("sk_test_", "sk_live_", "rk_test_", "rk_live_")):
        raise ValueError("Expected a Stripe test or live secret or restricted key.")
    if not isinstance(webhook, str) or not webhook.startswith("whsec_"):
        raise ValueError("Expected the endpoint signing secret starting with whsec_.")
    if any(c.isspace() for c in key + webhook) or not key[8:] or not webhook[6:]:
        raise ValueError("Incomplete Stripe credentials or unexpected whitespace.")
    return {"STRIPE_SECRET_KEY": key, "STRIPE_WEBHOOK_SECRET": webhook,
            "STRIPE_MODE": "live" if key[3:7] == "live" else "test"}


def save(values):
    # Write both fields together. A failed update leaves the previous pair intact.
    with NamedTemporaryFile(dir=CONFIG.parent, mode="w", delete=False) as temp:
        path = Path(temp.name)
        try:
            json.dump(values, temp)
            temp.flush()
            os.fsync(temp.fileno())
            os.replace(path, CONFIG)
        finally:
            path.unlink(missing_ok=True)


def load():
    if CONFIG.exists():
        data = json.loads(CONFIG.read_text())
        os.environ.update(credentials(data["STRIPE_SECRET_KEY"], data["STRIPE_WEBHOOK_SECRET"]))
    elif os.environ.get("STRIPE_SECRET_KEY"):
        # Keep older .env installations working until the administrator imports them.
        key = os.environ["STRIPE_SECRET_KEY"]
        if key.startswith(("sk_live_", "rk_live_")):
            os.environ["STRIPE_MODE"] = "live"


def main(action):
    if action == "configure":
        if not sys.stdin.isatty():
            raise SystemExit("Use an interactive terminal to enter Stripe credentials.")
        key = getpass("Stripe secret key: ").strip()
        webhook = getpass("Webhook signing secret: ").strip()
        save(credentials(key, webhook))
    elif action == "import-env":
        if CONFIG.exists():
            raise SystemExit("Stripe is already configured. Use configure to replace saved credentials.")
        save(credentials(os.getenv("STRIPE_SECRET_KEY"), os.getenv("STRIPE_WEBHOOK_SECRET")))
    elif action == "status":
        load()
        if not os.getenv("STRIPE_SECRET_KEY"):
            print("Stripe is disabled.")
        else:
            source = "appdata" if CONFIG.exists() else "environment"
            print(f"Stripe credentials present ({source}).")
        return
    elif action == "clear":
        CONFIG.unlink(missing_ok=True)
        print("Saved Stripe credentials cleared. Remove any legacy Stripe keys from .env.")
        return
    else:
        raise SystemExit("Usage: stripe configure | import-env | status | clear")
    print("Stripe credentials saved in appdata. Restart wildhound to apply.")


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) == 2 else "")
    except ValueError as error:
        raise SystemExit(str(error)) from None
