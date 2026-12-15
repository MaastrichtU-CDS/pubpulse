const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

const { TextEncoder, TextDecoder } = require("node:util");
const context = { window: {}, TextEncoder, TextDecoder, Blob, Response, CompressionStream, DecompressionStream, btoa, atob, Uint8Array };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../site/social-editor.js"), "utf8"), context);
const { parseAnswer, buildPrompt } = context.window.PubpulseSocial;
const answer = {
  post: 'A finding with "quoted text", {braces}, and a backslash \\.\n\nA second paragraph.',
  comment: "Paper title\nPaper: https://doi.org/10.1000/example",
  short: "Two short sentences. https://doi.org/10.1000/example",
};
const comparable = value => JSON.parse(JSON.stringify(value));

test("imports complete, pretty-printed JSON without altering its text", () => {
  assert.deepEqual(comparable(parseAnswer(JSON.stringify(answer, null, 2))), answer);
});

test("imports JSON copied with code fences or surrounding chat text", () => {
  for (const text of [
    "```json\n" + JSON.stringify(answer, null, 2) + "\n```",
    "Here is your draft:\n" + JSON.stringify(answer, null, 2) + "\nReady to import.",
  ]) assert.deepEqual(comparable(parseAnswer(text)), answer);
});

test("repairs literal newlines inside strings while preserving pretty-printed JSON structure", () => {
  const invalidJSON = JSON.stringify(answer, null, 2).replace(/\\n/g, "\n");
  assert.throws(() => JSON.parse(invalidJSON));
  assert.deepEqual(comparable(parseAnswer(invalidJSON)), answer);
});

test("rejects incomplete or incorrectly typed drafts instead of mixing them with previous content", () => {
  for (const invalid of [
    { post: "Only a post" },
    { ...answer, post: 42 },
    { ...answer, comment: null },
    { ...answer, short: "   " },
    [answer],
    "not JSON",
  ]) assert.equal(parseAnswer(JSON.stringify(invalid)), null);
});

test("supports older section replies and preserves Unicode", () => {
  const unicode = { ...answer, comment: "Maastricht’s research – déjà vu" };
  const sections = Object.entries(unicode).map(([key, value]) => `### ${key.toUpperCase()}\n${value}`).join("\n\n");
  assert.deepEqual(comparable(parseAnswer(sections)), unicode);
});

test("chooses the final complete reply when chat text includes an earlier example", () => {
  const actual = { ...answer, post: "The actual finding" };
  const response = "Example:\n" + JSON.stringify(answer) + "\nYour draft:\n" + JSON.stringify(actual);
  assert.deepEqual(comparable(parseAnswer(response)), actual);
});

test("copied prompts are the instructions once, followed by the current paper", () => {
  const paper = { title: "Current paper", journal: "Current journal", publication_date: "2026-10-27", group_authors: ["Researcher A"], authors: ["Researcher A"], link: "https://doi.org/10.1000/current", abstract: "A specific, measured finding." };
  const prompt = buildPrompt(paper, "Shared writing rules.");
  assert(prompt.startsWith("Shared writing rules.\n"));
  assert.equal(prompt.split("Shared writing rules.").length, 2);
  for (const part of [paper.title, paper.journal, paper.link, "Researcher A"]) assert(prompt.includes(part));
  assert(prompt.trim().endsWith(paper.abstract));
  assert(!prompt.includes("Open-access link"));
});

test("fallback prompts ask for the four-key JSON code block when shared instructions are absent", () => {
  const prompt = buildPrompt({ title: "Paper", authors: [], group_authors: [], link: "https://doi.org/10.1000/paper" });
  const block = prompt.match(/```json\n(.*)\n```/)[1];
  assert.deepEqual(Object.keys(JSON.parse(block)), ["post", "comment", "short"]);
  assert(prompt.includes("ask me to paste the abstract or attach the PDF"));
});

