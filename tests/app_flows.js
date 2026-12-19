// Run: node tests/app_flows.js [index.html]
// End-to-end checks for the parts of the app a person actually touches: the
// roadmap code, passing an event, and editing or deleting a round. Same jsdom
// harness as app_features.js, real DOM, real handlers.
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
  { name: "Flow Green Event", date: day(9), src: "ta", ball: "green", where: "Somewhere", km: 5 },
  { name: "Flow Second Event", date: day(16), src: "ta", where: "Somewhere", km: 8 },
];
const HISTORY = [
  { d: day(-20), event: "Hist A", round: "Final", opp: "A", oppUtr: "UR", score: "6-4", res: "W", ball: "green" },
];

function boot(opts) {
  const o = opts || {};
  const seed = o.seed || {};
  const dom = new JSDOM(HTML, {
    runScripts: "dangerously",
    url: "https://akshaybangalorekar.github.io/green-ball-1/",
    pretendToBeVisual: true,
    beforeParse(w) {
      if (!o.locked) w.localStorage.setItem("em-gb1-pathway", "1");
      for (const k of Object.keys(seed)) {
        // strings are stored raw (flags like the unlock), everything else as JSON
        w.localStorage.setItem(k, typeof seed[k] === "string" ? seed[k] : JSON.stringify(seed[k]));
      }
      // jsdom has no Element.scrollTo; browsers do.
      if (!w.Element.prototype.scrollTo) w.Element.prototype.scrollTo = () => {};
      const body = {
        "events.json": { generated: "test", events: EVENTS, clubs: [] },
        "matches.json": { matches: HISTORY },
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
const kpi = (html, label) => {
  const m = html.match(new RegExp("<span>" + label + "</span><b>([^<]+)</b>"));
  return m ? m[1].trim() : "";
};
const setVal = (dom, el, v) => { el.value = v; el.dispatchEvent(new dom.window.Event("change", { bubbles: true })); };

(async () => {
  /* ---------- 1. the roadmap is a curtain, and the code opens it ---------- */
  let dom = boot({ locked: true });
  await settle(200);
  ok("roadmap tab is hidden on a fresh device", dom.window.document.querySelector('.tabs button[data-view="pathway"]').style.display === "none");
  ok("roadmap body says Locked", view(dom).includes("Locked."));

  dom.window.document.getElementById("settingsBtn").click();
  await settle(40);
  const ver = dom.window.document.getElementById("verLine");
  for (let i = 0; i < 5; i++) { ver.click(); await settle(10); }
  const pw = dom.window.document.getElementById("pwInput");
  ok("five taps on the version line reveal a code box", !!pw);
  if (pw) {
    pw.value = "0000";
    dom.window.document.getElementById("pwGo").click();
    await settle(40);
    ok("a wrong code leaves it locked", view(dom).includes("Locked."));
    pw.value = "1981";
    dom.window.document.getElementById("pwGo").click();
    await settle(60);
    ok("the right code unlocks the roadmap", !view(dom).includes("Locked.") && view(dom).length > 200);
    ok("the roadmap tab appears", dom.window.document.querySelector('.tabs button[data-view="pathway"]').style.display === "");
  }

  /* ---------- 2. passing an event, then undo ---------- */
  dom = boot({ seed: { "em-gb1-pathway": "1" } });
  await settle(200);
  const passBtn = [...dom.window.document.querySelectorAll("[data-pass]")].find((b) => b.dataset.pass === "Flow Green Event");
  ok("an eligible event offers Pass", !!passBtn);
  const picksBefore = dom.window.document.querySelectorAll("[data-pass]").length;
  if (passBtn) {
    passBtn.click();
    await settle(80);
    ok("a passed event leaves the picks", dom.window.document.querySelectorAll("[data-pass]").length === picksBefore - 1);
    ok("the passed event is still listed, marked Passed", view(dom).includes(">Passed<"));
    ok("it can be un-passed from the card", dom.window.document.querySelectorAll("[data-unpass]").length === 1);
    const undo = dom.window.document.getElementById("undoPass");
    ok("an Undo control is actually there", !!undo);
    if (undo) {
      undo.click();
      await settle(80);
      ok("Undo puts the event back in the picks", dom.window.document.querySelectorAll("[data-pass]").length === picksBefore);
      ok("and clears the Passed mark", !view(dom).includes(">Passed<"));
    }
  }

  /* ---------- 3. editing a score changes the figures ---------- */
  dom = boot({
    seed: {
      "em-gb1-pathway": "1",
      "em-gb1-entered": { "Flow Green Event": day(1) },
      "em-gb1-scores": { "Flow Green Event": { outcome: "won", matches: [{ label: "Final", opp: "Zed", score: "6-2" }] } },
    },
  });
  await settle(200);
  ok("a won event reads as a win", kpi(view(dom), "Matches won") === "2 of 2", "got " + JSON.stringify(kpi(view(dom), "Matches won")));
  ok("the registered button counts its rounds", view(dom).includes("Score · 1"), view(dom).match(/Score[^<]*/));

  // flip the score through the sheet
  const sb = [...dom.window.document.querySelectorAll("[data-scoreopen]")].find((b) => b.dataset.scoreopen === "Flow Green Event");
  sb.click(); await settle(60);
  setVal(dom, dom.window.document.getElementById("sheet").querySelector('[data-ss="0"]'), "2-6");
  await settle(80);
  ok("editing the score flips the result", kpi(view(dom), "Matches won") === "1 of 2", "got " + JSON.stringify(kpi(view(dom), "Matches won")));
  ok("the medal is withdrawn when the final is lost", view(dom).includes("🥇"));

  // delete the round
  const del = dom.window.document.getElementById("sheet").querySelector('[data-sdel="0"]');
  del.click(); await settle(80);
  ok("deleting the last round removes it", kpi(view(dom), "Matches won") === "1 of 1", "got " + JSON.stringify(kpi(view(dom), "Matches won")));

  /* ---------- 4. ball: saved, remembered, and shown ---------- */
  dom = boot({
    seed: {
      "em-gb1-pathway": "1",
      "em-gb1-entered": { "Flow Green Event": day(1) },
      "em-gb1-scores": { "Flow Green Event": { outcome: "won", ball: "yellow", matches: [{ label: "Final", score: "6-2" }] } },
    },
  });
  await settle(200);
  ok("the saved ball is used for the event row", view(dom).includes("color:#e0b83c"), "expected a yellow ball icon");
  const sb2 = [...dom.window.document.querySelectorAll("[data-scoreopen]")].find((b) => b.dataset.scoreopen === "Flow Green Event");
  sb2.click(); await settle(60);
  const sel = dom.window.document.getElementById("sheet").querySelector("#evBall");
  ok("reopening the sheet shows the saved ball", sel && sel.value === "yellow", "got " + (sel && sel.value));
  ok("no 'taken from the listing' hint when it was chosen by hand", !dom.window.document.getElementById("sheet").innerHTML.includes("taken from the event listing"));

  /* ---------- 5. an unknown ball event starts unset ---------- */
  dom = boot({
    seed: { "em-gb1-pathway": "1", "em-gb1-entered": { "Flow Second Event": day(1) } },
  });
  await settle(200);
  const sb3 = [...dom.window.document.querySelectorAll("[data-scoreopen]")].find((b) => b.dataset.scoreopen === "Flow Second Event");
  sb3.click(); await settle(60);
  const sel2 = dom.window.document.getElementById("sheet").querySelector("#evBall");
  ok("an event with no listed ball starts at 'not set'", sel2 && sel2.value === "", "got " + (sel2 && sel2.value));

  /* ---------- 6. a withdrawal is shown but counts nothing ---------- */
  dom = boot({
    seed: {
      "em-gb1-pathway": "1",
      "em-gb1-entered": { "Flow Green Event": day(1) },
      "em-gb1-scores": { "Flow Green Event": { outcome: "withdrew", matches: [{ label: "Round 1", score: "6-0", opp: "W" }] } },
    },
  });
  await settle(200);
  const wv = view(dom);
  ok("a withdrawal shows a chip", wv.includes("Withdrew"));
  ok("a withdrawal counts in nothing", kpi(wv, "Matches won") === "1 of 1", "got " + JSON.stringify(kpi(wv, "Matches won")));

  ok("no page error after all of that", !dom.window.__err, dom.window.__err);

  dom.window.close();
  console.log(`\n${checks - fails} of ${checks} checks pass` + (fails ? `, ${fails} failed` : ""));
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
