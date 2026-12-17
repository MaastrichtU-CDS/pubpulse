"""Send the weekly digest as a Brevo email campaign to the subscriber list.

Why a campaign and not SMTP: Brevo manages the list (sign-up form with double opt-in, unsubscribe link in every
mail, bounces) so no backend of our own is needed. Needs: BREVO_API_KEY (Settings → SMTP & API → API keys) and a
contact list (created automatically on first run, id stored in data/brevo_list.json)."""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import requests

from .sync import DATA_DIR, OUT_DIR, load_config

log = logging.getLogger(__name__)
API = "https://api.brevo.com/v3"
LIST_STATE = DATA_DIR / "brevo_list.json"
LIST_NAME = "pubpulse weekly"
MONTHLY_LIST_NAME = "pubpulse monthly"


class Brevo:
    def __init__(self, api_key: str):
        self.s = requests.Session()
        self.s.headers.update({"api-key": api_key, "accept": "application/json", "content-type": "application/json"})

    def _req(self, method: str, path: str, **kw) -> dict:
        r = self.s.request(method, f"{API}{path}", timeout=60, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"Brevo {method} {path}: {r.status_code} {r.text[:300]}")
        return r.json() if r.text else {}

    def account(self) -> dict:
        return self._req("GET", "/account")

    def find_list(self, name: str) -> dict | None:
        offset = 0
        while True:
            data = self._req("GET", "/contacts/lists", params={"limit": 50, "offset": offset})
            for lst in data.get("lists", []):
                if lst["name"].lower() == name.lower():
                    return lst
            offset += 50
            if offset >= data.get("count", 0):
                return None

    def create_list(self, name: str) -> dict:
        folders = self._req("GET", "/contacts/folders", params={"limit": 1}).get("folders") or []
        folder_id = folders[0]["id"] if folders else self._req("POST", "/contacts/folders", json={"name": "pubpulse"})["id"]
        return self._req("POST", "/contacts/lists", json={"name": name, "folderId": folder_id})

    def list_info(self, list_id: int) -> dict:
        return self._req("GET", f"/contacts/lists/{list_id}")

    def send_campaign(self, list_id: int, subject: str, html: str, sender_email: str, sender_name: str, reply_to: str | None = None) -> dict:
        name = f"pubpulse {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}"
        body = {
            "name": name, "subject": subject, "type": "classic",
            "sender": {"name": sender_name, "email": sender_email},
            "replyTo": reply_to or sender_email,
            "htmlContent": html,
            "recipients": {"listIds": [list_id]},
        }
        camp = self._req("POST", "/emailCampaigns", json=body)
        self._req("POST", f"/emailCampaigns/{camp['id']}/sendNow")
        return camp


def api_key() -> str | None:
    return os.environ.get("BREVO_API_KEY") or None


def ensure_list(client: Brevo, name: str = LIST_NAME) -> int:
    if LIST_STATE.exists():
        state = json.loads(LIST_STATE.read_text(encoding="utf-8"))
        if state.get("id"):
            return int(state["id"])
    lst = client.find_list(name) or client.create_list(name)
    LIST_STATE.parent.mkdir(exist_ok=True)
    LIST_STATE.write_text(json.dumps({"id": lst["id"], "name": name}), encoding="utf-8")
    log.info("Brevo list '%s' id %s", name, lst["id"])
    return int(lst["id"])


def campaign_html(html: str) -> str:
    """Brevo requires an unsubscribe link in campaigns: replace our placeholder with Brevo's tag."""
    return html.replace("{{UNSUBSCRIBE_URL}}", "{{ unsubscribe }}")


