"""Images for social posts: a branded card for every drafted paper, plus a figure from the paper itself when its
licence allows reuse (CC BY family, not ND). Figures are raster images embedded in the open-access PDF; vector
figures are not extracted."""

from __future__ import annotations

import io
import json
import logging
import textwrap
from pathlib import Path

import requests

from .social import SOCIAL_DIR, write_index
from .sync import load_publications

log = logging.getLogger(__name__)
IMG_DIR = SOCIAL_DIR / "images"
CARD_SIZE = (1200, 627)
NAVY, LIGHT, ACCENT, MUTED = (0, 28, 61), (245, 247, 250), (4, 159, 216), (160, 176, 196)
AUTHORS = (205, 218, 233)
TITLE_LINES, TITLE_TOP, TITLE_ZONE = 5, 120, 270  # the title block sits between the eyebrow and the proof line (y 412)
FONT_CANDIDATES = {
    "regular": ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf"],
    "bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf"],
}
REUSABLE_LICENCES = ("cc-by", "cc-by-sa", "cc-by-nc", "cc-by-nc-sa", "cc0", "public-domain")


def _font(size: int, bold: bool = False):
    from PIL import ImageFont

    for path in FONT_CANDIDATES["bold" if bold else "regular"]:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def _wrap(text: str, font, max_width: int, draw) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for word in words:
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=font) <= max_width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


ASSETS = Path(__file__).resolve().parent.parent / "site" / "assets"


def _svg_image(name: str, height: int):
    """Render a white-on-transparent SVG asset to an RGBA image of the given height (PyMuPDF renders SVG)."""
    import pymupdf
    from PIL import Image

    path = ASSETS / name
    if not path.exists():
        return None
    doc = pymupdf.open(str(path))
    page = doc[0]
    scale = height / page.rect.height
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale * 2, scale * 2), alpha=True)
    im = Image.frombytes("RGBA", (pix.width, pix.height), pix.samples)
    im.thumbnail((im.width, height), Image.LANCZOS)
    return im


def _ellipsis(text: str, font, max_width: int, draw) -> str:
    if draw.textlength(text, font=font) <= max_width:
        return text
    while text and draw.textlength(text + " …", font=font) > max_width:
        text = text[:-1].rstrip()
    return text + " …"


_SURNAME_INITIALS = __import__("re").compile(r"^(?P<surname>.*\S)\s+(?P<initials>[A-Z]{1,3})\.?$")


def tidy_author(name: str) -> str:
    """OpenAlex sometimes gives "Damman O" (surname, initials): show it as "O. Damman"."""
    m = _SURNAME_INITIALS.match(name.strip())
    if not m or not any(c.islower() for c in m["surname"]):
        return name.strip()
    return f"{'. '.join(m['initials'])}. {m['surname']}"


def card_authors(w: dict, names: dict[str, str]) -> list[tuple[str, bool]]:
    """All authors in paper order, CDS members by their own name and flagged for highlighting."""
    members = w.get("author_members") or []
    out = []
    for i, a in enumerate(w.get("authors") or []):
        slug = members[i] if i < len(members) else None
        out.append((names.get(slug, tidy_author(a)) if slug else tidy_author(a), bool(slug)))
    # a group member linked to the paper but not to a position in the author list: find them by surname, else add them
    fold = lambda t: "".join(c for c in __import__("unicodedata").normalize("NFD", t.lower()) if c.isalnum() or c == " ")
    for slug in w.get("group_members") or []:
        if slug in members:
            continue
        name = names.get(slug, slug)
        surname = fold(name).split()[-1] if fold(name).split() else ""
        hit = next((i for i, (a, hl) in enumerate(out) if not hl and surname and surname in fold(a).split()), None)
        if hit is None:
            out.append((name, True))
        else:
            out[hit] = (name, True)
    return out


