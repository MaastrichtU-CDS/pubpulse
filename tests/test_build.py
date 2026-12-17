import xml.etree.ElementTree as ET
from html import escape

from pubpulse.build import build_digest, build_feed

CFG = {"group_name": "CDS", "site_url": "https://example.org/pubpulse/", "digest": {"subject_prefix": "pubpulse", "teams_max_items": 2}}


def _pubs(n_new):
    works = [
        {"id": f"W{i}", "openalex_url": f"https://openalex.org/W{i}", "doi": f"https://doi.org/10.1/{i}", "title": f"Paper {i} <b>",
         "publication_date": f"2026-10-{10 + i:02d}", "year": 2026, "type": "article", "journal": "J", "landing_url": None,
         "is_oa": False, "oa_url": None, "authors": ["A"], "author_count": 1, "group_members": ["p1"], "verified": i % 2 == 0, "counted": i < 4,
         "affiliation_status": {"p1": "verified" if i % 2 == 0 else "unknown"}, "member_affiliations": {"p1": []}, "cited_by_count": 0, "abstract": None, "first_seen": "2026-10-21"}
        for i in range(5)
    ]
    return {"generated": "2026-10-21T06:00:00+00:00", "people": [{"slug": "p1", "name": "Person One"}], "works": works,
            "last_run": {"date": "2026-10-21", "baseline": False, "new_ids": [f"W{i}" for i in range(n_new)], "needs_review": ["p2"], "errors": []}}


def test_feed_is_valid_atom():
    xml = build_feed(_pubs(2), CFG, max_items=3)
    root = ET.fromstring(xml)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    assert len(root.findall("a:entry", ns)) == 3
    assert "Paper" in root.find("a:entry/a:title", ns).text


def test_digest_zero_one_many():
    d0 = build_digest(_pubs(0), CFG)
    assert d0["new_count"] == 0 and "0 new publications" in d0["subject"] and "Nothing new since the last newsletter" in d0["html"]
    d1 = build_digest(_pubs(1), CFG)
    assert "1 new publication ·" in d1["subject"] and "published 10 October 2026" in d1["html"] and "Paper 0 &lt;b&gt;" in d1["html"]
    d5 = build_digest(_pubs(5), CFG)
    # team-window rule: the uncounted W4 is not listed, only mentioned in one note
    assert d5["new_count"] == 4 and "Person One (4)" in d5["html"] and "Paper 4" not in d5["html"]
    pubs = _pubs(2)
    pubs["works"][0]["type"] = "dataset"  # data deposits stay on the website only
    assert build_digest(pubs, CFG)["new_count"] == 1
    assert "1 staff profile" in d5["text"] and "#coverage-notes" in d5["html"]  # needs_review as a count, no name list
    card = d5["teams"]["attachments"][0]["content"]
    assert card["type"] == "AdaptiveCard" and any("and 2 more" in b.get("text", "") for b in card["body"])


def test_digest_baseline_sends_nothing():
    pubs = _pubs(5)
    pubs["last_run"]["baseline"] = True
    assert build_digest(pubs, CFG)["new_count"] == 0


