from pubpulse.social import eligible, parse_output, user_message


def test_eligibility_excludes_preprints_and_unverified():
    base = {"verified": True, "type": "article", "abstract": "word " * 80}
    assert eligible(base)
    assert not eligible({**base, "abstract": "A one-line repository description."})
    assert not eligible({**base, "type": "preprint"})
    assert not eligible({**base, "verified": False})
    assert not eligible({**base, "abstract": None})


def test_parse_output_sections():
    text = "### HEADLINE\n\"Catchy line\"\n### POST\nLine one.\n\nPublished in J.\n\n### COMMENT\nPaper: https://doi.org/x\n\n### SHORT\nShort one. https://doi.org/x"
    out = parse_output(text)
    assert out["headline"] == "Catchy line"
    assert out["post"].startswith("Line one.") and out["post"].endswith("Published in J.")
    assert out["comment"] == "Paper: https://doi.org/x" and out["short"] == "Short one. https://doi.org/x"
    assert parse_output("no headings")["post"] == "no headings"


def test_user_message_contains_facts():
    w = {"id": "W1", "title": "T", "journal": "J", "publication_date": "2026-10-01", "type": "article",
         "group_members": ["a"], "authors": ["X", "Y"], "author_count": 2, "doi": "https://doi.org/1", "oa_url": None, "abstract": "ABS"}
    m = user_message(w, {"a": "Ann A"})
    assert "Ann A" in m and "https://doi.org/1" in m and "ABS" in m and "Open-access link: none" in m


def test_post_opens_with_new_publication_and_the_original_title():
    from pubpulse.social import with_title
    post = with_title("Main finding.\n\nMore.", "Original Paper Title")
    assert post == "New publication: Original Paper Title\n\nMain finding.\n\nMore."
    assert with_title(post, "Original Paper Title") == post  # never added twice
    assert with_title("Main finding.", None) == "Main finding."


def test_credit_line_names_everyone_on_a_short_paper():
    from pubpulse.social import credit_line
    w = {"authors": ["HUANG Yanqi", "Sander Puts", "Zaiyi Liu"], "author_members": [None, "sander-puts", None], "author_count": 3,
         "group_members": ["sander-puts"]}
    assert credit_line(w, {"sander-puts": "Sander Puts"}) == "Work by HUANG Yanqi, Sander Puts and Zaiyi Liu."
    assert credit_line({"authors": ["Only One"], "author_count": 1}, {}) == "Work by Only One."
    assert credit_line({"authors": []}, {}) == ""


def test_credit_line_of_a_long_paper_keeps_first_cds_and_last_author():
    from pubpulse.social import credit_authors, credit_line
    authors = ["Ann Lead"] + [f"Middle {i}" for i in range(6)] + ["Damman O"]
    w = {"authors": authors, "author_members": [None, None, None, "m", None, None, None, None], "author_count": 8, "group_members": ["m"]}
    assert credit_line(w, {"m": "Mia Member"}) == "Work by Ann Lead, Mia Member, O. Damman and colleagues."
    # OpenAlex cut the list off: the last name on record is not the last author
    cut = {**w, "author_count": 240}
    assert credit_authors(cut, {"m": "Mia Member"}) == (["Ann Lead", "Mia Member"], True)
    # first, CDS and last author are everyone: no "and colleagues"
    seven = {"authors": ["A", "B", "C", "D", "E", "F", "G"], "author_members": ["a", "b", "c", "d", "e", "f", None], "author_count": 7}
    assert credit_authors(seven, {}) == (["A", "B", "C", "D", "E", "F", "G"], False)


def test_user_message_gives_the_credit_line_and_no_duplicate_full_text_link():
    w = {"id": "W1", "title": "T", "journal": "J", "publication_date": "2026-10-01", "type": "article", "group_members": ["a"],
         "authors": ["X", "Ann A", "Y"], "author_members": [None, "a", None], "author_count": 3,
         "doi": "https://doi.org/10.1/x", "oa_url": "https://doi.org/10.1/X", "abstract": "ABS"}
    m = user_message(w, {"a": "Ann A"})
    assert "Credit line: Work by X, Ann A and Y. (3 authors in total)" in m
    assert "Open-access link: none" in m
    assert "Open-access link: https://example.org/pdf" in user_message({**w, "oa_url": "https://example.org/pdf"}, {"a": "Ann A"})