def byline_chunks(authors: list[tuple[str, bool]], fits) -> list[list[tuple[str, bool]]]:
    """The authors line as chunks of (text, highlighted) segments, joined by spaces when drawn. Every author if they fit;
    otherwise the first author and the CDS authors (as many as fit) "and colleagues". Same rule as site/social-editor.js."""
    def chunks(people, colleagues):
        out = []
        for i, (name, hl) in enumerate(people):
            last = i == len(people) - 1 and not colleagues
            if last and i:
                out.append([("and ", False), (name, hl)])
            else:
                comma = (i < len(people) - 2) or (colleagues and i < len(people) - 1)
                out.append([(name, hl)] + ([(",", False)] if comma else []))
        if colleagues:
            out.append([("and colleagues", False)])
        return out

    if not authors:
        return []
    full = chunks(authors, False)
    if fits(full):
        return full
    keep = [a for i, a in enumerate(authors) if i == 0 or a[1]]
    for k in range(len(keep), 0, -1):
        c = chunks(keep[:k], True)
        if fits(c):
            return c
    return chunks(keep[:1], True)


def make_card(w: dict, names: dict[str, str], out_path: Path, group_label: str = "Clinical Data Science · Maastricht University", finding: str | None = None) -> Path:
    """Branded 1200x627 card: the paper's own title (never rewritten: authors asked for it), one proof line (journal
    and year), all authors (shortened to the first and CDS authors "and colleagues" when long), quiet branding. The DOI lives in the first comment."""
    from PIL import Image, ImageDraw

    W, H = CARD_SIZE
    M = 84  # margin
    img = Image.new("RGB", (W, H), NAVY)
    # watermark: the CDS emblem, faint, right side
    mark = _svg_image("cds-mask.svg", 460)
    if mark is not None:
        alpha = mark.split()[3].point(lambda a: int(a * 0.07))
        white = Image.new("RGBA", mark.size, (255, 255, 255, 0))
        white.putalpha(alpha)
        img.paste(white, (W - mark.width + 40, 70), white)
    d = ImageDraw.Draw(img)
    d.rectangle([(0, 0), (12, H)], fill=ACCENT)

    # eyebrow
    d.text((M, 64), group_label.upper(), font=_font(20, True), fill=ACCENT)

    # title: up to 5 lines, size adapts (titles run to 250 characters), centred in the zone above the proof line
    headline = (finding or w["title"]).strip()
    width = W - 2 * M - 60
    size = 60
    while True:
        hf = _font(size, True)
        lines = _wrap(headline, hf, width, d)
        if (len(lines) <= TITLE_LINES and len(lines) * int(size * 1.18) <= TITLE_ZONE) or size <= 32:
            break
        size -= 2
    if len(lines) > TITLE_LINES:
        lines = lines[:TITLE_LINES]
        lines[-1] = _ellipsis(lines[-1], hf, width, d)
    lh = int(size * 1.18)
    block_h = len(lines) * lh
    y = TITLE_TOP + (TITLE_ZONE - block_h) // 2
    for line in lines:
        d.text((M, y), line, font=hf, fill=LIGHT)
        y += lh
    # accent rule + proof line + byline (the block moves up a little when the authors take two lines)
    # every author looks the same (co-authors elsewhere share a card that treats them as equals); the CDS flag only
    # decides who stays when a long list is shortened
    regular = _font(22)
    seg_w = lambda seg: d.textlength(seg[0], font=regular)
    space = d.textlength(" ", font=regular)

    def layout(chunks):
        lines, cur, width = [], [], 0.0
        for ch in chunks:
            cw = sum(seg_w(s) for s in ch)
            if cur and width + space + cw > W - 2 * M:
                lines.append(cur)
                cur, width = [], 0.0
            width += (space if cur else 0) + cw
            cur.append(ch)
        return lines + ([cur] if cur else [])

    lines = layout(byline_chunks(card_authors(w, names), lambda c: len(layout(c)) <= 2))[:2]
    y = 412 if len(lines) < 2 else 400
    d.rectangle([(M, y), (M + 56, y + 5)], fill=ACCENT)
    y += 26
    journal = w.get("journal") or "Peer-reviewed publication"
    proof = f"Published in {journal} · {(w.get('publication_date') or '')[:4]}".strip(" ·")
    d.text((M, y), _ellipsis(proof, _font(27), W - 2 * M, d), font=_font(27), fill=(214, 226, 240))
    y += 40
    # authors: everyone; too many: the first author and the CDS authors "and colleagues"
    for row in lines:
        x = M
        for j, ch in enumerate(row):
            x += space if j else 0
            for text, hl in ch:
                d.text((x, y), text, font=regular, fill=AUTHORS)
                x += seg_w((text, hl))
        y += 26

    # footer: emblem left, partner logos right, on a slightly lighter band
    band_y = H - 92
    d.rectangle([(12, band_y), (W, H)], fill=(0, 34, 72))
    cds = _svg_image("cds.svg", 52)
    if cds is not None:
        img.paste(cds, (M - 8, band_y + 20), cds)
    right = W - M
    for name, h in (("maastricht-umc.svg", 24), ("maastro.svg", 22), ("maastricht-university.svg", 24)):
        logo = _svg_image(name, h)
        if logo is None:
            continue
        right -= logo.width
        img.paste(logo, (right, band_y + 46 - logo.height // 2), logo)
        right -= 36
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG", optimize=True)
    return out_path


def figure_allowed(w: dict) -> bool:
    lic = (w.get("license") or "").lower().replace("_", "-")
    return any(lic == x or lic.startswith(x + "-") for x in REUSABLE_LICENCES) and "nd" not in lic.split("-")


def fetch_pdf(url: str, session: requests.Session | None = None) -> bytes | None:
    session = session or requests.Session()
    try:
        r = session.get(url, timeout=90, headers={"User-Agent": "pubpulse/1.0 (figure extraction for the paper's own group; +https://github.com/MaastrichtU-CDS/pubpulse)", "Accept": "application/pdf,*/*"}, allow_redirects=True)
        if r.status_code != 200 or not r.content.startswith(b"%PDF"):
            log.info("no PDF at %s (status %s)", url, r.status_code)
            return None
        return r.content
    except requests.RequestException as exc:
        log.info("PDF fetch failed for %s: %s", url, exc)
        return None


def extract_figures(pdf_bytes: bytes, max_pages: int = 14, min_w: int = 480, min_h: int = 300) -> list[dict]:
    """Raster images from the first pages, scored by size and position. Returns [{image, page, score}] best first."""
    import pymupdf
    from PIL import Image, ImageStat

    out = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        for pno, page in enumerate(doc):
            if pno >= max_pages:
                break
            for info in page.get_images(full=True):
                try:
                    raw = doc.extract_image(info[0])
                    im = Image.open(io.BytesIO(raw["image"])).convert("RGB")
                except Exception:  # noqa: BLE001
                    continue
                wdt, hgt = im.size
                if wdt < min_w or hgt < min_h or not 0.45 <= wdt / hgt <= 3.2:
                    continue
                stat = ImageStat.Stat(im.convert("L"))
                if stat.stddev[0] < 12:  # blank or near-uniform
                    continue
                score = wdt * hgt * (1.0 if pno < 7 else 0.6) * (1.1 if 1.1 <= wdt / hgt <= 2.0 else 1.0)
                caption = ""
                try:
                    bbox = pymupdf.Rect(page.get_image_bbox(info))
                    caps = [b for b in page.get_text("blocks") if b[4].strip().lower().startswith(("fig.", "figure", "fig "))]
                    below = sorted((b for b in caps if b[1] >= bbox.y1 - 5), key=lambda b: b[1] - bbox.y1)
                    above = sorted((b for b in caps if b[3] <= bbox.y0 + 5), key=lambda b: bbox.y0 - b[3])
                    caption = " ".join((below or above)[0][4].split()) if (below or above) else ""
                except Exception:  # noqa: BLE001
                    pass
                out.append({"image": im, "page": pno + 1, "score": score, "caption": caption})
    out.sort(key=lambda f: -f["score"])
    return out


def extract_vector_figures(pdf_bytes: bytes, max_pages: int = 14, zoom: float = 2.5) -> list[dict]:
    """Vector figures: for every caption starting with 'Fig', take the drawings above it in the same column and
    render that region. Tables (captions 'Table') are ignored by construction."""
    import pymupdf
    from PIL import Image

    out = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        for pno, page in enumerate(doc):
            if pno >= max_pages:
                break
            captions = [b for b in page.get_text("blocks") if b[4].strip().lower().startswith(("fig.", "figure", "fig "))]
            if not captions:
                continue
            rects = [d["rect"] for d in page.get_drawings() if d["rect"].width > 2 and d["rect"].height > 2]
            images = [pymupdf.Rect(page.get_image_bbox(i)) for i in page.get_images(full=True)]
            for cap in captions:
                cx0, cy0, cx1, cy1 = cap[:4]
                # Captions sit below the figure, above it, or beside it in a margin column: use vertical windows only.
                win = page.rect.height * 0.75
                above = [r for r in rects + images if r.y1 <= cy0 + 2 and r.y0 >= cy0 - win]
                below = [r for r in rects + images if r.y0 >= cy0 - 8 and r.y1 <= cy1 + win]
                parts = above if len(above) >= 3 and len(above) >= len(below) else below
                if len(parts) < 3:
                    continue
                box = pymupdf.Rect(min(r.x0 for r in parts), min(r.y0 for r in parts), max(r.x1 for r in parts), max(r.y1 for r in parts))
                box = box & page.rect
                if box.height < 120 or box.width < 160 or box.get_area() < page.rect.get_area() * 0.08:
                    continue
                pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=box, alpha=False)
                im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                out.append({"image": im, "page": pno + 1, "score": box.get_area() * zoom * zoom * (0.9 if pno < 7 else 0.5), "caption": " ".join(cap[4].split())})
    out.sort(key=lambda f: -f["score"])
    return out


def best_figures(pdf_bytes: bytes) -> list[dict]:
    figs = extract_figures(pdf_bytes)
    if not figs:
        figs = extract_vector_figures(pdf_bytes)
    return figs


def describe_with_claude(w: dict, draft: dict, cands: list[dict], model: str) -> dict | None:
    """Ask Claude to pick the candidate that shows the main finding (or none) and to describe it. Returns
    {"choice": index|None, "description": str, "alt": str} or None when no API key / on failure."""
    import base64
    import io
    import os
    import re

    try:
        import anthropic
    except ImportError:
        return None
    if not os.environ.get("ANTHROPIC_API_KEY") and not os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return None
    content = [{"type": "text", "text": (
        "You help a research group pick ONE figure for a LinkedIn post about their paper. The figure must show the MAIN "
        "FINDING of the paper, not the methods (flow diagrams, pipelines, PRISMA charts, study designs do not qualify unless "
        "the paper is about the method itself). If no candidate shows the main finding, answer NONE.\n\n"
        f"Title: {w['title']}\nAbstract: {w.get('abstract') or ''}\n\nDraft post (first line is the main finding):\n{draft.get('post', '')}\n\n"
        "Answer with exactly:\n### CHOICE\n<candidate number or NONE>\n### DESCRIPTION\n<a caption for LinkedIn readers outside the field, "
        "at most 2 short sentences (about 40 words): say in everyday words what the picture shows and the one takeaway, the main point of the paper. "
        "No method names, no statistics or abbreviations unless the reader needs them, no hype; only what is visible and in the abstract>"
        "\n### ALT\n<one-sentence alt text describing the image for screen readers>"
    )}]
    for i, c in enumerate(cands, 1):
        im = c["image"].copy()
        im.thumbnail((1200, 1200))
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True)
        content.append({"type": "text", "text": f"Candidate {i} (page {c['page']}). Caption: {c.get('caption') or 'none found'}"})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.standard_b64encode(buf.getvalue()).decode()}})
    try:
        resp = anthropic.Anthropic().messages.create(model=model, max_tokens=2000, output_config={"effort": "medium"}, messages=[{"role": "user", "content": content}])
    except anthropic.APIError as exc:
        log.warning("figure selection failed: %s", exc)
        return None
    if resp.stop_reason == "refusal":
        return None
    text = "".join(b.text for b in resp.content if b.type == "text")
    ch = re.search(r"###\s*CHOICE\s*\n\s*(\S+)", text)
    de = re.search(r"###\s*DESCRIPTION\s*\n(.*?)(?=\n###|\Z)", text, re.S)
    al = re.search(r"###\s*ALT\s*\n(.*?)(?=\n###|\Z)", text, re.S)
    choice = None
    if ch and ch.group(1).strip().upper() != "NONE":
        try:
            choice = int(re.sub(r"\D", "", ch.group(1))) - 1
        except ValueError:
            choice = None
    if choice is not None and not 0 <= choice < len(cands):
        choice = None
    return {"choice": choice, "description": (de.group(1).strip() if de else ""), "alt": (al.group(1).strip() if al else ""), "model": resp.model}