def test_site_build_uses_current_mailing_list_settings(tmp_path, monkeypatch):
    import json
    from pubpulse import build

    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("<!doctype html><title>pubpulse</title>")
    assets = site / "assets"
    assets.mkdir()
    (assets / "pubpulse.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    data = tmp_path / "data"
    data.mkdir()
    pubs = _pubs(0)
    pubs["list"] = {"subscribe_url": "https://example.org/old-list"}
    monkeypatch.setattr(build, "SITE_DIR", site)
    monkeypatch.setattr(build, "DATA_DIR", data)
    monkeypatch.setattr(build, "DIST_DIR", tmp_path / "dist")
    monkeypatch.setattr(build, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(build, "load_publications", lambda: pubs)

    # A config-only change must work without fetching publications again.
    for digest in [
        {"subscribe_endpoint": "", "subscribe_form_url": "https://example.org/join", "list_name": "CDS digest"},
        {},
    ]:
        monkeypatch.setattr(build, "load_config", lambda: {**CFG, "digest": digest})
        build.run()
        result = json.loads((build.DIST_DIR / "data" / "publications.json").read_text())
        assert result["list"] == {key: digest.get(key, "") for key in ("subscribe_endpoint", "subscribe_form_url", "subscribe_form_url_monthly", "list_name")}
        assert result["works"] == pubs["works"]
        assert (build.DIST_DIR / "assets" / "pubpulse.svg").exists()
    assert pubs["list"]["subscribe_url"] == "https://example.org/old-list"


def test_new_works_includes_pending_from_earlier_runs():
    from pubpulse.build import new_works
    pubs = _pubs(1)
    assert [w["id"] for w in new_works(pubs)] == ["W0"]
    assert sorted(w["id"] for w in new_works(pubs, ["W3", "W4", "W999"])) == ["W0", "W3", "W4"]


def test_site_build_cache_busts_assets(tmp_path, monkeypatch):
    import json
    import shutil
    from pubpulse import build
    site = tmp_path / "site"; shutil.copytree(build.SITE_DIR, site)
    data = tmp_path / "data"; data.mkdir()
    (data / "publications.json").write_text(json.dumps({"works": [], "people": [], "last_run": None}))
    monkeypatch.setattr(build, "SITE_DIR", site); monkeypatch.setattr(build, "DATA_DIR", data)
    monkeypatch.setattr(build, "DIST_DIR", tmp_path / "dist"); monkeypatch.setattr(build, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(build, "load_publications", lambda: {"works": [], "people": [], "last_run": None})
    monkeypatch.setattr(build, "load_config", lambda: CFG)
    build.run()
    html = (build.DIST_DIR / "index.html").read_text()
    assert 'src="app.js?v=' in html and 'href="style.css?v=' in html


def test_digest_separates_news_from_backfill():
    from pubpulse.build import build_digest, split_recent
    pubs = _pubs(5)
    for i, w in enumerate(pubs["works"]):
        w["publication_date"] = "2026-10-20" if i < 2 else "2025-03-12"
    recent, older = split_recent(pubs["works"], 120, "2026-10-21")
    assert [w["id"] for w in recent] == ["W0", "W1"] and len(older) == 3
    d = build_digest(pubs, {**CFG, "digest": {"recent_days": 120}})
    assert d["new_count"] == 2 and "2 new publications" in d["subject"]
    # older papers that only now got linked are not news: not listed, not even counted
    assert "older" not in d["html"] and not any(escape(w["title"]) in d["html"] or w["title"] in d["text"] for w in older)
    assert all(escape(w["title"]) in d["html"] for w in recent)


def test_digest_lists_last_week_first_then_earlier_papers_in_their_own_section():
    from pubpulse.build import build_digest
    pubs = _pubs(4)
    for w, day in zip(pubs["works"], ["2026-10-01", "2026-10-18", "2026-08-01", "2026-10-15"]):
        w["publication_date"] = day
    d = build_digest(pubs, {**CFG, "digest": {"recent_days": 30}})
    assert d["new_count"] == 3  # W2 (August) is older than 30 days: left out
    html_body = d["html"]
    week, earlier = html_body.index("Published last week"), html_body.index("Published earlier, only now listed")
    assert week < html_body.index("Paper 1", week) < html_body.index("Paper 3", week) < earlier < html_body.index("Paper 0", week)
    assert "Paper 2" not in html_body and "2 published last week, 1 published earlier" in html_body
    assert d["text"].index("PUBLISHED LAST WEEK") < d["text"].index("PUBLISHED EARLIER") < d["text"].index("Paper 0")
    titles = [b["text"] for b in d["teams"]["attachments"][0]["content"]["body"]]
    assert titles.index("Published last week") < titles.index("Published earlier, only now listed")


def test_digest_lists_papers_with_another_institution_in_their_own_section():
    from pubpulse.build import build_digest
    pubs = _pubs(3)
    for w in pubs["works"][:3]:
        w["publication_date"] = "2026-10-18"
    pubs["works"][0].update(counted=False, listed_elsewhere=True, affiliation_status={"p1": "mismatch"},
                            member_affiliations={"p1": ["Other Institute", "Dept X, Other Institute"]})
    d = build_digest(pubs, {**CFG, "digest": {"recent_days": 30}})
    body = d["html"]
    week, other = body.index("Published last week"), body.index("Also by team members, led by another group")
    assert week < body.index("Paper 1", week) < body.index("Paper 2", week) < other < body.index("Paper 0", week)
    assert "Person One (Other Institute)" in body and "Person One (Other Institute)" in d["text"]
    assert "2 published last week, 1 led by another group" in body and d["new_count"] == 3
    assert "Paper 0" not in d["subject"]


def test_digest_preview_uses_the_issue_day_like_the_monday_send():
    from pubpulse.build import build_digest
    pubs = _pubs(2)
    pubs["works"][0]["publication_date"] = "2026-10-15"  # last week seen from the 21st, not from Monday the 26th
    pubs["works"][1]["publication_date"] = "2026-09-23"  # within 30 days of the 21st, not of the 26th
    preview = build_digest(pubs, {**CFG, "digest": {"recent_days": 30}}, issue_date="2026-10-26")
    monday = build_digest({**pubs, "last_run": {**pubs["last_run"], "date": "2026-10-26"}}, {**CFG, "digest": {"recent_days": 30}})
    assert preview["html"] == monday["html"] and preview["new_count"] == monday["new_count"] == 1
    assert "Published earlier, only now listed" in preview["html"] and "Published last week" not in preview["html"]


def test_digest_page_previews_queue_and_lists_sent_digests(tmp_path):
    from pubpulse.build import archive_digest, write_digest_pages
    digests = tmp_path / "digests"
    archive_digest("<div>sent mail <a href='{{UNSUBSCRIBE_URL}}'>x</a></div>", "2026-10-19", digests)
    dist = tmp_path / "dist"; dist.mkdir()
    pubs = _pubs(3)  # last_run.new_ids are ignored: the preview shows the queue only
    write_digest_pages(pubs, CFG, ["W1"], dist, digests)
    page = (dist / "digest.html").read_text()
    assert "Preview of the issue" in page and "Monday 26 October 2026" in page
    assert "Paper 1 &lt;b&gt;" in page and "Paper 0" not in page
    assert 'href="digests/2026-10-19.html"' in page and "{{UNSUBSCRIBE_URL}}" not in page
    assert "sent mail" in (dist / "digests" / "2026-10-19.html").read_text()
    write_digest_pages(pubs, CFG, [], dist, digests)
    page = (dist / "digest.html").read_text()  # nothing queued: the last sent issue is the current one
    assert "Sent <b>Monday 19 October 2026</b>" in page and "sent mail" in page


def test_digest_is_a_standalone_email_with_absolute_png_images(monkeypatch):
    from html.parser import HTMLParser
    from pubpulse import build

    monkeypatch.setattr(build, "_draft_for", lambda w: {
        "headline": "A clearer research headline", "short": "A summary & its implications.",
        "card": "data/social/images/W0-card.png", "post": "Ready to share",
    })
    digest = build.build_digest(_pubs(1), CFG)

    class Images(HTMLParser):
        def __init__(self):
            super().__init__()
            self.sources = []

        def handle_starttag(self, tag, attrs):
            if tag == "img":
                self.sources.append(dict(attrs)["src"])

    images = Images()
    images.feed(digest["html"])
    assert digest["html"].lower().startswith("<!doctype html>")
    assert '<html lang="en">' in digest["html"] and '<meta name="viewport"' in digest["html"]
    assert len(images.sources) == 5  # CDS, paper graphic, and three partner logos
    assert all(src.startswith(CFG["site_url"]) and src.endswith(".png") for src in images.sources)
    assert f'{CFG["site_url"]}social.html?id=W0' in digest["html"]
    assert "A summary &amp; its implications." in digest["html"]
    assert "{{UNSUBSCRIBE_URL}}" in digest["html"]


def test_full_email_archives_embed_without_nested_documents(tmp_path):
    from pubpulse.build import archive_digest, write_digest_pages

    pubs = _pubs(1)
    digest = build_digest(pubs, CFG)
    digests = tmp_path / "digests"
    archive_digest(digest["html"], "2026-10-19", digests)
    dist = tmp_path / "dist"
    dist.mkdir()
    write_digest_pages(pubs, CFG, [], dist, digests)
    for filename, prefix in (("digest.html", "./"), ("digests/2026-10-19.html", "../")):
        page = (dist / filename).read_text()
        assert page.count("<!doctype html>") == 1 and page.count('<html lang="en">') == 1
        assert page.count("<body") == 1 and page.count("</body>") == 1
        assert f'src="{prefix}assets/cds-email.png"' in page
        assert f'href="{prefix}#unsubscribe"' in page
        assert 'href="https://doi.org/10.1/0"' in page
        assert "{{UNSUBSCRIBE_URL}}" not in page
        assert 'digest.css?v=' in page
        assert "@media only screen" in page  # preserve the email's responsive styling


def test_monthly_issue_days_and_the_month_they_collect():
    from pubpulse.build import covered_month, next_monthly_day
    assert next_monthly_day("2026-12-03") == "2026-12-07"
    assert next_monthly_day("2026-12-07") == "2026-12-07"  # the send run itself
    assert next_monthly_day("2026-12-08") == "2027-01-04"
    assert next_monthly_day("2027-02-01") == "2027-02-01"
    assert covered_month("2026-12-07") == "November 2026" and covered_month("2027-01-04") == "December 2026"


def test_monthly_edition_collects_the_weekly_issues_of_the_previous_month(tmp_path):
    from pubpulse.build import archive_digest, build_digest, monthly_weeks
    digests = tmp_path / "digests"
    archive_digest("<p>a</p>", "2026-10-26", digests, ids=["W4"])  # October: not in the December issue
    archive_digest("<p>b</p>", "2026-11-02", digests, ids=["W0", "W1"])
    archive_digest("<p>c</p>", "2026-11-09", digests, ids=["W2", "W1", "W9"])  # W9 left the collection since
    archive_digest("<p>d</p>", "2026-12-07", digests, ids=["W3"])
    weeks = monthly_weeks("2026-12-07", digests)
    assert weeks == [("2026-11-02", ["W0", "W1"]), ("2026-11-09", ["W2", "W1", "W9"])]
    d = build_digest(_pubs(0), CFG, issue_date="2026-12-07", monthly=weeks)
    assert d["ids"] == ["W2", "W1", "W0"]  # newest week first, each paper once
    assert d["subject"].startswith("pubpulse monthly: 3 new publications in November 2026")
    assert d["html"].index("Week 46 · newsletter of 9 November") < d["html"].index("Week 45 · newsletter of 2 November")
    assert "pubpulse monthly" in d["html"] and "first Monday of the month" in d["html"] and "digest-monthly.html" in d["html"]
    assert d["text"].startswith("THE PUBPULSE MONTHLY · November 2026")
    empty = build_digest(_pubs(0), CFG, issue_date="2026-11-02", monthly=monthly_weeks("2026-11-02", digests))
    assert empty["new_count"] == 0 and "No new papers in October 2026." in empty["html"]  # W4 does not count for the group


def test_digest_pages_switch_between_weekly_and_monthly(tmp_path):
    from pubpulse.build import archive_digest, write_digest_pages
    digests = tmp_path / "digests"
    archive_digest("<p>weekly mail</p>", "2026-11-02", digests, ids=["W0"])
    archive_digest("<p>sent monthly</p>", "2026-11-02", digests / "monthly", ids=["W8"])
    dist = tmp_path / "dist"; dist.mkdir()
    pubs = {**_pubs(0), "generated": "2026-12-03T06:00:00+00:00"}
    write_digest_pages(pubs, CFG, [], dist, digests)
    weekly, monthly = (dist / "digest.html").read_text(), (dist / "digest-monthly.html").read_text()
    # Monthly first: the default edition.
    assert '<a href="digest-monthly.html">Monthly</a><a href="digest.html" aria-current="page">Weekly</a>' in weekly
    assert '<a href="digest-monthly.html" aria-current="page">Monthly</a><a href="digest.html">Weekly</a>' in monthly
    # Everything on the page names the edition shown, and the button subscribes to that one.
    assert "THE PUBPULSE WEEKLY" in weekly and "Weekly newsletter preview" in weekly and 'href="./#subscribe-weekly">Get the weekly newsletter' in weekly
    assert "THE PUBPULSE MONTHLY" in monthly and "Monthly newsletter preview" in monthly and 'href="./#subscribe-monthly">Get the monthly newsletter' in monthly
    assert "<h1>Monthly newsletter · November 2026</h1>" in monthly and 'class="digest-page edition-monthly"' in monthly
    assert "Preview of the issue for <b>Monday 7 December 2026</b>: the weekly newsletters of November 2026" in monthly
    assert "still to come" not in monthly  # November is over
    write_digest_pages({**pubs, "generated": "2026-12-08T06:00:00+00:00"}, CFG, [], dist, digests)
    page = (dist / "digest-monthly.html").read_text()  # December has no weekly issue yet: the last sent monthly shows
    assert "Sent <b>Monday 2 November 2026</b>. The next issue, on Monday 4 January 2027, collects the weekly newsletters of December 2026." in page
    assert "Paper 0" in monthly and 'href="digests/monthly/2026-11-02.html"' in monthly and "October 2026" in monthly
    page = (dist / "digests" / "monthly" / "2026-11-02.html").read_text()
    assert "sent monthly" in page and 'href="../../digest-monthly.html" aria-current="page"' in page and "Past monthly issues" not in page
    assert 'href="../digest-monthly.html">Monthly' in (dist / "digests" / "2026-11-02.html").read_text()


def test_monthly_campaign_goes_out_once_on_the_first_monday(tmp_path, monkeypatch):
    import json
    from pubpulse import brevo, build
    out, digests = tmp_path / "out", tmp_path / "digests"
    out.mkdir()
    monkeypatch.setattr(brevo, "OUT_DIR", out)
    monkeypatch.setattr(build, "DIGESTS_DIR", digests)
    monkeypatch.setenv("SMTP_FROM", "sender@example.org")
    (out / "monthly.html").write_text("<p>month {{UNSUBSCRIBE_URL}}</p>")
    (out / "monthly_subject.txt").write_text("pubpulse monthly: 2 new publications in November 2026\n")
    (out / "monthly.json").write_text(json.dumps({"day": "2026-12-07", "count": 2, "ids": ["W1", "W2"]}))

    class Client:
        sent = []
        def find_list(self, name): return {"id": 7} if name == "pubpulse monthly" else None
        def list_info(self, list_id): return {"uniqueSubscribers": 4}
        def send_campaign(self, list_id, subject, html, *a, **kw):
            self.sent.append((list_id, subject, html)); return {"id": 1}

    client = Client()
    assert brevo.run_monthly(client, {}, today="2026-12-08") == 0 and client.sent == []  # not the first Monday
    brevo.run_monthly(client, {}, today="2026-12-07")
    assert client.sent == [(7, "pubpulse monthly: 2 new publications in November 2026", "<p>month {{ unsubscribe }}</p>")]
    assert json.loads((digests / "monthly" / "2026-12-07.json").read_text()) == {"ids": ["W1", "W2"]}
    brevo.run_monthly(client, {}, today="2026-12-07")
    assert len(client.sent) == 1  # once


def test_monthly_issue_goes_to_the_fixed_addresses_without_unsubscribe_link_even_with_an_empty_list(tmp_path, monkeypatch):
    import json
    from pubpulse import brevo, build, mailer
    from pubpulse.build import build_digest
    out, digests = tmp_path / "out", tmp_path / "digests"
    out.mkdir()
    monkeypatch.setattr(brevo, "OUT_DIR", out)
    monkeypatch.setattr(build, "DIGESTS_DIR", digests)
    for key, value in {"SMTP_HOST": "relay.example.org", "SMTP_PORT": "587", "SMTP_USER": "user", "SMTP_PASSWORD": "pw", "SMTP_FROM": "sender@example.org"}.items():
        monkeypatch.setenv(key, value)
    digest = build_digest({"works": [], "people": [], "last_run": {"date": "2026-12-07"}}, {"site_url": "https://example.org/"})
    assert "Unsubscribe" in digest["html"]
    (out / "monthly.html").write_text(digest["html"])
    (out / "monthly.txt").write_text(digest["text"])
    (out / "monthly_subject.txt").write_text("pubpulse monthly: 2 new publications in November 2026\n")
    (out / "monthly.json").write_text(json.dumps({"day": "2026-12-07", "count": 2, "ids": ["W1", "W2"]}))
    messages = []

    class LocalSMTP:
        def __init__(self, *args, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def starttls(self): pass
        def login(self, *args): pass
        def send_message(self, message): messages.append(message)

    monkeypatch.setattr(mailer.smtplib, "SMTP", LocalSMTP)
    monkeypatch.setattr(mailer.time, "sleep", lambda s: None)

    class Client:
        sent = []
        def find_list(self, name): return {"id": 7}
        def list_info(self, list_id): return {"uniqueSubscribers": 0}
        def send_campaign(self, *a, **kw): self.sent.append(a); return {"id": 1}

    monkeypatch.delenv("MONTHLY_TO", raising=False)
    brevo.run_monthly(Client(), {}, today="2026-12-07")
    assert messages == [] and not (digests / "monthly").exists()  # no fixed address, empty list: nothing sent

    monkeypatch.setenv("MONTHLY_TO", "Office@example.org, office@example.org")
    brevo.run_monthly(Client(), {"reply_to": "editor@example.org"}, today="2026-12-07")
    assert [m["To"] for m in messages] == ["office@example.org"] and Client.sent == []
    message = messages[0]
    page = message.get_body(preferencelist=("html",)).get_content()
    plain = message.get_body(preferencelist=("plain",)).get_content()
    assert "nsubscribe" not in page and "UNSUBSCRIBE_URL" not in page and ">Subscribe</a>" in page
    assert "nsubscribe" not in plain and "All publications: https://example.org/" in plain
    assert message["List-Unsubscribe"] is None and message["Reply-To"] == "editor@example.org"
    assert (digests / "monthly" / "2026-12-07.html").exists()
    brevo.run_monthly(Client(), {}, today="2026-12-07")
    assert len(messages) == 1  # once


def test_newsletter_pages_link_to_the_previous_and_next_issue(tmp_path):
    from pubpulse.build import archive_digest, write_digest_pages
    digests = tmp_path / "digests"
    for day in ("2026-11-16", "2026-11-23", "2026-11-30"):
        archive_digest(f"<p>issue {day}</p>", day, digests, ids=[])
    dist = tmp_path / "dist"; dist.mkdir()
    write_digest_pages(_pubs(3), CFG, ["W1"], dist, digests)  # something queued
    current = (dist / "digest.html").read_text()
    assert '<a class="issue-prev" href="digests/2026-11-30.html" rel="prev"><span aria-hidden="true">←</span> Week 49<small class="issue-date">&nbsp;· 30 November</small></a>' in current
    assert "issue-next" not in current
    middle = (dist / "digests" / "2026-11-23.html").read_text()
    assert 'href="2026-11-16.html" rel="prev"' in middle and 'href="2026-11-30.html" rel="next">Week 49<small class="issue-date">&nbsp;· 30 November</small>' in middle
    newest = (dist / "digests" / "2026-11-30.html").read_text()
    assert 'href="../digest.html" rel="next">Next issue, in preparation' in newest
    assert '<span></span><a class="issue-next"' in (dist / "digests" / "2026-11-16.html").read_text()  # oldest: no previous
    write_digest_pages(_pubs(3), CFG, [], dist, digests)  # nothing queued: the current page is the last sent issue
    assert 'href="digests/2026-11-23.html" rel="prev"' in (dist / "digest.html").read_text()
    assert "issue-next" not in (dist / "digests" / "2026-11-30.html").read_text()


def test_every_paper_in_the_newsletter_links_to_its_pubpulse_entry():
    d = build_digest(_pubs(1), CFG)
    assert '<a href="https://example.org/pubpulse/#q=W0&amp;verify=all&amp;preprints=1"' in d["html"] and ">On pubpulse</a>" in d["html"]
    assert "   On pubpulse: https://example.org/pubpulse/#q=W0&verify=all&preprints=1" in d["text"]


def test_past_issues_are_named_by_week_and_grouped_per_month(tmp_path):
    from pubpulse.build import archive_digest, write_digest_pages
    digests = tmp_path / "digests"
    for day in ("2026-10-26", "2026-11-02", "2026-11-09"):
        archive_digest("<p>x</p>", day, digests, ids=[])
    archive_digest("<p>m</p>", "2026-11-02", digests / "monthly", ids=[])
    dist = tmp_path / "dist"; dist.mkdir()
    write_digest_pages(_pubs(0), CFG, [], dist, digests)
    weekly = (dist / "digest.html").read_text()
    assert weekly.index('<h3 class="digest-month">November 2026</h3>') < weekly.index('<h3 class="digest-month">October 2026</h3>')
    assert '<span>2 November</span>Week 45<span aria-hidden="true">→</span>' in weekly
    assert '<span>Sent 2 November</span>October 2026<span' in (dist / "digest-monthly.html").read_text()  # named by its month


def test_past_issues_are_one_sideways_strip_grouped_by_month():
    from pubpulse.build import digest_page
    page = digest_page("H", "s", "<p>b</p>", ["2026-11-02", "2026-10-26", "2026-10-19"], "https://x/")
    strip = page[page.index('<div class="digest-strip"'):]
    assert strip.count('class="digest-group"') == 2
    assert strip.index("November 2026") < strip.index("Week 45") < strip.index("October 2026") < strip.index("Week 44")
    assert "<span>2 November</span>Week 45" in strip
    monthly = digest_page("H", "s", "<p>b</p>", ["2026-12-07", "2026-11-02"], "https://x/", edition="monthly")
    assert monthly.count('class="digest-group"') == 1 and '<h3 class="digest-month">2026</h3>' in monthly


def test_digest_names_all_authors_and_keeps_other_group_papers_compact():
    from pubpulse.build import build_digest
    pubs = _pubs(2)
    for w in pubs["works"]:
        w["publication_date"] = "2026-10-18"
    own, other = pubs["works"][:2]
    own.update(authors=["Lead <A>", "Person One", "Sam Senior"], author_members=[None, "p1", None], author_count=3, abstract="Own summary sentence.")
    other.update(other_group="Olga Other", abstract="Other summary sentence.",  # counted, and still in its own section
                 authors=["First F", "Olga Other", "Person One"], author_members=[None, None, "p1"], author_count=3)
    d = build_digest(pubs, {**CFG, "digest": {"recent_days": 30}})
    body, text = d["html"], d["text"]
    # the group's own paper: every author, the team member in bold, names escaped
    assert 'By Lead &lt;A&gt;, <b style="color:#213449">Person One</b> and Sam Senior</p>' in body
    assert "By Lead <A>, Person One and Sam Senior" in text and "From the group" not in body + text
    # the other group's paper: who led it and who of the team is on it, without summary or button
    tail = body[body.index("Also by team members, led by another group"):]
    assert 'Led by the group of <b style="color:#213449">Olga Other</b> · from our team: <b style="color:#213449">Person One</b>' in tail
    assert "Other summary sentence." not in body + text and "Own summary sentence." in body
    assert tail.count("Read the paper") == 0 and body.count("Read the paper") == 1
    assert "Led by the group of Olga Other · from our team: Person One" in text
