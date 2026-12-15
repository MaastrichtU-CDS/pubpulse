/* pubpulse share editor: LinkedIn post text, first comment and card image, edited in the browser. Nothing is stored.
   Used by the social post studio (social.html). A "paper" is a plain object:
   { id, title, journal, publication_date, type, link, oa_url, authors, author_count, group_authors, abstract }. */
(() => {
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const FOLD = 210; // characters LinkedIn shows before "…see more" on desktop

  // LinkedIn has no text formatting; "bold" is done with Unicode sans-serif bold letters. Used for the first paragraph.
  function boldUnicode(s) {
    const map = (c) => {
      const code = c.codePointAt(0);
      if (code >= 65 && code <= 90) return String.fromCodePoint(0x1d5d4 + code - 65);
      if (code >= 97 && code <= 122) return String.fromCodePoint(0x1d5ee + code - 97);
      if (code >= 48 && code <= 57) return String.fromCodePoint(0x1d7ec + code - 48);
      return c;
    };
    return Array.from(s).map(map).join("");
  }
  function linkedinText(post) {
    const paras = post.trim().split(/\n\s*\n/);
    if (!paras.length) return post;
    paras[0] = boldUnicode(paras[0]);
    return paras.join("\n\n");
  }

  function previewParas(post) {
    let seen = 0;
    return post.trim().split(/\n\s*\n/).map((p, i) => {
      const cls = i === 0 ? "li-hook" : seen > FOLD ? "li-fold" : "";
      seen += p.length + 2;
      return `<p class="${cls}">${esc(p)}</p>`;
    }).join("");
  }

  // Only what the post needs; the writing rules come first (pubpulse/social.py CHAT_PROMPT).
  function paperMessage(p) {
    return [
      `Title: ${p.title}`,
      `Journal: ${p.journal || "unknown"}`,
      `Published: ${p.publication_date || "unknown"}`,
      `Group authors: ${(p.group_authors || []).join(", ") || "none listed"}`,
      `Credit line: ${creditLine(p) || "none: leave that line out"}`,
      `DOI link: ${p.link}`,
      ...(p.oa_url && !sameLink(p.oa_url, p.link) ? [`Open-access link: ${p.oa_url}`] : []),
      "",
      "Abstract:",
      p.abstract || MISSING_ABSTRACT,
    ].join("\n");
  }
  // A paper without an abstract on record (paywalled conference abstracts, mostly): the person pastes it in the studio or
  // attaches the PDF in the chat, and the prompt tells the chat to ask for it rather than write from the title.
  const MISSING_ABSTRACT = "(none on record: use the attached PDF if there is one; otherwise ask me to paste the abstract or attach the PDF, give me the DOI link above as a clickable URL, and write nothing yet)";

  // The card shows the paper's own title, so a reply needs no headline (one in an older reply is ignored).
  const ANSWER_FIELDS = ["post", "comment", "short"];
  const NEW_PUBLICATION = "New publication: ";
  // Every post opens with "New publication: <original title>", added here and never by the chat, so the title is never
  // rewritten. Same rule as pubpulse/social.py with_title().
  function withTitle(post, title) {
    const text = String(post || "").trim();
    if (!title || text.toLowerCase().startsWith(NEW_PUBLICATION.trim().toLowerCase())) return text;
    return `${NEW_PUBLICATION}${String(title).trim()}\n\n${text}`;
  }
  // Used only if the site data did not bring the shared instructions.
  const FALLBACK_PROMPT = [
    "Write a faithful, plain-language LinkedIn post (110 to 170 words, no links) about the research paper below, a first comment with the title and links, and a two-sentence short version with the DOI link. Use only facts from the abstract. The post is published under the line \"New publication: <paper title>\", which is added automatically: do not write it and do not rephrase the title.",
    "",
    "Reply with one JSON code block and nothing else:",
    '```json\n{"post": "...", "comment": "...", "short": "..."}\n```',
  ].join("\n");

  function buildPrompt(paper, instructions = "") {
    return [String(instructions || FALLBACK_PROMPT).trim(), "", "PAPER", paperMessage(paper)].join("\n");
  }

  function validateAnswer(value) {
    if (!value || typeof value !== "object" || Array.isArray(value)) return null;
    if (ANSWER_FIELDS.some(key => typeof value[key] !== "string" || !value[key].trim())) return null;
    return Object.fromEntries(ANSWER_FIELDS.map(key => [key, value[key].trim()]));
  }

  // Repair literal control characters only inside JSON strings. Pretty-printing outside strings is preserved.
  function escapeStringControls(text) {
    let result = "", quoted = false, escaped = false;
    for (const char of text) {
      if (quoted && !escaped && char.charCodeAt(0) < 32) {
        result += JSON.stringify(char).slice(1, -1);
        continue;
      }
      result += char;
      if (escaped) escaped = false;
      else if (quoted && char === "\\") escaped = true;
      else if (char === '"') quoted = !quoted;
    }
    return result;
  }

  function jsonObjects(text) {
    const objects = [];
    let start = -1, depth = 0, quoted = false, escaped = false;
    for (let i = 0; i < text.length; i++) {
      const char = text[i];
      if (!depth) {
        if (char === "{") { start = i; depth = 1; quoted = false; escaped = false; }
        continue;
      }
      if (escaped) { escaped = false; continue; }
      if (quoted && char === "\\") { escaped = true; continue; }
      if (char === '"') { quoted = !quoted; continue; }
      if (quoted) continue;
      if (char === "{") depth++;
      if (char === "}" && !--depth) objects.push(text.slice(start, i + 1));
    }
    return objects;
  }

  function parseAnswer(text) {
    const t = String(text || "").trim();
    const primary = t.replace(/^```(?:json)?\s*([\s\S]*?)\s*```$/i, "$1").trim();
    for (const candidate of [primary, escapeStringControls(primary)]) {
      try { return validateAnswer(JSON.parse(candidate)); }
      catch { /* A copied chat message may contain prose around the JSON. */ }
    }
    const fenced = [...t.matchAll(/```(?:json)?\s*([\s\S]*?)```/gi)].map(match => match[1]);
    const candidates = [t, ...fenced.reverse(), ...jsonObjects(t).reverse()];
    for (const raw of new Set(candidates)) {
      for (const candidate of [raw, escapeStringControls(raw)]) {
        try {
          const answer = validateAnswer(JSON.parse(candidate));
          if (answer) return answer;
        } catch { /* Try the next complete JSON object. */ }
      }
    }
    // Keep replies made with earlier versions of the prompt importable.
    const section = name => (t.match(new RegExp("###\\s*" + name + "\\s*\\n([\\s\\S]*?)(?=\\n###|$)", "i")) || [])[1]?.trim();
    return validateAnswer(Object.fromEntries(ANSWER_FIELDS.map(key => [key, section(key)])));
  }

  // Review links: the draft travels in the link's #fragment, which browsers never send to the server, so nothing is
  // stored anywhere. Deflate keeps a full post near 1,500 characters; "j" marks uncompressed JSON for old browsers.
  const SHARE_KEYS = { headline: "h", post: "p", comment: "c", short: "s", proof: "r", byline: "b" };
  const SHARE_MAX = 6000; // characters per field, far above LinkedIn's 3,000
  const toB64u = bytes => {
    let bin = "";
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  };
  const fromB64u = text => Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
  const pipeBytes = (bytes, stream) => new Response(new Blob([bytes]).stream().pipeThrough(stream)).arrayBuffer().then(b => new Uint8Array(b));

  async function encodeDraft(values) {
    const short = Object.fromEntries(Object.entries(SHARE_KEYS).filter(([key]) => values[key]).map(([key, k]) => [k, String(values[key])]));
    const bytes = new TextEncoder().encode(JSON.stringify(short));
    if (typeof CompressionStream !== "function") return "j" + toB64u(bytes);
    return "z" + toB64u(await pipeBytes(bytes, new CompressionStream("deflate-raw")));
  }

  // Returns the draft fields, or null for a damaged or foreign link. The text only ever goes into form fields and
  // escaped preview HTML.
  async function decodeDraft(code) {
    try {
      const text = String(code || "").trim();
      let bytes = fromB64u(text.slice(1));
      if (text[0] === "z") bytes = await pipeBytes(bytes, new DecompressionStream("deflate-raw"));
      else if (text[0] !== "j") return null;
      const raw = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
      if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
      const draft = {};
      for (const [key, k] of Object.entries(SHARE_KEYS)) {
        if (raw[k] === undefined) continue;
        if (typeof raw[k] !== "string" || raw[k].length > SHARE_MAX) return null;
        draft[key] = raw[k];
      }
      return draft.post ? draft : null;
    } catch {
      return null;
    }
  }

  const list = xs => xs.length > 1 ? xs.slice(0, -1).join(", ") + " and " + xs[xs.length - 1] : xs[0] || "";

  // Authors on the card: everyone in paper order, all alike; the CDS flag decides who stays in a shortened list.
  // Same rules as pubpulse/images.py.
  const foldName = t => String(t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9 ]/g, "");
  // OpenAlex sometimes gives "Damman O" (surname, initials): show "O. Damman".
  function tidyAuthor(name) {
    const m = String(name || "").trim().match(/^(.*\S)\s+([A-Z]{1,3})\.?$/);
    return m && /[a-z]/.test(m[1]) ? `${m[2].split("").join(". ")}. ${m[1]}` : String(name || "").trim();
  }
  function cardAuthors(paper) {
    const out = (paper.card_authors || []).map(a => ({ name: a.cds ? a.name : tidyAuthor(a.name), cds: !!a.cds }));
    for (const name of paper.group_authors || []) {
      if (out.some(a => a.cds && a.name === name)) continue;
      const surname = foldName(name).split(" ").pop();
      const hit = out.findIndex(a => !a.cds && surname && foldName(a.name).split(" ").includes(surname));
      if (hit >= 0) out[hit] = { name, cds: true }; else out.push({ name, cds: true });
    }
    return out;
  }
  // The post names every author of a paper with at most this many; a longer list keeps the first author, the CDS authors
  // and the last author "and colleagues". Naming only the group authors credited a middle author for work others led.
  // Same rule as pubpulse/social.py credit_authors().
  const CREDIT_ALL_UP_TO = 6;
  const AUTHOR_LIST_CAP = 100; // OpenAlex list results stop at 100 authors: the last one on record is then not the last author
  function creditAuthors(paper) {
    const authors = cardAuthors(paper);
    const listed = (paper.card_authors || []).length;
    const total = Math.max(paper.author_count || 0, listed);
    const complete = listed === total && listed < AUTHOR_LIST_CAP;
    if (complete && total <= CREDIT_ALL_UP_TO) return { names: authors.map(a => a.name), colleagues: false };
    const names = authors.filter((a, i) => i === 0 || a.cds || (complete && i === listed - 1)).map(a => a.name);
    return { names, colleagues: names.length < Math.max(total, authors.length) };
  }
  // "Work by A, B and C." or "Work by A, B and colleagues."; empty when no author is on record.
  function creditLine(paper) {
    const { names, colleagues } = creditAuthors(paper);
    if (!names.length) return "";
    return `Work by ${colleagues ? names.join(", ") + " and colleagues" : list(names)}.`;
  }
  // The same link twice is no second link (an open-access paper whose full text is the DOI itself).
  const linkKey = u => String(u || "").trim().toLowerCase().replace(/\/+$/, "").replace(/^https?:\/\//, "");
  const sameLink = (a, b) => !!a && !!b && linkKey(a) === linkKey(b);

  // Chunks of [text, highlighted] segments, joined by spaces when drawn: everyone if they fit, otherwise the first author
  // and the CDS authors (as many as fit) "and colleagues".
  function bylineChunks(people, fits, colleagues = false) {
    const chunks = (ps, coll) => {
      const out = ps.map(([name, hl], i) => {
        if (i === ps.length - 1 && !coll && i) return [["and ", false], [name, hl]];
        const comma = i < ps.length - 2 || (coll && i < ps.length - 1);
        return comma ? [[name, hl], [",", false]] : [[name, hl]];
      });
      if (coll) out.push([["and colleagues", false]]);
      return out;
    };
    if (!people.length) return [];
    const full = chunks(people, colleagues);
    if (fits(full)) return full;
    const keep = people.filter(([, hl], i) => i === 0 || hl);
    for (let k = keep.length; k >= 1; k--) { const c = chunks(keep.slice(0, k), true); if (fits(c)) return c; }
    return chunks(keep.slice(0, 1), true);
  }
  // The editable authors line back into people: "A, B and C" or "A, B and colleagues" (an old "With …" prefix is dropped).
  function parseByline(text, highlight) {
    const hl = new Set((highlight || []).map(foldName));
    const names = String(text || "").trim().replace(/^with\s+/i, "").split(/,\s*|\s+and\s+/).map(t => t.trim()).filter(Boolean);
    const colleagues = names.length > 1 && /^colleagues$/i.test(names[names.length - 1]);
    return { people: (colleagues ? names.slice(0, -1) : names).map(n => [n, hl.has(foldName(n))]), colleagues };
  }

  function seedFor(paper, draft, shared) {
    const seed = {
      post: withTitle(draft?.post || ["[The main finding in one plain sentence]", creditLine(paper) || "Work by [authors].", "[What was done, and why it matters.]", `Published in ${paper.journal || "[journal]"}.`, "#ClinicalDataScience #Maastro #MaastrichtUniversity"].join("\n\n"), paper.title),
      comment: draft?.comment || [paper.title, `Paper: ${paper.link}`, paper.oa_url && !sameLink(paper.oa_url, paper.link) ? `Full text: ${paper.oa_url}` : ""].filter(Boolean).join("\n"),
      short: draft?.short || "",
      headline: paper.title, // the original title, never rewritten
      proof: `Published in ${paper.journal || "a peer-reviewed journal"} · ${(paper.publication_date || "").slice(0, 4)}`.replace(/ · $/, ""),
      // a long list starts as what the card can show: first author and CDS authors "and colleagues"
      byline: ((authors) => authors.length > 12
        ? authors.filter((a, i) => i === 0 || a.cds).map(a => a.name).join(", ") + " and colleagues"
        : list(authors.map(a => a.name)))(cardAuthors(paper)),
    };
    for (const key of Object.keys(SHARE_KEYS)) if (typeof shared?.[key] === "string") seed[key] = shared[key];
    return seed;
  }

  function mount(box, paper, opts = {}) {
    const draft = opts.draft || null;
    const shared = opts.shared || null;
    const seed = seedFor(paper, draft, shared);
    const fig = draft?.figure?.path ? draft.figure : null;
    const ready = !!(draft?.post || shared);
    box.innerHTML = `
      <section class="se-step se-ai" aria-labelledby="se-draft-heading">
        <div class="se-step-heading"><h2 class="se-step-title" id="se-draft-heading"><span>2</span> ${ready ? "Your draft is ready" : "Let ChatGPT write a first version"}</h2></div>
        ${ready ? `<details class="se-redo"><summary>${shared ? "A colleague's version is below. Want a fresh one from ChatGPT?" : "We wrote a first version for you below. Want another one from ChatGPT?"}</summary>` : ""}
        <div class="se-ai-grid">
          <div class="se-prompt-action">
            <h3>Copy the prompt into ChatGPT</h3>
            <p>It already holds the paper and our writing rules. Paste it in a new chat and send.</p>
            ${paper.abstract ? "" : `<div class="se-abstract-box">
              <label class="se-label" for="se-abstract">We have no abstract for this paper <span>Paste it here, or add the PDF in ChatGPT</span></label>
              <p class="se-abstract-open"><a href="${esc(paper.link)}" target="_blank" rel="noopener">Open the paper to copy its abstract ↗</a></p>
              <textarea class="se-abstract" id="se-abstract" rows="4" placeholder="Paste the abstract here (optional)"></textarea>
            </div>`}
            <div class="se-action-row"><button type="button" class="button button-small button-dark" data-act="copy-prompt">Copy the prompt</button><a href="https://chatgpt.com/" target="_blank" rel="noopener" class="se-chat-link">Open ChatGPT ↗</a></div>
          </div>
          <div class="se-import-action">
            <h3>Bring the answer back</h3>
            <p>Click <i>Copy</i> on ChatGPT's answer, come back here and press the button.</p>
            <button type="button" class="button button-small button-dark" data-act="paste-import">Use ChatGPT's answer</button>
            <details class="se-manual"><summary>Button not working? Paste the answer yourself</summary>
              <label class="visually-hidden" for="se-answer">ChatGPT's answer</label>
              <textarea class="se-answer" id="se-answer" rows="5" spellcheck="false" aria-describedby="se-import-message" placeholder="Paste ChatGPT's answer here"></textarea>
              <button type="button" class="button button-small button-ghost" data-act="import">Use this answer</button>
            </details>
          </div>
        </div>
        ${ready ? "</details>" : ""}
        <p class="se-ai-msg" id="se-import-message" role="status" aria-live="polite"></p>
      </section>
      <section class="se-step se-waiting" aria-labelledby="se-waiting-heading"${ready ? " hidden" : ""}>
        <h2 class="se-step-title" id="se-waiting-heading"><span>3</span> Check, polish and post</h2>
        <p>Your post and its image appear here as soon as ChatGPT's answer is in. <button type="button" class="link" data-act="write-own">Rather write it yourself?</button></p>
      </section>
      <section class="se-step se-workspace" data-editor="post" aria-labelledby="se-editor-heading"${ready ? "" : " hidden"}>
        <div class="se-step-heading"><h2 class="se-step-title" id="se-editor-heading"><span>3</span> Check, polish and post</h2><span class="se-import-badge${shared ? " is-imported" : ""}">${shared ? "Shared for review" : draft?.post ? "Draft ready" : "Waiting for a draft"}</span></div>
        <div class="se-grid">
          <div class="se-edit">
            <div class="se-tabs" role="tablist" aria-label="Edit draft">
              <button type="button" role="tab" id="se-tab-post" aria-controls="se-panel-post" aria-selected="true" data-editor-tab="post">Text</button>
              <button type="button" role="tab" id="se-tab-card" aria-controls="se-panel-card" aria-selected="false" tabindex="-1" data-editor-tab="card">Image</button>
            </div>
            <div id="se-panel-post" role="tabpanel" aria-labelledby="se-tab-post">
              <label class="se-label" for="se-post">LinkedIn post</label>
              <textarea class="se-post se-field" id="se-post" rows="11" spellcheck="true"></textarea>
              <p class="se-count"></p>
              <label class="se-label" for="se-comment">First comment <span>The link to the paper goes here</span></label>
              <textarea class="se-comment se-field" id="se-comment" rows="3"></textarea>
              <div class="se-action-row se-post-actions">
                <button type="button" class="button button-small button-dark" data-act="copy-post">Copy post</button>
                <button type="button" class="button button-small button-ghost" data-act="copy-comment">Copy comment</button>
                <a class="se-open" target="_blank" rel="noopener">Open LinkedIn ↗</a>
              </div>
              <details class="se-optional"><summary>Short version, for other channels</summary>
                <label class="visually-hidden" for="se-short">Short version</label>
                <textarea class="se-short se-field" id="se-short" rows="3"></textarea>
                <button type="button" class="link" data-act="copy-short">Copy short version</button>
              </details>
              <button type="button" class="link se-reset" data-act="reset-text">Undo my changes</button>
            </div>
            <div id="se-panel-card" role="tabpanel" aria-labelledby="se-tab-card" hidden>
              <label class="se-label" for="se-headline">Title on image <span class="se-hcount"></span></label>
              <input class="se-headline se-field" id="se-headline" type="text" />
              <label class="se-label" for="se-proof">Journal line</label>
              <input class="se-proof se-field" id="se-proof" type="text" />
              <label class="se-label" for="se-byline">Authors line <span>A long list keeps the first author and CDS authors, then "and colleagues"</span></label>
              <input class="se-byline se-field" id="se-byline" type="text" />
              <label class="se-label" for="se-photo">Add a photo or figure <span>Optional</span></label>
              <input class="se-photo" id="se-photo" type="file" accept="image/*" />
              <button type="button" class="link se-reset" data-act="reset-card">Undo my changes</button>
            </div>
          </div>
          <aside class="se-preview" aria-label="Live preview">
            <p class="se-preview-heading">Post preview</p>
            <div class="li-preview" aria-label="LinkedIn preview">
              <div class="li-head"><img class="li-avatar" src="assets/cds-icon.svg?v=cds-3" width="36" height="36" alt="" /><div><b>Clinical Data Science</b><span>Maastricht University · Just now</span></div></div>
              <div class="li-body"></div>
              ${fig ? `<figure class="se-figure"><img src="${esc(fig.path)}" alt="${esc(fig.alt || "Figure from the paper")}" loading="lazy" /><figcaption>${esc(fig.credit || "")} <button type="button" class="link" data-act="copy-figure">Copy figure</button> · <a href="${esc(fig.path)}" download>Download figure</a></figcaption></figure>` : ""}
              <canvas class="se-canvas" width="1200" height="627" aria-label="Card image preview"></canvas>
            </div>
            <div class="se-export-actions"><button type="button" class="button button-small button-ghost" data-act="copy-card" disabled>Copy image</button><button type="button" class="button button-small button-ghost" data-act="download" disabled>Download image</button>${canShareFiles() ? '<button type="button" class="button button-small button-ghost" data-act="share" disabled>Share…</button>' : ""}</div>
            <ul class="se-preview-note">
              <li>Fix anything marked <b>[check]</b>, and claim no more than the paper does.</li>
              <li>On LinkedIn, add the image and tag all co-authors, also those at other institutes: they share it with their network. Tag Maastricht University, Maastro and Maastricht UMC+ too.</li>
              <li>Right after posting, add the first comment with the link.</li>
            </ul>
            <div class="se-review">
              <button type="button" class="button button-small button-ghost" data-act="copy-link">Ask co-authors to check</button>
              <p>Copies a link that opens this draft for them to read and edit. Nothing is stored online.</p>
            </div>
          </aside>
        </div>
      </section>`;
    const q = selector => box.querySelector(selector);
    const workspace = q(".se-workspace");
    const canvas = q(".se-canvas");
    const isCurrent = () => box.contains(workspace);
    const f = Object.fromEntries(["post", "comment", "short", "headline", "proof", "byline"].map(key => [key, q(".se-" + key)]));
    const message = (text, state = "") => {
      if (!isCurrent()) return;
      q(".se-ai-msg").textContent = text;
      q(".se-ai-msg").dataset.state = state;
    };
    let photo = null, cardBlob = null, revision = 0;
    const setText = () => { for (const key of ["post", "comment", "short"]) f[key].value = seed[key]; };
    const setCard = () => { for (const key of ["headline", "proof", "byline"]) f[key].value = seed[key]; photo = null; q(".se-photo").value = ""; };
    const setEditor = editor => {
      q(".se-workspace").dataset.editor = editor;
      for (const key of ["post", "card"]) {
        const active = key === editor;
        q("#se-tab-" + key).setAttribute("aria-selected", String(active));
        q("#se-tab-" + key).tabIndex = active ? 0 : -1;
        q("#se-panel-" + key).hidden = !active;
      }
      q(".se-preview-heading").textContent = editor === "card" ? "Card preview" : "Post preview";
    };
    const refreshText = () => {
      const post = f.post.value;
      q(".li-body").innerHTML = previewParas(post);
      q(".se-count").textContent = `${post.length.toLocaleString()} of 3,000 characters · the first lines are what people see first`;
      q(".se-count").classList.toggle("is-over", post.length > 3000);
      q(".se-open").href = "https://www.linkedin.com/feed/?shareActive=true&text=" + encodeURIComponent(linkedinText(post));
    };
    const exportReady = ready => q(".se-export-actions").querySelectorAll("button").forEach(button => { button.disabled = !ready; });
    const refreshCard = () => {
      if (!isCurrent()) return;
      const current = ++revision;
      const length = f.headline.value.trim().length;
      q(".se-hcount").textContent = `${length} characters · the paper's original title`;
      cardBlob = null;
      exportReady(false);
      drawCard(canvas, { headline: f.headline.value, proof: f.proof.value, byline: f.byline.value, highlight: cardAuthors(paper).filter(a => a.cds).map(a => a.name), photo })
        .then(() => {
          if (!isCurrent() || current !== revision) return;
          canvas.toBlob(blob => {
            if (!isCurrent() || current !== revision) return;
            cardBlob = blob;
            exportReady(!!blob);
          }, "image/png");
        })
        .catch(() => message("The image could not be made. Try Undo my changes on the Image tab.", "error"));
    };
    const importReply = (text, quiet = false) => {
      if (!isCurrent()) return false;
      const answer = parseAnswer(text);
      if (!answer) {
        if (!quiet) {
          q(".se-answer").setAttribute("aria-invalid", "true");
          message("That doesn't look like ChatGPT's full answer. Click Copy on the answer box in ChatGPT and try again. Your draft is kept.", "error");
        }
        return false;
      }
      q(".se-answer").removeAttribute("aria-invalid");
      for (const key of ANSWER_FIELDS) f[key].value = key === "post" ? withTitle(answer.post, paper.title) : answer[key];
      reveal();
      refreshText(); refreshCard(); setEditor("post");
      const flags = (ANSWER_FIELDS.map(key => answer[key]).join("\n").match(/\[check[^\]]*\]/g) || []).length;
      message(flags ? `Your draft is ready below. Check the ${flags === 1 ? "sentence" : `${flags} sentences`} marked [check].` : "Your draft is ready below. Read it once, then post.", "success");
      q(".se-import-badge").textContent = "Draft ready";
      q(".se-import-badge").classList.add("is-imported");
      q(".se-workspace").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth", block: "start" });
      f.post.focus({ preventScroll: true });
      return true;
    };
    const reveal = () => { q(".se-waiting").hidden = true; workspace.hidden = false; };
    const copy = async (button, text, done = "Copied") => {
      const label = button.textContent;
      try {
        await navigator.clipboard.writeText(text);
        button.textContent = done;
        setTimeout(() => { button.textContent = label; }, 2500);
      } catch { window.prompt("Copy this text:", text); }
    };
    const copyImage = async (button, blob) => {
      const label = button.textContent;
      try {
        await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
        button.textContent = "Copied — paste in LinkedIn";
      } catch { button.textContent = "Not possible here: use Download image"; }
      setTimeout(() => { button.textContent = label; }, 3000);
    };
    setText(); setCard(); refreshText(); refreshCard();
    if (shared) {
      message("A colleague asked you to check this post. Edit what you like, then use Ask co-authors to check to send your version back.", "success");
      requestAnimationFrame(() => { if (isCurrent()) workspace.scrollIntoView({ block: "start" }); });
    }
    f.post.addEventListener("input", refreshText);
    for (const key of ["headline", "proof", "byline"]) f[key].addEventListener("input", refreshCard);
    const answerInput = q(".se-answer");
    answerInput.addEventListener("paste", () => setTimeout(() => {
      if (answerInput.isConnected) importReply(answerInput.value, true);
    }, 0));
    q(".se-photo").addEventListener("change", event => {
      const file = event.target.files[0];
      if (!file) return;
      const img = new Image();
      const url = URL.createObjectURL(file);
      img.onload = () => { URL.revokeObjectURL(url); if (!isCurrent()) return; photo = img; refreshCard(); };
      img.onerror = () => { URL.revokeObjectURL(url); message("That image could not be opened. Choose a PNG or JPEG image.", "error"); };
      img.src = url;
    });
    for (const tab of box.querySelectorAll("[data-editor-tab]")) tab.addEventListener("keydown", event => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
      event.preventDefault();
      const next = event.key === "Home" ? "post" : event.key === "End" ? "card" : tab.dataset.editorTab === "post" ? "card" : "post";
      setEditor(next); q("#se-tab-" + next).focus();
    });
    // Replacing the handler prevents old papers' copy/import actions from firing after a new selection.
    box.onclick = async event => {
      const tab = event.target.closest("[data-editor-tab]");
      if (tab) { setEditor(tab.dataset.editorTab); return; }
      const button = event.target.closest("[data-act]");
      if (!button || button.disabled) return;
      const act = button.dataset.act;
      if (act === "copy-prompt") {
        const pasted = box.querySelector("#se-abstract")?.value.trim();
        await copy(button, buildPrompt(pasted ? { ...paper, abstract: pasted } : paper, opts.prompt), "Copied! Now paste it in ChatGPT");
      }
      else if (act === "paste-import") {
        button.disabled = true;
        try {
          const text = await navigator.clipboard.readText();
          if (!isCurrent()) return;
          answerInput.value = text;
          if (!importReply(text)) { q(".se-manual").open = true; answerInput.focus(); }
        } catch {
          if (!isCurrent()) return;
          q(".se-manual").open = true;
          answerInput.focus();
          message("Your browser blocked pasting. Paste the answer in the box below and choose Use this answer.");
        } finally { button.disabled = false; }
      }
      else if (act === "import") importReply(answerInput.value);
      else if (act === "write-own") { reveal(); workspace.scrollIntoView({ block: "start" }); f.post.focus({ preventScroll: true }); }
      else if (act === "copy-post") await copy(button, linkedinText(f.post.value));
      else if (act === "copy-comment") await copy(button, f.comment.value);
      else if (act === "copy-short") await copy(button, f.short.value);
      else if (act === "copy-link") {
        const values = Object.fromEntries(Object.keys(SHARE_KEYS).map(key => [key, f[key].value]));
        const link = new URL(location.href);
        link.hash = "draft=" + await encodeDraft(values);
        if (isCurrent()) await copy(button, link.href);
      }
      else if (act === "copy-card" && cardBlob) await copyImage(button, Promise.resolve(cardBlob));
      else if (act === "copy-figure" && fig) await copyImage(button, fetch(fig.path).then(r => r.blob()).then(blob => blob.type === "image/png" ? blob : toPng(blob)));
      else if (act === "share" && cardBlob) {
        const files = [new File([cardBlob], `cds-${paper.id || "paper"}-card.png`, { type: "image/png" })];
        navigator.share({ files, text: linkedinText(f.post.value), title: paper.title }).catch(() => {});
      }
      else if (act === "reset-text") { setText(); refreshText(); }
      else if (act === "reset-card") { setCard(); refreshCard(); }
      else if (act === "download" && cardBlob) {
        const link = document.createElement("a");
        link.href = URL.createObjectURL(cardBlob);
        link.download = `cds-${paper.id || "paper"}-card.png`;
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 2000);
      }
    };
  }

  // Card image, same design as the generated cards (pubpulse/images.py): 1200x627, navy, headline, proof line, byline,
  // logo band. Logos are loaded once; SVGs get explicit sizes so every browser can draw them on a canvas.
  let cardAssets = null;
  function loadCardAssets() {
    const load = (name) => fetch("assets/" + name + "?v=cds-3").then((r) => r.text()).then((svg) => {
      const vb = (svg.match(/viewBox="([^"]+)"/) || [])[1]?.split(/\s+/).map(Number) || [0, 0, 100, 100];
      if (!/<svg[^>]*\swidth=/.test(svg)) svg = svg.replace("<svg", `<svg width="${vb[2]}" height="${vb[3]}"`);
      return new Promise((resolve) => {
        const img = new Image();
        img.onload = () => resolve(img);
        img.onerror = () => resolve(null);
        img.src = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
      });
    }).catch(() => null);
    cardAssets ||= Promise.all(["cds.svg", "cds-mask.svg", "maastricht-umc.svg", "maastro.svg", "maastricht-university.svg"].map(load))
      .then(([cds, mask, umc, maastro, um]) => ({ cds, mask, logos: [[umc, 24], [maastro, 22], [um, 24]] }));
    return cardAssets;
  }

  // Device share menu with files (phones, Safari, Edge); hidden where it is not available.
  function canShareFiles() {
    try {
      return !!navigator.canShare && navigator.canShare({ files: [new File([""], "card.png", { type: "image/png" })] });
    } catch {
      return false;
    }
  }

  // Clipboards only take PNG: convert other image types through a canvas.
  function toPng(blob) {
    return createImageBitmap(blob).then((bmp) => {
      const c = document.createElement("canvas");
      c.width = bmp.width;
      c.height = bmp.height;
      c.getContext("2d").drawImage(bmp, 0, 0);
      return new Promise((resolve) => c.toBlob(resolve, "image/png"));
    });
  }

  function drawCard(canvas, card) {
    const W = 1200, H = 627, M = 84, NAVY = "#001c3d", ACCENT = "#049fd8";
    const font = (size, bold) => `${bold ? "700 " : ""}${size}px "Helvetica Neue", Helvetica, Arial, sans-serif`;
    return loadCardAssets().then((assets) => {
      const ctx = canvas.getContext("2d");
      const bandY = H - 92;
      const textRight = card.photo ? 740 : W - M - 60;
      ctx.fillStyle = NAVY;
      ctx.fillRect(0, 0, W, H);
      if (card.photo) {
        // photo panel on the right, cropped to fill
        const x0 = 780, pw = W - x0, ph = bandY;
        const r = Math.max(pw / card.photo.width, ph / card.photo.height);
        const sw = pw / r, sh = ph / r;
        ctx.drawImage(card.photo, (card.photo.width - sw) / 2, (card.photo.height - sh) / 2, sw, sh, x0, 0, pw, ph);
      } else if (assets.mask) {
        // faint emblem watermark
        const off = document.createElement("canvas");
        off.width = off.height = 460;
        const o = off.getContext("2d");
        o.drawImage(assets.mask, 0, 0, 460, 460);
        o.globalCompositeOperation = "source-in";
        o.fillStyle = "#fff";
        o.fillRect(0, 0, 460, 460);
        ctx.globalAlpha = 0.07;
        ctx.drawImage(off, W - 460 + 40, 70);
        ctx.globalAlpha = 1;
      }
      ctx.fillStyle = ACCENT;
      ctx.fillRect(0, 0, 12, H);
      ctx.textBaseline = "top";
      ctx.font = font(20, true);
      ctx.fillText("CLINICAL DATA SCIENCE · MAASTRICHT UNIVERSITY", M, 64);

      const wrap = (text, maxW) => {
        const lines = [];
        let cur = "";
        for (const word of text.split(/\s+/).filter(Boolean)) {
          const trial = (cur + " " + word).trim();
          if (ctx.measureText(trial).width <= maxW || !cur) cur = trial;
          else { lines.push(cur); cur = word; }
        }
        if (cur) lines.push(cur);
        return lines;
      };
      const ellipsis = (text, maxW) => {
        if (ctx.measureText(text).width <= maxW) return text;
        while (text && ctx.measureText(text + " …").width > maxW) text = text.slice(0, -1).trimEnd();
        return text + " …";
      };
      // title: up to 5 lines, font shrinks to fit (titles run to 250 characters); same layout as pubpulse/images.py
      const width = textRight - M;
      const MAX_LINES = 5, TOP = 120, ZONE = 270;
      let size = 60, lines;
      for (;;) {
        ctx.font = font(size, true);
        lines = wrap(card.headline.trim(), width);
        if ((lines.length <= MAX_LINES && lines.length * Math.round(size * 1.18) <= ZONE) || size <= 32) break;
        size -= 2;
      }
      if (lines.length > MAX_LINES) { lines = lines.slice(0, MAX_LINES); lines[MAX_LINES - 1] = ellipsis(lines[MAX_LINES - 1], width); }
      const lh = Math.round(size * 1.18);
      let y = TOP + Math.floor((ZONE - lines.length * lh) / 2);
      ctx.fillStyle = "#f5f7fa";
      for (const line of lines) { ctx.fillText(line, M, y); y += lh; }
      // accent rule, proof line, authors (all alike, so co-authors elsewhere like to share it; up a little for two lines)
      const lineW = card.photo ? 780 - M - 28 : W - 2 * M;
      const segW = ([text]) => { ctx.font = font(22); return ctx.measureText(text).width; };
      ctx.font = font(22);
      const space = ctx.measureText(" ").width;
      const layout = (chunks) => {
        const rows = [];
        let cur = [], width = 0;
        for (const ch of chunks) {
          const cw = ch.reduce((sum, seg) => sum + segW(seg), 0);
          if (cur.length && width + space + cw > lineW) { rows.push(cur); cur = []; width = 0; }
          width += (cur.length ? space : 0) + cw;
          cur.push(ch);
        }
        return cur.length ? [...rows, cur] : rows;
      };
      const { people, colleagues } = parseByline(card.byline, card.highlight);
      const rows = layout(bylineChunks(people, (c) => layout(c).length <= 2, colleagues)).slice(0, 2);
      y = rows.length < 2 ? 412 : 400;
      ctx.fillStyle = ACCENT;
      ctx.fillRect(M, y, 56, 5);
      ctx.font = font(27);
      ctx.fillStyle = "#d6e2f0";
      ctx.fillText(ellipsis(card.proof.trim(), lineW), M, y + 26);
      let ay = y + 66;
      for (const row of rows) {
        let x = M;
        row.forEach((ch, j) => {
          if (j) x += space;
          for (const seg of ch) {
            ctx.font = font(22);
            ctx.fillStyle = "#cddae9";
            ctx.fillText(seg[0], x, ay);
            x += segW(seg);
          }
        });
        ay += 26;
      }
      // footer band: emblem left, partner logos right
      ctx.fillStyle = "#002248";
      ctx.fillRect(12, bandY, W, H - bandY);
      if (assets.cds) ctx.drawImage(assets.cds, M - 8, bandY + 20, 52 * assets.cds.width / assets.cds.height, 52);
      let right = W - M;
      for (const [logo, h] of assets.logos) {
        if (!logo) continue;
        const lw = (h * logo.width) / logo.height;
        right -= lw;
        ctx.drawImage(logo, right, bandY + 46 - h / 2, lw, h);
        right -= 36;
      }
    });
  }

  window.PubpulseSocial = { mount, parseAnswer, buildPrompt, paperMessage, linkedinText, encodeDraft, decodeDraft, bylineChunks, parseByline, tidyAuthor, cardAuthors, creditAuthors, creditLine };
})();
