"""Test helper: create/reuse Clerk dev test users and print nothing secret.
Usage: python /app/backend/tests/clerk_helper.py <email> [role] -> writes token to /tmp/tok_<name>, ticket to /tmp/clerk_ticket_<name>."""
import json, os, sys, urllib.request, urllib.parse
sys.path.insert(0, "/app/backend")
from pymongo import MongoClient


def _secret(name="CLERK_SECRET_KEY"):
    if os.environ.get(name):
        return os.environ[name]
    for line in open("/app/backend/.env"):
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("no key")


SK = _secret()


def bapi(path, body=None, method="POST"):
    req = urllib.request.Request("https://api.clerk.com/v1" + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Authorization": "Bearer " + SK, "Content-Type": "application/json", "User-Agent": "emergent-test"})
    return json.load(urllib.request.urlopen(req))


email, role, name = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "member"), sys.argv[3]
found = bapi("/users?" + urllib.parse.urlencode({"email_address": email}), method="GET")
user = found[0] if found else bapi("/users", {"email_address": [email], "password": "Test-pass-12345!", "skip_password_checks": True, "first_name": name.capitalize()})
session = bapi("/sessions", {"user_id": user["id"]})
tok = bapi(f"/sessions/{session['id']}/tokens", {"expires_in_seconds": 3600})["jwt"]
open(f"/tmp/tok_{name}", "w").write(tok)
ticket = bapi("/sign_in_tokens", {"user_id": user["id"], "expires_in_seconds": 600})["token"]
open(f"/tmp/clerk_ticket_{name}", "w").write(ticket)
# ensure the role (admin test user) — after first /api/me call creates the doc
env = {}
for line in open("/app/backend/.env"):
    if "=" in line:
        k, v = line.strip().split("=", 1); env[k] = v.strip('"')
c = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
urllib.request.urlopen(urllib.request.Request("http://localhost:8001/api/me", headers={"Authorization": "Bearer " + tok}))
c.users.update_one({"user_id": user["id"]}, {"$set": {"role": role, "env": "preview"}})
print("user_id", user["id"])
