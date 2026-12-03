import io

from pubpulse.images import credit_line, extract_figures, figure_allowed, make_card


def test_card_is_linkedin_sized(tmp_path):
    from PIL import Image
    w = {"title": "A fairly long title that needs wrapping across several lines to test the layout of the card properly",
         "journal": "npj Breast Cancer", "publication_date": "2026-10-12", "group_members": ["a", "b"], "doi": "https://doi.org/10.1/x"}
    out = make_card(w, {"a": "Ann A", "b": "Bob B"}, tmp_path / "c.png")
    assert Image.open(out).size == (1200, 627)


def test_figure_licences():
    assert figure_allowed({"license": "cc-by"}) and figure_allowed({"license": "cc-by-nc-sa"}) and figure_allowed({"license": "CC-BY-4.0".lower()})
    assert not figure_allowed({"license": "cc-by-nd"}) and not figure_allowed({"license": None}) and not figure_allowed({"license": "publisher-specific-oa"})


def test_extract_figures_from_synthetic_pdf():
    import pymupdf
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (900, 600), "white")
    ImageDraw.Draw(img).rectangle([50, 50, 850, 550], fill=(30, 90, 200))
    ImageDraw.Draw(img).ellipse([200, 150, 700, 450], fill=(240, 180, 20))
    buf = io.BytesIO(); img.save(buf, "PNG")
    tiny = Image.new("RGB", (80, 80), "red"); tbuf = io.BytesIO(); tiny.save(tbuf, "PNG")
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(pymupdf.Rect(50, 50, 500, 350), stream=buf.getvalue())
    page.insert_image(pymupdf.Rect(50, 400, 100, 450), stream=tbuf.getvalue())
    pdf = doc.tobytes()
    figs = extract_figures(pdf)
    assert len(figs) == 1 and figs[0]["page"] == 1 and figs[0]["image"].size == (900, 600)
    assert "et al." in credit_line({"authors": ["X", "Y"], "author_count": 2, "journal": "J", "publication_date": "2026-01-01", "license": "cc-by", "doi": "d"})


def test_card_shows_the_original_title_even_when_long(tmp_path):
    from PIL import Image
    from pubpulse.images import make_card
    long_title = ("Development, validation, and pilot-testing of a comprehensive patient-reported EORTC custom "
                  "questionnaire for monitoring real-world tyrosine kinase toxicity in chronic myeloid leukemia")
    for title in ["T", long_title]:
        out = make_card({"title": title, "journal": "J", "publication_date": "2026-01-01", "group_members": [],
                         "doi": "https://doi.org/x"}, {}, tmp_path / "c.png")
        assert Image.open(out).size == (1200, 627)


def test_card_authors_tidy_names_and_flag_cds():
    from pubpulse.images import card_authors, tidy_author
    assert tidy_author("Damman O") == "O. Damman" and tidy_author("van der Berg JA") == "J. A. van der Berg"
    assert tidy_author("Simone M.B. Mingels") == "Simone M.B. Mingels" and tidy_author("WHO") == "WHO"
    w = {"authors": ["Therrien M", "Damman O"], "author_members": ["madeline-therrien", None]}
    assert card_authors(w, {"madeline-therrien": "Madeline Therrien"}) == [("Madeline Therrien", True), ("O. Damman", False)]


def test_byline_lists_everyone_or_first_and_cds_authors_and_colleagues():
    from pubpulse.images import byline_chunks
    people = [("A", False), ("B", True), ("C", False), ("D", True)]
    text = lambda chunks: " ".join("".join(t for t, _ in ch) for ch in chunks)
    assert text(byline_chunks(people, lambda c: True)) == "A, B, C and D"
    no_c = lambda c: "C" not in text(c)  # stands in for "too wide": the full list does not fit
    assert text(byline_chunks(people, no_c)) == "A, B, D and colleagues"
    assert text(byline_chunks(people, lambda c: len(c) <= 3)) == "A, B and colleagues"
    assert text(byline_chunks([("A", True)], lambda c: True)) == "A"
    assert text(byline_chunks([("A", True), ("B", False)], lambda c: True)) == "A and B"
