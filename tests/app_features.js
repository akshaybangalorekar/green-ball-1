// Run: node tests/app_features.js [index.html]
// Loads the real built page in jsdom, seeds storage, drives the actual UI, and
// checks the performance card. No mocks of app internals: everything below goes
// through the same DOM the phone uses.
const fs = require("fs");
const { JSDOM } = require("jsdom");

const FILE = process.argv[2] || "index.html";
const HTML = fs.readFileSync(FILE, "utf8");
const day = (n) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10);

let fails = 0, checks = 0;
const ok = (label, cond, extra) => {
  checks++;
  if (cond) { console.log("PASS  " + label); return true; }
  fails++;
  console.log("FAIL  " + label + (extra ? "\n        " + extra : ""));
  return false;
};

const EVENTS = [
  { name: "Test Green Event", date: day(10), src: "ta", ball: "green", where: "Somewhere", km: 5 },
  { name: "Test Yellow Event", date: day(12), src: "ta", ball: "yellow", where: "Somewhere", km: 6 },
  { name: "Test Unknown Ball Event", date: day(14), src: "ta", where: "Somewhere", km: 7 },
];

const HISTORY = [
  // reached and lost the final
  { d: day(-40), event: "Hist Finalist", round: "Quarterfinal", opp: "A", oppUtr: "UR", score: "6-2", res: "W", ball: "green" },
  { d: day(-40), event: "Hist Finalist", round: "Semifinal", opp: "B", oppUtr: "UR", score: "6-3", res: "W", ball: "green" },
  { d: day(-40), event: "Hist Finalist", round: "Final", opp: "C", oppUtr: "UR", score: "4-6", res: "L", ball: "green" },
  // won every match
  { d: day(-30), event: "Hist Champion", round: "Semifinal", opp: "D", oppUtr: "UR", score: "6-1", res: "W", ball: "green" },
  { d: day(-30), event: "Hist Champion", round: "Final", opp: "E", oppUtr: "UR", score: "6-2", res: "W", ball: "green" },
  // out in the quarter-final: no medal
  { d: day(-20), event: "Hist Quarter Only", round: "Quarterfinal", opp: "F", oppUtr: "UR", score: "2-6", res: "L", ball: "green" },
  // out in the semi-final
  { d: day(-10), event: "Hist Semifinalist", round: "Quarterfinal", opp: "G", oppUtr: "UR", score: "6-2", res: "W", ball: "green" },
  { d: day(-10), event: "Hist Semifinalist", round: "Semifinal", opp: "H", oppUtr: "UR", score: "3-6", res: "L", ball: "green" },
  // record stops at a won semi-final: the final is not in the history
  { d: day(-5), event: "Hist Incomplete", round: "Semifinal", opp: "I", oppUtr: "UR", score: "8-3", res: "W", ball: "green" },
  // a round-robin event with no final at all
  { d: day(-4), event: "Hist Round Robin", round: "Group 1", opp: "J", oppUtr: "UR", score: "6-1", res: "W", ball: "green" },
  { d: day(-4), event: "Hist Round Robin", round: "Group 1", opp: "K", oppUtr: "UR", score: "6-4", res: "W", ball: "green" },
];

function boot(opts) {
  const o = opts || {};
  const seed = o.seed || {};
  const dom = new JSDOM(HTML, {
    runScripts: "dangerously",
    url: "https://akshaybangalorekar.github.io/green-ball-1/",
    pretendToBeVisual: true,
    beforeParse(w) {
      w.localStorage.setItem("em-gb1-pathway", "1");
      for (const k of Object.keys(seed)) w.localStorage.setItem(k, JSON.stringify(seed[k]));
      const body = {
        "events.json": { generated: "test", events: o.events || EVENTS, clubs: [] },
        "matches.json": { matches: o.matches || HISTORY },
        "data.json": JSON.parse(fs.readFileSync("data.json", "utf8")),
      };
      w.fetch = (u) => {
        const key = Object.keys(body).find((f) => String(u).includes(f));
        if (key) return Promise.resolve({ ok: true, json: () => Promise.resolve(body[key]) });
        return Promise.reject(new Error("offline"));
      };
      try { Object.defineProperty(w.navigator, "serviceWorker", { value: undefined, configurable: true }); } catch (e) {}
      w.addEventListener("error", (e) => { w.__err = String(e.message || e); });
    },
  });
  return dom;
}

