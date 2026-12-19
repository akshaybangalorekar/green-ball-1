// Run: node tests/ball_colour.js [index.html]
// The ball colour: "?" from the harvester is not a colour, a colour he picks is
// used everywhere, and rounds typed into the wrong box are swapped back.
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

// Mirrors the real Bulleen record: the tournament page states no colour.
const EVENTS = [
  { name: "Ambiguous Cup", date: day(5), src: "ta", ball: "?", where: "Bulleen", km: 15 },
  { name: "Stated Green Cup", date: day(6), src: "ta", ball: "green", where: "X", km: 5 },
];

function boot(seed) {
  const dom = new JSDOM(HTML, {
    runScripts: "dangerously",
    url: "https://akshaybangalorekar.github.io/green-ball-1/",
    pretendToBeVisual: true,
    beforeParse(w) {
      w.localStorage.setItem("em-gb1-pathway", "1");
      for (const k of Object.keys(seed || {})) {
        w.localStorage.setItem(k, typeof seed[k] === "string" ? seed[k] : JSON.stringify(seed[k]));
      }
      if (!w.Element.prototype.scrollTo) w.Element.prototype.scrollTo = () => {};
      const body = {
        "events.json": { generated: "test", events: EVENTS, clubs: [] },
        "matches.json": { matches: [] },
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

// The ball chip row for an event, and which chip is on.
const chips = (dom, name) => [...dom.window.document.querySelectorAll("[data-ball]")]
  .filter((b) => b.dataset.ball.slice(0, b.dataset.ball.lastIndexOf("|")) === name);
const chosen = (dom, name) => {
  const on = chips(dom, name).find((b) => b.className.includes("on"));
  if (!on) return null;
  const raw = on.dataset.ball;
  return raw.slice(raw.lastIndexOf("|") + 1) || "";
};
const sheetBall = (dom) => dom.window.document.getElementById("sheet").querySelector("#evBall");

(async () => {
  /* ---------- 1. "?" is unknown, not yellow ---------- */
  let dom = boot({ "em-gb1-entered": { "Ambiguous Cup": day(1) } });
  await settle(250);
  ok("the ball picker is on the event card", chips(dom, "Ambiguous Cup").length === 5);
  ok("an unknown ball shows as 'Not known', not yellow", chosen(dom, "Ambiguous Cup") === "",
    "got " + JSON.stringify(chosen(dom, "Ambiguous Cup")));
  ok("no yellow ball icon is claimed for it", !view(dom).includes("color:#e0b83c"));

  const btn = [...dom.window.document.querySelectorAll("[data-scoreopen]")].find((b) => b.dataset.scoreopen === "Ambiguous Cup");
  btn.click(); await settle(60);
  ok("the sheet leaves the ball unset", sheetBall(dom).value === "", "got " + sheetBall(dom).value);
  ok("and says the tournament publishes no colour", dom.window.document.getElementById("sheet").innerHTML.includes("does not publish a ball colour"));

  /* ---------- 2. picking a colour sticks, everywhere ---------- */
  dom.window.document.querySelector("[data-close]").click();
  await settle(40);
  chips(dom, "Ambiguous Cup").find((b) => b.dataset.ball.endsWith("|green")).click();
  await settle(80);
  ok("the chosen colour is marked", chosen(dom, "Ambiguous Cup") === "green", "got " + JSON.stringify(chosen(dom, "Ambiguous Cup")));
  ok("it is stored for the event", JSON.parse(dom.window.localStorage.getItem("em-gb1-balls") || "{}")["Ambiguous Cup"] === "green");
  ok("the UTR line no longer guesses", view(dom).includes("green ball — counts only if the club lists it with UTR"));

  const btn2 = [...dom.window.document.querySelectorAll("[data-scoreopen]")].find((b) => b.dataset.scoreopen === "Ambiguous Cup");
  btn2.click(); await settle(60);
  ok("the sheet now opens on the chosen colour", sheetBall(dom).value === "green", "got " + sheetBall(dom).value);
  ok("and no longer says it came from the listing", !dom.window.document.getElementById("sheet").innerHTML.includes("taken from the event listing"));

  // change it in the sheet too
  sheetBall(dom).value = "yellow";
  sheetBall(dom).dispatchEvent(new dom.window.Event("change", { bubbles: true }));
  await settle(60);
  ok("changing it in the sheet also sticks", JSON.parse(dom.window.localStorage.getItem("em-gb1-balls") || "{}")["Ambiguous Cup"] === "yellow");

  // and "Not known" clears it
  dom.window.document.querySelector("[data-close]").click();
  await settle(40);
  chips(dom, "Ambiguous Cup").find((b) => b.dataset.ball.endsWith("|")).click();
  await settle(80);
  ok("'Not known' clears the colour again", chosen(dom, "Ambiguous Cup") === "", "got " + JSON.stringify(chosen(dom, "Ambiguous Cup")));

  /* ---------- 3. a stated colour still wins over nothing ---------- */
  dom = boot({ "em-gb1-entered": { "Stated Green Cup": day(1) } });
  await settle(250);
  ok("a colour the listing states is used", chosen(dom, "Stated Green Cup") === "green", "got " + JSON.stringify(chosen(dom, "Stated Green Cup")));

  /* ---------- 4. label and score typed into the wrong boxes are swapped back ---------- */
  dom = boot({
    "em-gb1-entered": { "Ambiguous Cup": day(1) },
    // exactly what is sitting in the real state.json today
    "em-gb1-scores": {
      "Ambiguous Cup": {
        matches: [{ label: "8-3", score: "Semi Final", date: day(-1) }, { label: "", score: "Final" }],
        outcome: "eliminated",
      },
    },
  });
  await settle(250);
  const fixed = JSON.parse(dom.window.localStorage.getItem("em-gb1-scores") || "{}")["Ambiguous Cup"].matches;
  ok("the score and the round are swapped back", fixed[0].label === "Semi Final" && fixed[0].score === "8-3",
    JSON.stringify(fixed[0]));
  ok("a round name with no score moves to the round box", fixed[1].label === "Final" && fixed[1].score === "", JSON.stringify(fixed[1]));
  ok("the repaired win counts", view(dom).includes("W 8-3") || view(dom).includes(">W<"), view(dom).match(/mpill[^>]*>[^<]*/g) ? "" : "");
  ok("the semi-finalist is not shown as a winner of the event", !view(dom).includes("🏆"));

  /* ---------- 5. a real score is not mistaken for a round ---------- */
  dom = boot({
    "em-gb1-entered": { "Ambiguous Cup": day(1) },
    "em-gb1-scores": {
      "Ambiguous Cup": { matches: [{ label: "Group A", score: "6-2 6-3", date: day(-1) }], outcome: "won" },
    },
  });
  await settle(250);
  const keep = JSON.parse(dom.window.localStorage.getItem("em-gb1-scores") || "{}")["Ambiguous Cup"].matches[0];
  ok("a normal round is untouched", keep.label === "Group A" && keep.score === "6-2 6-3", JSON.stringify(keep));

  ok("no page error", !dom.window.__err, dom.window.__err);
  dom.window.close();
  console.log(`\n${checks - fails} of ${checks} checks pass` + (fails ? `, ${fails} failed` : ""));
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