def credit_line(w: dict) -> str:
    first = (w.get("authors") or ["the authors"])[0]
    many = (w.get("author_count") or 1) > 1
    return f"Figure from {first}{' et al.' if many else ''}, {w.get('journal') or ''} ({(w.get('publication_date') or '')[:4]}), {w.get('license', '').upper()} · {w.get('doi') or ''}"




def run(ids: list[str] | None = None, all_drafts: bool = False, force: bool = False) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    from .sync import load_config
    model = ((load_config().get("social") or {}).get("model")) or "claude-opus-5-5"
    pubs = load_publications()
    names = {p["slug"]: p["name"] for p in pubs.get("people", [])}
    byid = {w["id"]: w for w in pubs.get("works", [])}
    drafts = sorted(SOCIAL_DIR.glob("W*.json"))
    if ids:
        drafts = [p for p in drafts if p.stem in set(ids)]
    elif not all_drafts:
        new = set((pubs.get("last_run") or {}).get("new_ids") or [])
        drafts = [p for p in drafts if p.stem in new or not (IMG_DIR / f"{p.stem}-card.png").exists()]
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    cards = figs = 0
    for p in drafts:
        d = json.loads(p.read_text(encoding="utf-8"))
        w = byid.get(d["id"])
        if not w:
            continue
        card = IMG_DIR / f"{d['id']}-card.png"
        if force or not card.exists():
            make_card(w, names, card)
            cards += 1
        d["card"] = f"data/social/images/{card.name}"
        fig = IMG_DIR / f"{d['id']}-figure.png"
        if figure_allowed(w) and (force or not fig.exists()) and (w.get("pdf_url") or w.get("oa_url")):
            pdf = None
            for url in [u for u in (w.get("pdf_url"), w.get("oa_url")) if u]:
                pdf = fetch_pdf(url, session)
                if pdf:
                    break
            cands = (best_figures(pdf) if pdf else [])[:4]
            picked = describe_with_claude(w, d, cands, model) if cands else None
            if cands and (picked is None or picked["choice"] is not None):
                c = cands[picked["choice"]] if picked else cands[0]
                im = c["image"]
                im.thumbnail((1600, 1600))
                im.save(fig, "PNG", optimize=True)
                d["figure"] = {
                    "path": f"data/social/images/{fig.name}", "page": c["page"], "caption": c.get("caption") or "",
                    "credit": credit_line(w), "license": w.get("license"),
                    "description": picked["description"] if picked else f"[check] {c.get('caption') or 'Figure from the paper'}",
                    "alt": picked["alt"] if picked else (c.get("caption") or "Figure from the paper"),
                    "chosen_by": "claude" if picked else "largest figure (no API key); description unverified",
                }
                figs += 1
            elif cands and picked and picked["choice"] is None:
                d["figure"] = None
                d["figure_note"] = "no figure shows the main finding (judged by Claude); card only"
                if fig.exists():
                    fig.unlink()
            else:
                d["figure"] = None
        elif not figure_allowed(w):
            d["figure"] = None
            d["figure_note"] = f"licence {w.get('license') or 'unknown'}: figure reuse not allowed, card only"
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    write_index()
    log.info("images: %d cards, %d figures", cards, figs)
    return 0