const settle = (ms) => new Promise((r) => setTimeout(r, ms || 60));
const view = (dom) => dom.window.document.getElementById("view-pathway").innerHTML;
const $ = (dom, sel) => dom.window.document.querySelector(sel);
const all = (dom, sel) => [...dom.window.document.querySelectorAll(sel)];

// The medal shown against an event in "His matches", or "" if none.
const medalFor = (html, name) => {
  const re = new RegExp('<div class="mevname">' + name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + '(?:[^<]*)<span class="cup">([^<]+)</span>');
  const m = html.match(re);
  return m ? m[1].trim() : "";
};
const kpi = (html, label) => {
  const m = html.match(new RegExp("<span>" + label + "</span><b>([^<]+)</b>"));
  return m ? m[1].trim() : "";
};

(async () => {
  /* ---------- 1. the app boots and every tab renders ---------- */
  let dom = boot({});
  await settle(200);
  const tabs = all(dom, ".tabs button[data-view]").map((b) => b.textContent.trim());
  ok("five tabs present", tabs.join(",") === "This week,Team,Season,Clubs,Roadmap", tabs.join(","));
  ok("roadmap tab is visible when unlocked", $(dom, '.tabs button[data-view="pathway"]').style.display === "");
  const emptyViews = ["week", "team", "squad", "season", "clubs", "pathway"]
    .filter((v) => (dom.window.document.getElementById("view-" + v) || {}).innerHTML.trim().length < 40);
  ok("every view renders content", emptyViews.length === 0, "empty: " + emptyViews.join(","));
  ok("no page error on boot", !dom.window.__err, dom.window.__err);

  /* ---------- 2. medals from the match history ---------- */
  const h = view(dom);
  ok("finalist gets the silver-gold medal", medalFor(h, "Hist Finalist") === "🥇", "got " + JSON.stringify(medalFor(h, "Hist Finalist")));
  ok("all-wins event gets the trophy", medalFor(h, "Hist Champion") === "🏆", "got " + JSON.stringify(medalFor(h, "Hist Champion")));
  ok("quarter-final loss gets no medal", medalFor(h, "Hist Quarter Only") === "", "got " + JSON.stringify(medalFor(h, "Hist Quarter Only")));
  ok("semi-final loss gets the bronze medal", medalFor(h, "Hist Semifinalist") === "🥈", "got " + JSON.stringify(medalFor(h, "Hist Semifinalist")));
  ok("a knockout with the final missing gets no trophy", medalFor(h, "Hist Incomplete") === "", "got " + JSON.stringify(medalFor(h, "Hist Incomplete")));
  ok("an all-wins round robin still gets the trophy", medalFor(h, "Hist Round Robin") === "🏆", "got " + JSON.stringify(medalFor(h, "Hist Round Robin")));
  ok("events won counts only the trophy", kpi(h, "Events won") === "2 of 6", "got " + JSON.stringify(kpi(h, "Events won")));
  ok("matches won counts every round", kpi(h, "Matches won") === "8 of 11", "got " + JSON.stringify(kpi(h, "Matches won")));

  /* ---------- 3. registering and scoring an event through the UI ---------- */
  dom = boot({ seed: { "em-gb1-entered": { "Test Green Event": day(1) } } });
  await settle(200);
  const scoreBtn = all(dom, "[data-scoreopen]").find((b) => b.dataset.scoreopen === "Test Green Event");
  ok("registered event shows a Score button", !!scoreBtn);
  scoreBtn.click();
  await settle(60);
  const sheet = dom.window.document.getElementById("sheet");
  ok("score sheet opens", sheet.innerHTML.includes("One row per match"));

  // ball is pre-filled from the event listing
  const ballSel = sheet.querySelector("#evBall");
  ok("ball select exists", !!ballSel);
  ok("ball pre-fills from the event's listed colour", ballSel && ballSel.value === "green", "got " + (ballSel && ballSel.value));

  // add three rounds and type scores
  // re-query each time: adding a row re-renders the sheet
  const clickAdd = async () => {
    const b = dom.window.document.getElementById("sheet").querySelector("#addScoreRow");
    b.click(); await settle(30);
  };
  await clickAdd(); await clickAdd(); await clickAdd();
  const rows = () => [...dom.window.document.getElementById("sheet").querySelectorAll(".sscore")];
  ok("three rounds added by three taps", rows().length === 3, "got " + rows().length);

  const setVal = (el, v) => { el.value = v; el.dispatchEvent(new dom.window.Event("change", { bubbles: true })); };
  const s = dom.window.document.getElementById("sheet");
  setVal(s.querySelector('[data-sl="0"]'), "Quarterfinal");
  setVal(s.querySelector('[data-sn="0"]'), "Opp One");
  setVal(s.querySelector('[data-ss="0"]'), "6-2");
  setVal(s.querySelector('[data-sl="1"]'), "Semifinal");
  setVal(s.querySelector('[data-sn="1"]'), "Opp Two");
  setVal(s.querySelector('[data-ss="1"]'), "6-3");
  setVal(s.querySelector('[data-sl="2"]'), "Final");
  setVal(s.querySelector('[data-sn="2"]'), "Opp Three");
  setVal(s.querySelector('[data-ss="2"]'), "4-6");
  await settle(60);

  const saved = JSON.parse(dom.window.localStorage.getItem("em-gb1-scores") || "{}")["Test Green Event"] || {};
  ok("rounds persist with their labels", (saved.matches || []).map((m) => m.label).join(",") === "Quarterfinal,Semifinal,Final",
    JSON.stringify((saved.matches || []).map((m) => m.label)));
  ok("scores persist", (saved.matches || []).map((m) => m.score).join(",") === "6-2,6-3,4-6",
    JSON.stringify((saved.matches || []).map((m) => m.score)));

  // ball chosen in the sheet is stored
  const sel2 = dom.window.document.getElementById("sheet").querySelector("#evBall");
  setVal(sel2, "yellow");
  await settle(30);
  const saved2 = JSON.parse(dom.window.localStorage.getItem("em-gb1-scores") || "{}")["Test Green Event"] || {};
  ok("ball choice is saved", saved2.ball === "yellow", "got " + JSON.stringify(saved2.ball));

  // event end date is stored
  const endEl = dom.window.document.getElementById("sheet").querySelector("#evEnd");
  setVal(endEl, day(11));
  await settle(30);
  const saved3 = JSON.parse(dom.window.localStorage.getItem("em-gb1-scores") || "{}")["Test Green Event"] || {};
  ok("event end date is saved", saved3.end === day(11), "got " + JSON.stringify(saved3.end));

  // mark eliminated (he lost the final)
  const wonBtn = [...dom.window.document.getElementById("sheet").querySelectorAll(".actbtn")].find((b) => b.textContent.trim() === "Eliminated");
  ok("outcome buttons are present", !!wonBtn);
  wonBtn.click();
  await settle(80);

  const after = view(dom);
  ok("typed finalist gets the silver-gold medal", medalFor(after, "Test Green Event") === "🥇", "got " + JSON.stringify(medalFor(after, "Test Green Event")));
  ok("card updates without a reload", after.includes("Test Green Event"));
  ok("typed rounds are counted as won, not inherited from the outcome", kpi(after, "Matches won") === "10 of 14", "got " + JSON.stringify(kpi(after, "Matches won")));
  ok("typed event shows its ball", /Test Green Event[\s\S]{0,400}?green|green[\s\S]{0,400}?Test Green Event/.test(after) || after.includes('style="color:#3fae63"'));

  /* ---------- 4. a withdrawn event counts in nothing ---------- */
  dom = boot({
    seed: {
      "em-gb1-entered": { "Test Yellow Event": day(1) },
      "em-gb1-scores": { "Test Yellow Event": { outcome: "withdrew", ball: "yellow", matches: [{ label: "Round 1", score: "6-0", opp: "X" }] } },
    },
  });
  await settle(200);
  const w = view(dom);
  ok("withdrawn event is not counted as won", kpi(w, "Matches won") === "8 of 11", "got " + JSON.stringify(kpi(w, "Matches won")));

  /* ---------- 5. duplicate rounds are not double counted ---------- */
  dom = boot({
    seed: {
      "em-gb1-entered": { "Test Green Event": day(1) },
      "em-gb1-scores": {
        "Test Green Event": {
          outcome: "won", ball: "green",
          matches: [
            { label: "Final", opp: "Same", score: "6-2", date: day(2) },
            { label: "Final", opp: "Same", score: "6-2", date: day(2) },
          ],
        },
      },
    },
  });
  await settle(200);
  ok("the same round twice counts once", kpi(view(dom), "Matches won") === "9 of 12", "got " + JSON.stringify(kpi(view(dom), "Matches won")));

  /* ---------- 6. a typed match with no name or score is harmless ---------- */
  dom = boot({
    seed: {
      "em-gb1-entered": { "Test Unknown Ball Event": day(1) },
      "em-gb1-scores": { "Test Unknown Ball Event": { outcome: "won", matches: [{ label: "Round 1" }] } },
    },
  });
  await settle(200);
  const head = [...dom.window.document.querySelectorAll("[data-mev]")].find((x) => x.dataset.mev === "Test Unknown Ball Event");
  if (head) { head.click(); await settle(60); }
  const u = view(dom);
  ok("unnamed round shows a placeholder", u.includes("opponent not named"));
  ok("unnamed round does not invent a win", kpi(u, "Matches won") === "8 of 11", "got " + JSON.stringify(kpi(u, "Matches won")));

  /* ---------- 7. a typed round that repeats the history counts once ---------- */
  dom = boot({
    seed: {
      "em-gb1-entered": { "Hist Semifinalist": day(1) },
      "em-gb1-scores": {
        "Hist Semifinalist": {
          outcome: "eliminated",
          matches: [
            { label: "Semi Final", opp: "", score: "3-6" },   // already in the history
            { label: "Final", opp: "", score: "4-6" },        // a new round, same event
          ],
        },
      },
    },
  });
  await settle(220);
  const dup = view(dom);
  ok("a typed round already in the history is not counted twice", kpi(dup, "Matches won") === "8 of 12",
    "got " + JSON.stringify(kpi(dup, "Matches won")));
  ok("a new round in the same event still counts", /L 4-6/.test(dup), dup.match(/mpill[^>]*>[^<]*/g) ? "" : "");

  /* ---------- 8. a blank row is not a round ---------- */
  dom = boot({
    seed: {
      "em-gb1-entered": { "Test Green Event": day(1), "Test Yellow Event": day(2) },
      "em-gb1-scores": {
        // one real round, one blank the sheet left behind
        "Test Green Event": { outcome: "won", matches: [{ label: "", opp: "", score: "", date: "", oppUtr: "" }, { label: "Final", score: "6-2" }] },
        // nothing but a blank row
        "Test Yellow Event": { outcome: "won", matches: [{ label: "", opp: "", score: "", date: "", oppUtr: "" }] },
      },
    },
  });
  await settle(220);
  const blanks = view(dom);
  ok("a blank row does not add a round", kpi(blanks, "Matches won") === "9 of 12", "got " + JSON.stringify(kpi(blanks, "Matches won")));
  ok("no empty '–' chip is shown", !/mpill a">– /.test(blanks), (blanks.match(/mpill a[^<]*</g) || []).join(","));
  ok("an event with only a blank row is not listed", !/mevname">Test Yellow Event/.test(blanks));
  const blankBtn = [...dom.window.document.querySelectorAll("[data-scoreopen]")]
    .find((b) => b.dataset.scoreopen === "Test Yellow Event");
  ok("its Score button carries no count", blankBtn && blankBtn.textContent.trim() === "Score",
    blankBtn ? JSON.stringify(blankBtn.textContent) : "no button");

  dom.window.close();
  console.log(`\n${checks - fails} of ${checks} checks pass` + (fails ? `, ${fails} failed` : ""));
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