def run_monthly(client: Brevo, dg: dict, today: str | None = None) -> int:
    """Send the monthly issue (out/monthly.html, built by `build`) on the first Monday of the month only, once:
    as a campaign to the monthly list (not created here: it is the one subscribers choose in the Brevo sign-up form),
    and without unsubscribe link to the fixed addresses in MONTHLY_TO (a secretariat that forwards it within the
    team). The two do not depend on each other: the fixed addresses get it while the list is empty."""
    from .build import DIGESTS_DIR, archive_digest
    from .mailer import fixed_addresses, send_copy
    info = json.loads((OUT_DIR / "monthly.json").read_text(encoding="utf-8"))
    today = today or datetime.now(timezone.utc).date().isoformat()
    if info["day"] != today:
        log.info("monthly issue is due on %s, not today: nothing sent", info["day"])
        return 0
    if (DIGESTS_DIR / "monthly" / f"{today}.html").exists():
        log.info("monthly issue of %s was already sent", today)
        return 0
    if not info["count"]:
        log.info("monthly issue of %s has no papers: nothing sent", today)
        return 0
    html = (OUT_DIR / "monthly.html").read_text(encoding="utf-8")
    subject = (OUT_DIR / "monthly_subject.txt").read_text(encoding="utf-8").strip()
    text = (OUT_DIR / "monthly.txt").read_text(encoding="utf-8") if (OUT_DIR / "monthly.txt").exists() else ""
    sent = False
    try:
        sent = send_copy(fixed_addresses(os.environ.get("MONTHLY_TO")), subject, html, text, dg) > 0
    except (Exception, SystemExit) as exc:  # the campaign below still goes out
        log.error("monthly copy to the fixed addresses failed: %s", exc)
    try:
        lst = client.find_list(dg.get("brevo_monthly_list_name") or MONTHLY_LIST_NAME)
        n = int((client.list_info(lst["id"]).get("uniqueSubscribers") or 0)) if lst else 0
        if n:
            camp = client.send_campaign(lst["id"], subject, campaign_html(html), sender(dg), dg.get("from_name") or "pubpulse", reply_to=dg.get("reply_to"))
            log.info("Brevo monthly campaign %s sent to list %s (%d subscribers)", camp.get("id"), lst["id"], n)
            sent = True
        else:
            log.info("no monthly subscribers%s: no campaign", "" if lst else " (no Brevo list '%s' yet)" % (dg.get("brevo_monthly_list_name") or MONTHLY_LIST_NAME))
    finally:
        if sent:  # also when the campaign failed after the copy went out: the issue is not sent twice
            archive_digest(html, today, DIGESTS_DIR / "monthly", ids=info["ids"])
    return 0


def sender(dg: dict) -> str:
    sender_email = os.environ.get("SMTP_FROM") or os.environ.get("BREVO_SENDER") or dg.get("sender_email")
    if not sender_email:
        raise SystemExit("no sender address: set SMTP_FROM (a sender verified in Brevo)")
    return sender_email


def run(monthly: bool = False) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    key = api_key()
    if not key:
        log.warning("BREVO_API_KEY not set: campaign skipped")
        return 0
    cfg = load_config()
    dg = cfg.get("digest") or {}
    client = Brevo(key)
    if monthly:
        return run_monthly(client, dg)
    list_id = ensure_list(client, dg.get("brevo_list_name") or LIST_NAME)
    info = client.list_info(list_id)
    n = int(info.get("uniqueSubscribers") or 0)
    if n == 0:
        log.info("Brevo list %s has no subscribers yet: nothing sent", list_id)
        return 0
    subject = (OUT_DIR / "subject.txt").read_text(encoding="utf-8").strip()
    html = campaign_html((OUT_DIR / "digest.html").read_text(encoding="utf-8"))
    camp = client.send_campaign(list_id, subject, html, sender(dg), dg.get("from_name") or "pubpulse", reply_to=dg.get("reply_to"))
    log.info("Brevo campaign %s sent to list %s (%d subscribers)", camp.get("id"), list_id, n)
    (OUT_DIR / "sent.txt").write_text(f"campaign {camp.get('id')} to {n} subscribers\n", encoding="utf-8")
    from .build import archive_digest
    ids_path = OUT_DIR / "digest_ids.json"
    archive_digest((OUT_DIR / "digest.html").read_text(encoding="utf-8"), datetime.now(timezone.utc).date().isoformat(),
                   ids=json.loads(ids_path.read_text(encoding="utf-8")) if ids_path.exists() else None)
    return 0
