"""LinkedIn drafts for verified journal papers, written by Claude. Human in the loop by design: this only writes
drafts into data/social/; a person reads, edits and posts. Needs ANTHROPIC_API_KEY (or an `ant auth login` profile
locally)."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

from .sync import DATA_DIR, load_config, load_publications

log = logging.getLogger(__name__)
SOCIAL_DIR = DATA_DIR / "social"
INDEX_PATH = SOCIAL_DIR / "index.json"
DEFAULT_MODEL = "claude-opus-5-5"
ELIGIBLE_TYPES = {"article", "review"}
# Shorter "abstracts" are teasers or one-line repository descriptions: too little to write a post from.
MIN_ABSTRACT_WORDS = 80

SYSTEM_PROMPT = """You write LinkedIn posts for the Clinical Data Science group (Maastro / Maastricht University / Maastricht UMC+).
Audience: clinicians, health-data scientists, hospital managers. The post is an advert for the paper: positive,
inviting and easy to read, so people want to open it. But every statement must be true to the abstract. No emojis, no
hashtags in the body (4 at the very end), no phrases like "excited to share" or "thrilled". Do not mention limitations
or weaknesses: that is for the paper itself.

Write four things from the paper you are given:

### HEADLINE
The main point as a catchy, plain-language line for the newsletter (the image card shows the paper's own title): at most 60 characters, no jargon, no question,
no clickbait, no exclamation mark. Example style: "Privacy protection that costs nothing in accuracy".
The headline restates the abstract's OWN main conclusion in plainer words, and nothing more. Never add a claim the
abstract does not make: no effect on patients or care, no adoption or routine use, no "now", no cause and effect,
unless the abstract says exactly that. For a method, a tool, a proof of concept or a protocol, say what was built,
shown or made possible, not that it changed practice. The authors must be able to read the headline and agree.

### POST
A LinkedIn post of 110 to 170 words, with NO links in it (links go in the first comment). It is published under a
first paragraph "New publication: <paper title>" that is added automatically: do not write that line, and do not
repeat or rephrase the title anywhere in the post.
- line 1: the main finding as an inviting, plain sentence (no question hooks, no "excited"), as faithful as the headline
- line 2: the credit line given with the paper ("Credit line: ..."), copied exactly, on its own line. It names the
  authors in paper order, so the people who led the work are never left out: add no names and drop none (the poster
  will tag them)
- then: what was done, in one or two sentences (data, size, method), in everyday words
- then: why it matters for practice or research, in one or two sentences, in the abstract's own terms
- then: one sentence inviting people to read the paper (e.g. "The full paper is linked in the comments.")
- then the journal name on its own line, e.g. "Published in The Lancet Digital Health."
- last line: 4 hashtags: #ClinicalDataScience #Maastro #MaastrichtUniversity and one topical (e.g. #RadiationOncology, #MedicalAI)

### COMMENT
The first comment, posted right after the post: the full paper title on the first line, then "Paper: <DOI link>" and,
if an open-access link is given, "Full text: <link>".

### SHORT
A two-sentence version of at most 280 characters including the DOI link (for other channels).

Rules: use only facts that are in the abstract; if the abstract gives no numbers, do not invent any; never say
"first", "novel" or "breakthrough" unless the abstract does; never strengthen what the abstract says ("can" stays
"can", "proof of concept" stays a proof of concept); mark any claim you are unsure about with [check].
Output exactly the four sections, each starting with its "### HEADLINE" / "### POST" / "### COMMENT" / "### SHORT" heading line, nothing else."""


# The same rules, condensed for a person pasting into any AI chat (ChatGPT, claude.ai, …) from the social post studio.
# The studio appends the paper. The reply is one JSON code block (chats give it a copy button) that the studio imports.
# Keep the writing rules in step with SYSTEM_PROMPT.
CHAT_PROMPT = """Write a LinkedIn post about the research paper below, for the Clinical Data Science group (Maastro,
Maastricht University, Maastricht UMC+). Readers are clinicians, health-data scientists and hospital managers.

Tone: an advert for the paper. Positive, plain and inviting, but every statement must be true to the abstract. No
emojis, no "excited to share", no limitations. Use only facts from the abstract: no invented numbers; no "first",
"novel" or "breakthrough" unless the abstract says so; never make a claim stronger than the abstract does ("can"
stays "can", a proof of concept stays a proof of concept). Mark anything you are unsure about with [check].

Source: the abstract below, or the PDF if one is attached (then use its abstract and results, nothing else). If there is
no abstract and no PDF, or too little text to write from, do not write the post and do not guess from the title: reply
with one short sentence asking me to paste the abstract or attach the PDF, and put the paper's DOI link on the next line
as a plain clickable URL, so I can open the paper with one click.

Write three parts:
1. post: 110 to 170 words, no links, in short paragraphs. The post is published under the line "New publication:
   <paper title>", which is added automatically: do not write it, and do not repeat or rephrase the title. Then: the
   main finding in one plain sentence (the abstract's own conclusion; nothing about effects on patients or care,
   adoption, "now" or cause and effect unless the abstract says so); the credit line
   given with the paper, copied exactly on its own line (add no names and drop none); what was done (data, size,
   method) in everyday words; why it matters, in the abstract's own terms; "The full paper is linked in the comments."; "Published in <journal>."; and last, four
   hashtags: #ClinicalDataScience #Maastro #MaastrichtUniversity and one topical tag.
2. comment: the paper title, then "Paper: <DOI link>", then "Full text: <open-access link>" if there is one, each on
   its own line.
3. short: two sentences, at most 280 characters, ending with the DOI link.

Reply with one JSON code block and nothing else:
```json
{"post": "...", "comment": "...", "short": "..."}
```"""


def eligible(w: dict) -> bool:
    return (bool(w.get("counted", w.get("verified"))) and w.get("type") in ELIGIBLE_TYPES
            and len((w.get("abstract") or "").split()) >= MIN_ABSTRACT_WORDS)


# The post names every author of a paper with at most this many; a longer list keeps the first author, the CDS authors
# and the last author "and colleagues". Naming only the group authors credited a middle author for work others led.
# Same rule as site/social-editor.js creditAuthors().
CREDIT_ALL_UP_TO = 6
AUTHOR_LIST_CAP = 100  # OpenAlex list results stop at 100 authors: the last one on record is then not the last author


def credit_people(w: dict, names: dict[str, str]) -> tuple[list[tuple[str, bool]], bool]:
    """The authors to name, in paper order, as (name, is a CDS person), and whether "and colleagues" follows. Used by
    the post's credit line and by the newsletter."""
    from .images import card_authors  # local import: images imports this module

    authors = card_authors(w, names)
    listed = len(w.get("authors") or [])
    total = max(w.get("author_count") or 0, listed)
    complete = listed == total and listed < AUTHOR_LIST_CAP
    if complete and total <= CREDIT_ALL_UP_TO:
        return authors, False
    keep = [a for i, a in enumerate(authors) if i == 0 or a[1] or (complete and i == listed - 1)]
    return keep, len(keep) < max(total, len(authors))


def credit_authors(w: dict, names: dict[str, str]) -> tuple[list[str], bool]:
    """The names for the post's credit line, in paper order, and whether "and colleagues" follows."""
    people, colleagues = credit_people(w, names)
    return [name for name, _ in people], colleagues


def and_list(names: list[str]) -> str:
    return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else "".join(names)


def credit_line(w: dict, names: dict[str, str]) -> str:
    """"Work by A, B and C." or "Work by A, B and colleagues."; empty when no author is on record."""
    people, colleagues = credit_authors(w, names)
    if not people:
        return ""
    return f"Work by {', '.join(people) + ' and colleagues' if colleagues else and_list(people)}."


def same_link(a: str | None, b: str | None) -> bool:
    key = lambda u: (u or "").strip().lower().rstrip("/").removeprefix("http://").removeprefix("https://")
    return bool(a and b) and key(a) == key(b)


def user_message(w: dict, names: dict[str, str]) -> str:
    members = ", ".join(names.get(s, s) for s in w.get("group_members", []))
    doi = w.get("doi") or w.get("landing_url") or w.get("openalex_url")
    oa = w.get("oa_url") if not same_link(w.get("oa_url"), doi) else None  # the same link twice is no second link
    lines = [
        f"Title: {w['title']}",
        f"Journal: {w.get('journal') or 'unknown'}",
        f"Published: {w.get('publication_date') or 'unknown'} ({w.get('type')})",
        f"Group authors: {members or 'none listed'}",
        f"Credit line: {credit_line(w, names) or 'none: leave that line out'} ({w.get('author_count') or len(w.get('authors') or [])} authors in total)",
        f"DOI link: {doi}",
        f"Open-access link: {oa or 'none'}",
        "",
        "Abstract:",
        w.get("abstract") or "(no abstract)",
    ]
    return "\n".join(lines)


def parse_output(text: str) -> dict:
    headline = re.search(r"###\s*HEADLINE\s*\n(.*?)(?=\n###|\Z)", text, re.S)
    post = re.search(r"###\s*POST\s*\n(.*?)(?=\n###\s*(?:COMMENT|SHORT)|\Z)", text, re.S)
    comment = re.search(r"###\s*COMMENT\s*\n(.*?)(?=\n###\s*SHORT|\Z)", text, re.S)
    short = re.search(r"###\s*SHORT\s*\n(.*)", text, re.S)
    return {"headline": (headline.group(1) if headline else "").strip().strip('"'),
            "post": (post.group(1) if post else text).strip(), "comment": (comment.group(1) if comment else "").strip(),
            "short": (short.group(1) if short else "").strip()}


NEW_PUBLICATION = "New publication: "


def with_title(post: str, title: str | None) -> str:
    """The post opens with "New publication: <original title>" (LinkedIn shows the first paragraph in bold). Added in
    code, never by the model, so the title is never rewritten; a post that already has the line is left alone."""
    post = (post or "").strip()
    if not title or post.lower().startswith(NEW_PUBLICATION.strip().lower()):
        return post
    return f"{NEW_PUBLICATION}{title.strip()}\n\n{post}"


def draft_one(client, w: dict, names: dict[str, str], model: str) -> dict:
    import anthropic  # local import: optional dependency outside the workflow

    try:
        response = client.messages.create(
            model=model,
            max_tokens=4000,
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            output_config={"effort": "medium"},
            messages=[{"role": "user", "content": user_message(w, names)}],
        )
    except anthropic.RateLimitError as exc:
        raise RuntimeError(f"rate limited: {exc}") from exc
    except anthropic.APIStatusError as exc:
        raise RuntimeError(f"API error {exc.status_code}: {exc.message}") from exc
    if response.stop_reason == "refusal":
        raise RuntimeError("the model declined this paper")
    text = "".join(b.text for b in response.content if b.type == "text")
    out = parse_output(text)
    out["post"] = with_title(out["post"], w["title"])
    out.update({
        "id": w["id"], "title": w["title"], "doi": w.get("doi"), "model": response.model,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "flags": len(re.findall(r"\[check[^\]]*\]", text)),
    })
    return out


def load_index() -> dict:
    if not INDEX_PATH.exists():
        return {}
    with open(INDEX_PATH, encoding="utf-8") as f:
        return json.load(f)


def write_index() -> dict:
    index = {}
    for p in sorted(SOCIAL_DIR.glob("W*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        index[d["id"]] = {k: d.get(k) for k in ("headline", "post", "comment", "short", "model", "generated_at", "flags", "card", "figure", "figure_note")}
    SOCIAL_DIR.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    return index


def run(ids: list[str] | None = None, since: str | None = None, limit: int | None = None, dry_run: bool = False, force: bool = False,
        person: str | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg = load_config()
    sc = cfg.get("social") or {}
    model = sc.get("model") or DEFAULT_MODEL
    pubs = load_publications()
    names = {p["slug"]: p["name"] for p in pubs.get("people", [])}
    works = [w for w in pubs.get("works", []) if eligible(w)]
    if person:
        works = [w for w in works if person in (w.get("group_members") or []) + [s for s in w.get("author_members") or [] if s]]
        if since:
            works = [w for w in works if (w.get("publication_date") or "") >= since]
    elif ids:
        wanted = set(ids)
        works = [w for w in works if w["id"] in wanted]
    elif since:
        works = [w for w in works if (w.get("publication_date") or "") >= since]
    else:
        new = set((pubs.get("last_run") or {}).get("new_ids") or [])
        works = [w for w in works if w["id"] in new]
    SOCIAL_DIR.mkdir(parents=True, exist_ok=True)
    if not force:
        works = [w for w in works if not (SOCIAL_DIR / f"{w['id']}.json").exists()]
    works.sort(key=lambda w: w.get("publication_date") or "", reverse=True)
    if limit:
        works = works[:limit]
    if not works:
        log.info("no papers to draft")
        write_index()
        return 0
    if dry_run:
        for w in works:
            log.info("would draft %s %s", w["id"], w["title"][:70])
        return 0
    try:
        import anthropic
    except ImportError:
        raise SystemExit("pip install anthropic")
    client = anthropic.Anthropic()
    done = failed = 0
    for w in works:
        try:
            d = draft_one(client, w, names, model)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            log.error("draft failed for %s: %s", w["id"], exc)
            continue
        (SOCIAL_DIR / f"{w['id']}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        done += 1
        log.info("drafted %s (%d [check] marks) %s", w["id"], d["flags"], w["title"][:60])
    write_index()
    log.info("social drafts: %d written, %d failed", done, failed)
    return 1 if failed and not done else 0
