# pubpulse

Weekly overview of publications by the **Clinical Data Science** group (Maastro / Maastricht University).

- **Website with filters:** https://maastrichtu-cds.github.io/pubpulse/
- **RSS feed:** https://maastrichtu-cds.github.io/pubpulse/feed.xml
- **Weekly digest:** every Monday morning by email and in Teams, only when there is something new.
  **[This week's newsletter](https://maastrichtu-cds.github.io/pubpulse/digest.html)** on the web (refreshed daily, past issues below it).
- **Monthly edition:** on the first Monday of the month, the previous month's weekly newsletters in one email. The
  website offers it first (the "Newsletter" button and the sign-up dialog open on monthly); weekly is one click away. [Preview](https://maastrichtu-cds.github.io/pubpulse/digest-monthly.html) (a switch on the
  newsletter page goes between both editions).
- **Authorship statistics** (on the website, under *Statistics*): papers, % first author, % last author per person and per
  research group, following the website filters.

## What you can change yourself

| What | Where | Who can edit |
| --- | --- | --- |
| Your ORCID / Google Scholar link | your own profile on the [staff page](https://www.clinicaldatascience.nl/staff) | website login |
| A paper wrongly attributed to you | ask a maintainer (one line in `overrides.yml`) | maintainers |

Papers are not approved by hand: everything on the website and in the newsletter follows automatic rules.

## When is what updated?

| What | When |
| --- | --- |
| New papers from OpenAlex | daily (Mon–Fri, 05:23 UTC); OpenAlex itself indexes papers days to weeks after publication |
| Digest email and Teams post | Mondays only, and only when there are new papers; [preview](https://maastrichtu-cds.github.io/pubpulse/digest.html) |
| Monthly edition (email only) | first Monday of the month, when the past month's weekly newsletters had papers; [preview](https://maastrichtu-cds.github.io/pubpulse/digest-monthly.html) |
| Staff list (who is a member, who left) | Mondays, from the staff page list |
| ORCID / Scholar links on staff profiles | when someone is new, otherwise every 30 days per profile |
| OpenAlex author matching per person | every 30 days, or immediately after an edit of people.yml |
| Automatic search for missing ORCID / Scholar profiles | every 30 days per person (Mondays) |
| Google Scholar cross-check | first day of the month |

Every Monday a small robot reads the [staff page](https://www.clinicaldatascience.nl/staff), looks up every current
staff member and follows recent former-staff collaborations in [OpenAlex](https://openalex.org) (a free, open catalogue that merges Crossref, PubMed, ORCID and
preprint servers), stores the publications it finds here, refreshes the website and sends the digest.

## For group members (no technical knowledge needed)

**How do I add or change my ORCID or Google Scholar link?**
On the [staff page](https://www.clinicaldatascience.nl/staff): make sure your own profile page links to your ORCID
(and, if you like, your Google Scholar profile). That is all. Every Monday the robot re-reads every profile, so the
change is picked up automatically. Nobody needs a GitHub account for this.
If you cannot edit the staff page, use the form at *Issues → New issue → "Add or correct my ORCID / Scholar / OpenAlex id"*
(needs a free GitHub account); a robot applies it within minutes.

**I am not on the list / my papers are missing.**
Your profile needs an ORCID link (see above). Without one, the robot tries to find you in OpenAlex by name, but only
accepts a match affiliated with Maastro/Maastricht, and then only counts papers that carry a group affiliation for you.
The website’s *Data sources & coverage* section explains profiles without a confirmed match.

**A paper is marked "unverified".**
OpenAlex did not record a Maastricht/Maastro/MUMC+ affiliation for you on that paper. The paper is still shown, just
marked. Usually this means the publisher did not send affiliations to Crossref. Nothing to do unless it is not your paper.

**How papers are attributed (and why some are marked).**
- People with an ORCID: OpenAlex is queried by ORCID. If OpenAlex attached that ORCID to several author records
  (it sometimes merges namesakes), the record whose current institution is in Maastricht wins.
- People without an ORCID: matched by full name *and* a Maastricht/Maastro affiliation on the OpenAlex record.
  Name matching allows accents, hyphens and extra middle initials, but not a first initial alone or ambiguous names. For
  them a paper only counts when the paper itself carries a verified group affiliation for that author.
- Author highlighting and researcher filters include known CDS coauthors on papers already in the collection, even
  when their authorship lists another department or has no affiliation. A unique full-name match is accepted within
  a collaboration with an identified CDS coauthor, or with that author’s own group affiliation. This does not relax collection eligibility.
- Split OpenAlex author IDs and missing reported ORCIDs can be recovered from affiliated authorships. The originating
  work and IDs are retained in `people.yml` under `publication_identity_sources`. Reported ORCIDs remain separate from
  confirmed ORCIDs; conflicting IDs are retained for review and are not used as profile links. Google Scholar profile
  IDs come from explicit profile links, never from a name-based Scholar search URL.

**Former staff and continuing collaborations.**
All people in the CDS staff page’s *Previous staff* section are kept as former staff, including those whose
departure date is unknown. Every weekly sync reviews them against the publication collection. A paper with an
identified current CDS coauthor can establish a unique full-first-and-last-name match and record observed name
variants. The review covers every former person; no match means *no evidence in this collection*, not that they
have stopped publishing.

Collaborations in the last 24 months renew follow-up for another 24 months from the latest paper. This is separate
from the original departure grace period. Follow-up searches collect their papers with current CDS coauthors,
without importing their entire subsequent career. They remain labelled **Former staff** in the researcher list and
profile panel; the hero’s member count includes current staff only. The date window is configurable under
`former_staff.recent_collaboration_months`. Actual departure dates are never inferred from publication dates.

Run `python -m pubpulse review-former` to refresh the audit in `data/former_staff_review.json`. A saved staff-page
snapshot can be imported with `--staff-snapshot <file>`. `discover-identifiers --former` searches missing profiles
across all alumni; `--recent-former` prioritises those with recent group collaborations. Both retain source evidence
and respect the search budget. The weekly workflow runs the roster review and a bounded all-former profile pass
before the regular identifier and publication syncs. Newly observed collaborations reopen identifier checks.

**Automatic discovery of missing profiles.**
The scheduled weekly run searches all tracked researchers with a missing ORCID or Google Scholar profile, without
person-specific rules. It searches the public ORCID registry (including shared DOI queries for common names), follows
the full known Scholar coauthor lists and searches the web for actual Scholar profile URLs. When a full-name search
finds no Scholar profile, a second query uses first/last names and known coauthors. Candidates must have the same
full first and last name, plus a shared publication with a known CDS coauthor, two known Scholar coauthors, or one
known Scholar coauthor and matching institution. An ORCID record may also link directly to a verified Scholar profile. Names and affiliations alone
are insufficient. Multiple supported profiles stay in the report for review.

Run `python -m pubpulse discover-identifiers --dry-run` to inspect proposals in `out/`, or omit `--dry-run` to apply
verified matches. `--only <slug>`, `--max-searches <n>` and `--force` control a run. Evidence, source URLs, shared papers,
known coauthors and unresolved candidates are saved in `data/identifier_discovery.json` and accepted evidence in
`people.yml`. Discovered ORCIDs remain separate from supplied ORCIDs, and do not relax affiliation checks when
collecting papers. Existing supplied profile IDs are preserved. Negative results and provider responses are cached
for 30 days. A configurable SerpAPI search cap preserves quota for the monthly publication cross-check.
- Verified means the authorship on that paper mentions Maastro, GROW, Clinical Data Science or Medical Data Works.
  GROW spans many departments: it verifies only when the affiliation names no other department, so "Department of
  Precision Medicine, GROW" or "Radiology and Nuclear Medicine, GROW" is another affiliation.
  "Maastricht University" alone is deliberately not enough. Every paper shows, per group author: verified, unspecific
  (only a bare Maastricht University / MUMC+ / Radiation Oncology), other affiliation, or no affiliation data. Papers are not checked by hand. Set `affiliation_policy: require` in `config.yml` to drop
  papers without a verified group author.

**Papers listing our people with another affiliation only are left out.**
When OpenAlex lists every group member on a paper with another department or institution only (e.g. IKNL, KU Leuven,
MUMC+ Surgery, The Christie), the paper is not collected: it is not group work, or it belongs to a namesake whom
OpenAlex merged into the same author record. A missing affiliation, or a bare "Maastricht University" / "University of
Maastricht" / MUMC+, is not another affiliation: those papers stay. Left-out papers are listed per run under
`other_affiliation_only` in `data/runs.json`; a maintainer brings one back with `confirm:` in `overrides.yml`.

**After that, a name alone is not enough for that person (identity check).**
Once a paper lists someone only outside Maastricht, their OpenAlex record evidently also holds work from elsewhere: a
namesake (Ananya Choudhury at The Christie) or their own job elsewhere (IKNL, KU Leuven). From then on, pubpulse adds
`identity_check` to that person in `people.yml`, and takes their papers that carry no affiliation at all only with
evidence that the paper is theirs: a group affiliation (a bare Maastricht University or MUMC+ is enough), another group
member among the authors, the paper on their own ORCID record (read at every run), or on their Google Scholar profile
(read by the monthly Scholar check). A maintainer can also set `identity_check: true` by hand after a namesake is
reported. The cost: a new paper of such a person without affiliation or group co-author appears only once it is on
their ORCID record or Scholar profile (then as new in the next digest), or once a maintainer confirms it. Held papers
are listed per run under `identity_held` in `data/runs.json`.
For everyone else nothing is dropped, but the export (and the review sheet) has a column *Group authors linked by name
only*: papers where nothing but the name links the group author to the paper. That is where a new namesake shows up
first.

**Initials-only authors are linked when the affiliation is ours.** Abstracts often list authors as "Fijten R", and
OpenAlex then makes a new author record without an ORCID, so the paper would not reach that person. When such an
authorship carries a group affiliation (Maastro, GROW, CDS) and the surname with first initial fits exactly one person
in `people.yml` (and no full first name on it contradicts: "Jie Zhou" is not Jikai Zhou), it is theirs. Such a record
is never used to search for more papers.

**ESTRO abstracts are abstracts.** OpenAlex calls the abstracts in the Radiotherapy & Oncology supplement "article";
pubpulse types an article starting on a supplement page (S2857) as a conference abstract, like abstracts with a
number in the title ("41P …"). OpenAlex's type "other" in a journal is a conference abstract too (the abstracts in
Patient Education and Counseling).

**A paper is not mine (same name, different person).**
A maintainer puts its OpenAlex id (the `W…` shown under the paper) in [`overrides.yml`](overrides.yml) under `reject:`. If it keeps happening, ask a maintainer to set your `openalex_id` in
`people.yml`, or add your ORCID to the staff profile.

**I want the digest / to stop it.**
On the website, choose **Join the mailing list** or **Get the weekly digest**. If self-service signup is
configured, follow the link and complete the list provider’s joining steps. Otherwise, ask a CDS group maintainer to
add your email address to the group mailing list. The digest arrives on Mondays, only when there are new papers; in
the sign-up form you can choose the monthly edition instead (or both).
To leave, use the website’s **Unsubscribe** link when available, or contact a maintainer.

**How do I export my publications (thesis, CV)?**
On the website, select yourself under *Researchers*, then use **Export** above the list. For everything pubpulse has
on you, choose *All papers* and *Include preprints* first; the menu says how many of your papers the current filters
leave out. Formats: **Word** (.docx, a numbered publication list per type: journal articles, reviews, conference
papers and abstracts, book chapters, preprints, datasets; Vancouver style, your name in bold), **Copy list** (the same
list on the clipboard; pasting into Word or an e-mail keeps the headings, bold and italics), **RIS** (import into
EndNote, Zotero or Mendeley) and **BibTeX** (LaTeX). The export covers only what pubpulse
collects: papers from 2024 onwards, from OpenAlex. Check every reference against the published version; for older
papers, export from ORCID or Google Scholar.

**Can I follow the RSS feed?**
Yes, but not in most Outlooks any more: the new Outlook for Windows and Outlook for Mac have no RSS support; only
classic Outlook for Windows still has *RSS Feeds → Add a New RSS Feed*. Alternatives: a free reader such as
NetNewsWire (Mac), Feedly or Inoreader; Thunderbird; or in Teams, *Workflows → "Post to a channel when an RSS feed is
published"* with the feed link, which posts every new paper to a channel without any secret.

**Refresh now instead of waiting for Monday.**
Go to [Actions → weekly](https://github.com/MaastrichtU-CDS/pubpulse/actions/workflows/weekly.yml) → *Run workflow*.
This refreshes everything and updates the digest preview; it does not send mail unless you tick *send_now*.

## For maintainers

### Files you may edit

| File | What |
| --- | --- |
| `config.yml` | group name, site URL, `since_year`, `track_sections` for active staff, former-staff collaboration window, institution keywords, `affiliation_policy` (`flag` or `require`) |
| `overrides.yml` | corrections per paper (`reject:` a wrongly attributed paper, `confirm:` a missed one) |
| `people.yml` | refreshed from the staff page on every run. Hand-edited fields that are never overwritten: `openalex_id` (one id, or a list when OpenAlex split a person into several records), `orcid` (when the staff page has none), `exclude: true`, `notes`. To track someone who is not on the staff page, add an entry with `source: manual`. People who disappear from the page get an `active_until` date; they are still tracked for `departed_grace_months` (papers in the pipeline), but only papers with a verified group affiliation count. Their earlier papers stay on the site. |
| `data/former_staff_review.json` | audit of every former staff member: shared papers, current coauthors, last collaboration, profile identifiers and follow-up status. A person without evidence remains explicitly unconfirmed. |

Edit either file in the GitHub web editor and commit to `main`; the workflow runs automatically on that commit.

### Secrets (Settings → Secrets and variables → Actions)

| Secret | Purpose |
| --- | --- |
| `OPENALEX_API_KEY` | free key from https://openalex.org/settings/api. Strongly recommended: without it OpenAlex shares one small daily budget per IP address (GitHub's runners share addresses) |
| `OPENALEX_MAILTO` | optional contact address sent to OpenAlex and the university staff pages; keep it out of `config.yml`, which is public |
| `GMAIL_USER` | Gmail address the digest is sent from |
| `GMAIL_APP_PASSWORD` | a Gmail [app password](https://myaccount.google.com/apppasswords) (needs 2-step verification on that account) |
| `DIGEST_TO` | test recipient(s) only: used solely by manual runs with *force_notify* ticked; real sends go to the Brevo list |
| `SUBSCRIBERS_KEY` | the SECRET printed by the Apps Script `setup` (see mailing list section) |
| `BREVO_API_KEY` | Brevo API key: subscriber list + weekly campaign (see mailing list section) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | optional: any other SMTP relay instead of Gmail (e.g. Brevo free tier: `smtp-relay.brevo.com`, port 587, your Brevo login + SMTP key, a verified sender address) |
| `TEAMS_WEBHOOK_URL` | URL from a Teams *Workflows* flow "Post to a channel when a webhook request is received" |

A notification channel whose secret is missing is simply skipped; the site and feed always update.

### Mailing list with subscribe / unsubscribe (website form)

Self-service, no maintainer involved. The list lives in **Brevo** (the same account that sends the mail):

- **Sign-up form** on the website (inside the "Get the weekly digest" dialog): Brevo's hosted form with double opt-in.
- **Unsubscribe**: Brevo puts an unsubscribe link at the bottom of every digest, because the digest is sent as a Brevo
  *campaign* to the list "pubpulse weekly" (created automatically on the first send).
- **Monthly edition**: sent as a campaign to the list "pubpulse monthly" (`digest.brevo_monthly_list_name`) on the
  first Monday of the month. pubpulse does not create this list: nothing is sent until it exists in Brevo.
- **Monthly edition without unsubscribe link** (optional, secret `MONTHLY_TO`, comma-separated): fixed addresses,
  for example a secretariat that forwards the issue within the team, get the monthly edition on the same day with
  the unsubscribe link left out. A Brevo campaign always carries that link, so this copy goes through Brevo's SMTP
  relay (`SMTP_*` secrets) instead. It is sent even while the monthly list has no subscribers. Test or one-off:
  `python -m pubpulse build && python -m pubpulse send-monthly-copy --to you@example.org`. Use it for internal
  addresses only: people who signed up themselves keep the campaign with the link.
- **Fixed recipients** (optional, `DIGEST_TO`) still get the digest over plain SMTP.

One-time setup in Brevo (about 5 minutes):

1. *Settings → SMTP & API → API keys → Generate a new API key* → GitHub secret `BREVO_API_KEY` (and `.env` locally).
2. *Contacts → Forms → Create a subscription form*: field "Email" only; in *List* choose (or create) **pubpulse weekly**;
   switch on **double opt-in**; finish. Under *Share* copy the **form link**.
   For the monthly edition: create the list **pubpulse monthly**, and in the form let contacts choose the list
   (weekly, monthly). Check what Brevo's unsubscribe link does: by default it may unsubscribe a contact from all
   campaigns, not one list; a custom unsubscribe page per list avoids that.
3. `config.yml` → `digest.subscribe_form_url:` = that link. Commit; the form appears in the website dialog.
4. Make sure the sender address (`SMTP_FROM`) is a *verified sender* in Brevo (*Senders & IP*).

Note: Brevo's free plan adds a small Brevo footer to campaigns and allows 300 mails a day; new accounts may be asked
to validate before the first larger campaign. (An alternative backend, Google Apps Script + Sheet in
[appsscript/Code.gs](appsscript/Code.gs), is kept for reference and selected with `digest.subscribe_endpoint`.)

To test delivery without waiting for a new paper: *Actions → weekly → Run workflow* and tick *force_notify*.

### Authorship statistics and groups

The website's *Authorship statistics* panel counts, over the current filters, per person: papers, first author,
senior author (last or second-to-last, where supervisors usually sit) and other positions, and per group: papers with a
member, papers with a member as first or as senior author. Consortium papers (20 or more authors) are counted but left
out of the position percentages, since a middle position there says little. Positions come from the author order in
OpenAlex; equal-contribution (shared first/last) authorship is not recorded there.

**Journal impact.** Every journal paper shows the journal's *2-year mean citedness* from OpenAlex: citations in
the last year to the journal's papers of the two years before, per paper. It is calculated like the Journal Impact
Factor but on open data (CC0), so values differ somewhat from Clarivate's JIF, which is licensed and may not be
published on a public website. Only journals get a value (not repositories, preprint servers, books or conferences).
The list can be sorted by it, and the statistics show the median per person and group. Values are cached per journal
for 30 days in `data/sources.json`.

**Maastricht University Pure (CRIS).** The Pure portal (cris.maastrichtuniversity.nl) holds validated UM output, but
its robots.txt disallows automated reading of the RSS feeds, and the Pure web-service API needs a key from the Library
Pure team. With such a key, Pure could serve as an extra, validated affiliation source; ask the Library
(https://library.maastrichtuniversity.nl/research/evaluating-research/cris-support/#Pure-contact).

**Default view.** The website (headline numbers, list, statistics) and the newsletter both use the team-window rule:
papers where a group author has a verified Maastro / GROW / Clinical Data Science / Medical Data Works affiliation, or a
team member with no affiliation listed in OpenAlex, or that were confirmed by hand (`site.default_view` in config.yml).
An affiliation that names nothing more specific than "Maastricht University", "MUMC+" or "Department of Radiation
Oncology" is not verified, but it is no other affiliation either: it counts like none listed. Papers that list every
team member with another department or institution only are not collected at all; papers led by another group
are marked, can be left out with a filter (off by default) and get a newsletter section of their own. *Verified affiliation only* remains as a
stricter filter.

**Senior vs non-senior needs no upkeep.** It follows each person's role on the CDS staff page: professors,
researchers and postdocs (including visiting researchers) are senior; PhD students, interns and support staff are not.
Everyone who left the staff page is grouped as *former staff*. Roles are also
normalised for display ("Former PhD Student", "Phd student" → *PhD student*; "Management Assistent" → *Management
assistant*). The rule lives in `pubpulse/groups.py` (`SENIOR_ROLES`).

### Digest preview and archive

`digest.html` on the website shows the mail as the next Monday run would send it right now: papers found by the daily
refreshes since the last digest (`data/pending.json`). Every digest that actually went out is kept in `data/digests/`
and listed under the preview, with the papers it announced (`<date>.json`). `digest-monthly.html` does the same for
the monthly edition: the weekly newsletters of the previous month, one section per week, rebuilt from the current data
(so later corrections apply); sent issues are kept in `data/digests/monthly/`. The newsletter lists only papers that are new since the last issue and published in
the last `digest.recent_days` (120); older papers that only now got linked to a member (a newly identified person, late
indexing) are left out, they just appear on the website. Each paper gets its LinkedIn card image, headline and short
text when a draft exists (needs `ANTHROPIC_API_KEY`), otherwise the title and the opening of the abstract. Mail goes out on the Monday schedule only; push-triggered runs and the Tue–Fri refreshes queue.

### Social posts: the social post studio

[Social post studio](https://maastrichtu-cds.github.io/pubpulse/social.html) (*Social posts* in the menu): a page for
making a LinkedIn post for a paper, in three steps, without connecting an account or entering API keys in pubpulse.

1. **Choose the paper**: use its LinkedIn post link in the publication overview, or paste a DOI. Papers outside pubpulse are looked up live in OpenAlex,
   and CDS authors are recognised by their OpenAlex id or ORCID.
2. **Create a draft**: *Copy prompt* copies the writing guidelines and selected paper, with a JSON-only output contract
   for `post`, `comment` and `short`. Paste it into ChatGPT or another AI chat, copy the complete reply, then
   choose *Paste & import*. If clipboard access is unavailable, open *Or paste the JSON manually* and paste it there.
   The importer accepts raw or fenced JSON and validates all three fields before replacing the draft (a `headline` in
   an older reply is ignored). The studio puts "New publication: <original title>" above the imported post.
3. **Edit and export**: separate *Post text* and *Card image* tabs keep the controls compact, alongside a live preview.
   Copy the post and first comment, then copy or download the 1200 × 627 PNG card. A short version for other channels
   is available under the post editor. Optional photos stay in the current browser tab.
4. **Co-author review**: *Copy review link* (under the preview) gives a link like `social.html?id=W…#draft=…` that opens
   the paper with this post, first comment, short version and card text filled in. Co-authors can edit and send back
   their own link. The draft is deflate-compressed into the `#fragment`, which browsers never send to the server, so
   nothing is stored and no account is needed; anyone holding the link can read the draft. Photos are not included.

Studio edits are not stored. Papers with a pipeline draft start from it. Publication rows link to the studio.
Preprints and datasets are not posted.

**Writing rules** (`SYSTEM_PROMPT` in pubpulse/social.py, shared by the pipeline and the studio): the post is an advert
for the paper (no limitations), but every statement must be true to the abstract. The headline restates the abstract's
own conclusion and never adds impact, adoption, "now" or causality the abstract does not state; a proof of concept
stays a proof of concept. (Added after an author found a headline that overstated his paper.) The paper title is never
rewritten: authors objected to edited titles, so the card shows the original title and every post opens with
"New publication: <original title>", added in code (`with_title`), not by the model. The pipeline's headline is used
only in the newsletter.

### Social posts: what goes where (design decisions)

- **Card image**: the paper's original title (up to five lines; the font shrinks for long titles), a proof line
  "Published in <journal> · <year>", all authors alike (a long list becomes the first author and the CDS authors "and
  colleagues", so co-authors elsewhere are happy to share it), and quiet branding (eyebrow, emblem watermark,
  footer logos). No DOI on the card. (Until November 2026 the card carried a catchy headline instead; authors preferred
  their own title.)
- **Post text**: opens with "New publication: <original title>" (bold on LinkedIn), then an advert for the paper: the finding, the authors second (everyone up to six authors; for a longer list the first author, the CDS authors and the last author "and colleagues"), what/why in plain words, an invitation to read (no limitations),
  the journal last. No links in the body (LinkedIn reduces reach of posts with external links).
- **First comment**: the full paper title, the DOI and the open-access link. That is where readers look things up.
- **Which papers**: counted journal articles and reviews with an abstract of at least 80 words (shorter ones are
  teasers or repository descriptions). `python -m pubpulse social-draft --person <slug>` drafts all of one member's papers.
- **Figure** (only CC BY papers): the one that shows the main finding, with a plain-language caption; methods figures are
  rejected. Figure first, card second when both exist.

### Maastro divisions page (all Maastro publications)

[Divisions](https://maastrichtu-cds.github.io/pubpulse/divisions.html): every Maastro paper, per research division, for
Maastro-wide reporting, with a division filter (by leader), a year filter and a CSV download. The main page stays the
CDS overview: this page never feeds the CDS counts, statistics, newsletter or social posts.
`python -m pubpulse divisions` (weekly workflow, after the sync) writes `data/divisions.json`.

- **Scope**: every paper since `since_year` where any author lists Maastro: OpenAlex's institution record
  (`maastro_institution`) or "maastro" in the affiliation text. Both are queried, because OpenAlex links only about
  half of the Maastro papers to the institution record. Added to that: papers where a division leader lists a Maastricht
  affiliation (`division_keywords`: Maastro, GROW or Maastricht radiation oncology; hospital departments such as
  Maastricht UMC+ radiology do not count), whoever else is on them.
- **Divisions**: a paper counts for Clinical Data Science (`cds: true`) when anyone tracked by pubpulse is on it
  (papers another group led can be left out with the option above the table, off by default; see *The team-window
  rule*), and for another division when its
  leader is. Papers with neither are shown as *division not identified*, with first and last
  author, so they can be traced. Leaders are listed by hand in `config.yml` → `maastro_divisions`, with their ORCID:
  maastro.nl refuses automated reading, so update the list when a division gets a new leader.
- **Led by**: the last author leads a paper; on another group's paper with a CDS member as last author, that group's
  lead does (and the lead's division is credited). *Maastricht-led* means the last author lists Maastro or a
  `division_keywords` affiliation; the rest are collaborations led from outside Maastricht. Papers are labelled with
  their leader when that is a division leader, or anyone who is Maastricht-listed last author on at least
  `frequent_leader_min_papers` papers (found automatically, grouped by first name + surname). The page lists these
  frequent leaders with how many of their papers have no division, so they can be traced to one; "Led by" is also a
  filter.
- **Deduplication**: works are keyed by OpenAlex id across all queries; a paper credited to several divisions counts in
  each row and once in the Maastro total; a preprint whose published version is also there is dropped (matched by
  title); conference abstracts in journal supplements count as conference output (same rule as the CDS data).
- **Failures**: if any OpenAlex request fails, last week's `divisions.json` is kept as it is (an incomplete set would
  undercount). The workflow step may fail without stopping the CDS run.
- Budget: about 10–20 requests per run (two Maastro queries of 4–5 pages, one or two pages per leader).

### Google Scholar cross-check (monthly)

Scholar has no API and forbids scraping, so pubpulse never imports from it. Once a month (and on demand via
*Actions → scholar-check*) the profiles of people with a Scholar link on the staff page are read through
[SerpAPI](https://serpapi.com) (free plan: 250 searches/month; one search per 100 papers per profile) and compared with
pubpulse. Papers that are on Scholar but not in pubpulse show up on the website and in the digest as "possibly missing",
with the person's name. Typical causes: the publisher did not send the author's ORCID (fix: add the paper in the ORCID
record, OpenAlex follows), or grey literature OpenAlex does not index (nothing to do). Secret: `SERPAPI_KEY`.

### Status, limitations and open decisions (background)

pubpulse is a first setup. Everything it shows is produced by simple rules, not by a person checking each paper:

- **Who is a member** comes from scraping the group's staff page; identities come from ORCIDs on the profiles or, for
  people without one, from a name match with a group affiliation.
- **What counts** follows the team-window rule: current members' papers count with a verified group affiliation or
  with no affiliation listed (papers listing them with another institution only are left out), former members' papers only with a verified
  group affiliation. People whose OpenAlex record also holds papers from another institution (a namesake, or another
  job) are under an identity check: their papers without any affiliation need a group co-author or a place on their own
  ORCID record or Scholar profile.

Known limits of this logic, discussed internally:

- An affiliation rule cannot be right for everyone. Some members publish with several affiliations at once, so "team
  member = no check" over-counts for them and "always check" under-counts for others; a wrong paper is
  rejected one by one.
- Only a manual check per paper would be watertight; the group decided not to do that.

So the website and the newsletter carry a **disclaimer**: the numbers are automated, not manually verified, and
contain mistakes. Treat the overview as internal and indicative, not as a reporting figure.

### The team-window rule

A paper counts when a group author has a verified group affiliation, or when a group member was in the team at
publication time and OpenAlex lists no affiliation for them. A paper listing every group member with another
institution only (for example a second appointment elsewhere) is left out; confirm such a paper by hand if it should
count. Former staff count
only with a verified group affiliation. Papers you never want counted: `reject:`.

**Led by another group (a label, not a filter).** Some counted papers were led by another group. They are marked
(`other_group` = that group's lead) and count like any other paper; nothing is hidden by default. Two kinds:

- *Another Maastricht group:* a lead of another Maastricht group is on the paper, anywhere in the author list. A lead
  is someone outside CDS who is last author with Maastro or GROW on this paper or on any other paper in the archive
  (papers confirmed by hand excepted). A CDS member as last author does not change this: with another group's lead
  among the authors it is that group's paper.
- *Led from outside Maastricht:* the last author is listed with no Maastricht affiliation (`author_match_keywords`,
  Maastro, GROW) and no CDS member is first or last author, so the group's part is a middle authorship. A last author
  with no affiliation on record is not treated as outside.

Never marked: a paper with a CDS member as first author, with a CDS professor (role "Professor" on the staff page) on
it, or confirmed by hand. Where the mark shows: the website has a filter *Leave out papers led by another group* and
the divisions page an option to leave them out of Clinical Data Science, both off by default; a marked paper carries a
"led by another group" tag; the newsletter lists them compactly under *Also by team members, led by another group*;
the post studio shows a reminder that another group led the paper. That is the whole rule; there are no
exceptions by name.

"In the team" means on the staff page; someone who left counts up to the day they were last seen there plus the
grace period (`departed_grace_months`). No membership dates are configured anywhere: a paper from before someone
joined, or otherwise not CDS work, is one line under `reject:`. People matched by name only (no ORCID) need a verified
affiliation, because their identity is uncertain. The website, digest and LinkedIn drafts use "counted"; "verified
affiliation only" remains as a stricter filter.

### How a run works

```
staff page ──► 0. people   scrape staff page → merge into people.yml (new/left people, ORCIDs, roles)
               1. sync     OpenAlex works per person since `since_year`; one record per paper even with several group
                           authors; affiliation check per group author; diff against data/publications.json
               2. commit   people.yml + data/ (publications.json, runs.json, feed.xml)
               3. deploy   dist/ → GitHub Pages
               4. notify   if new papers: email (Gmail SMTP) + Teams card
```

The very first run is a *baseline*: everything is recorded, nothing is announced. From then on only papers that were
not in `data/publications.json` before count as new, no matter their publication date (late indexing is common).

### Run locally

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
python -m pubpulse sync --dry-run     # writes out/publications.json, out/people.yml; touches nothing else
python -m pubpulse sync               # updates people.yml and data/
python -m pubpulse build              # dist/ (site), data/feed.xml, out/digest.html, out/teams.json
python -m http.server -d dist 8000    # open http://localhost:8000
pytest
node --test tests/social-editor.test.cjs  # social prompt and JSON-import checks
node --test tests/references.test.cjs     # Word / RIS / BibTeX export checks
```

### Why OpenAlex and not ORCID or Google Scholar

ORCID records are only as complete as each person keeps them; OpenAlex merges Crossref, PubMed, ORCID, arXiv/medRxiv
and more, and is queried *by* ORCID, so ORCID stays the identity key. Google Scholar has no API and forbids automated
access. OpenAlex is free, needs no key and its data is CC0.