test("a paper without an abstract tells the chat to ask for it instead of writing from the title", () => {
  const prompt = buildPrompt({ title: "Processing risk", group_authors: [], link: "https://doi.org/10.1016/j.pec.2026.110045" }, "Rules.");
  assert.match(prompt, /Abstract:\n\(none on record: use the attached PDF if there is one; otherwise ask me/);
  const pasted = buildPrompt({ title: "Processing risk", group_authors: [], link: "x", abstract: "Pasted text." }, "Rules.");
  assert(pasted.trim().endsWith("Pasted text."));
});

test("imports a reply given as a JSON code block with literal line breaks", () => {
  const reply = '```json\n{"post": "First.\n\nSecond.", "comment": "C", "short": "S"}\n```';
  assert.deepEqual(comparable(parseAnswer(reply)), { post: "First.\n\nSecond.", comment: "C", short: "S" });
});

test("older replies with a headline still import; the headline is ignored (the card shows the original title)", () => {
  assert.deepEqual(comparable(parseAnswer(JSON.stringify({ headline: "Catchy", ...answer }))), answer);
});

test("review links carry the whole draft, compressed, and survive the round trip", async () => {
  const { encodeDraft, decodeDraft } = context.window.PubpulseSocial;
  const draft = { ...answer, post: answer.post + "\n\nDéjà vu – 𝗯𝗼𝗹𝗱 ✓ " + "word ".repeat(160), proof: "Published in Journal · 2026", byline: "With A and B" };
  const code = await encodeDraft(draft);
  assert.match(code, /^z[A-Za-z0-9_-]+$/);
  assert(code.length < JSON.stringify(draft).length);
  assert.deepEqual(comparable(await decodeDraft(code)), draft);
  const plain = "j" + Buffer.from(JSON.stringify({ p: "Post", h: "Headline" })).toString("base64url");
  assert.deepEqual(comparable(await decodeDraft(plain)), { headline: "Headline", post: "Post" });
});

test("damaged or foreign review links are rejected", async () => {
  const { encodeDraft, decodeDraft } = context.window.PubpulseSocial;
  const code = await encodeDraft(answer);
  const b64 = value => "j" + Buffer.from(JSON.stringify(value)).toString("base64url");
  for (const bad of ["", "x123", code.slice(0, code.length / 2), "z!!!", b64([1]), b64({ h: "No post" }), b64({ p: 42 }), b64({ p: "x".repeat(7000) })]) {
    assert.equal(await decodeDraft(bad), null, bad);
  }
});

test("card authors: everyone in order, or the first author and CDS authors and colleagues", () => {
  const { bylineChunks, parseByline, tidyAuthor, cardAuthors } = context.window.PubpulseSocial;
  assert.equal(tidyAuthor("Damman O"), "O. Damman");
  assert.equal(tidyAuthor("Simone M.B. Mingels"), "Simone M.B. Mingels");
  const paper = { card_authors: [{ name: "Ann Lead", cds: false }, { name: "Damman O", cds: false }, { name: "Rianne Fijten", cds: true }], group_authors: ["Rianne Fijten", "Leonard Wee"] };
  assert.deepEqual(cardAuthors(paper).map((a) => `${a.name}${a.cds ? "*" : ""}`), ["Ann Lead", "O. Damman", "Rianne Fijten*", "Leonard Wee*"]);
  const text = (chunks) => chunks.map((ch) => ch.map(([t]) => t).join("")).join(" ");
  const { people, colleagues } = parseByline("Ann Lead, O. Damman, Rianne Fijten and Leonard Wee", ["Rianne Fijten", "Leonard Wee"]);
  assert.equal(colleagues, false);
  assert.equal(text(bylineChunks(people, () => true)), "Ann Lead, O. Damman, Rianne Fijten and Leonard Wee");
  assert.equal(text(bylineChunks(people, (c) => !text(c).includes("Damman"))), "Ann Lead, Rianne Fijten, Leonard Wee and colleagues");
  assert.equal(JSON.stringify(bylineChunks(people, () => true)[2][0]), JSON.stringify(["Rianne Fijten", true]));
  const typed = parseByline("With Ann Lead and colleagues", []);
  assert.equal(typed.colleagues, true);
  assert.equal(text(bylineChunks(typed.people, () => true, typed.colleagues)), "Ann Lead and colleagues");
});

test("credit line: everyone up to six authors, else the first, CDS and last author and colleagues", () => {
  const { creditLine, creditAuthors, buildPrompt } = context.window.PubpulseSocial;
  const short = { title: "T", link: "https://doi.org/10.1/x", oa_url: "https://doi.org/10.1/X", author_count: 3, group_authors: ["Sander Puts"],
    card_authors: [{ name: "Yanqi Huang", cds: false }, { name: "Sander Puts", cds: true }, { name: "Liu Z", cds: false }] };
  assert.equal(creditLine(short), "Work by Yanqi Huang, Sander Puts and Z. Liu.");
  const prompt = buildPrompt(short, "Rules.");
  assert(prompt.includes("Credit line: Work by Yanqi Huang, Sander Puts and Z. Liu."));
  assert(!prompt.includes("Open-access link")); // the same link as the DOI is not a second link
  const middle = Array.from({ length: 6 }, (_, i) => ({ name: `Middle ${i}`, cds: i === 2 }));
  const long = { author_count: 8, group_authors: ["Middle 2"], card_authors: [{ name: "Ann Lead", cds: false }, ...middle, { name: "Last Senior", cds: false }] };
  assert.equal(creditLine(long), "Work by Ann Lead, Middle 2, Last Senior and colleagues.");
  // OpenAlex cut the list off: the last name on record is not the last author
  assert.deepEqual(JSON.parse(JSON.stringify(creditAuthors({ ...long, author_count: 240 }))), { names: ["Ann Lead", "Middle 2"], colleagues: true });
  assert.equal(creditLine({ card_authors: [], group_authors: [] }), "");
});
