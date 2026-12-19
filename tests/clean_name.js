// Run: node tests/clean_name.js index.html — the sync repair must undo the old
// latin-1 damage without touching names that were always clean.
const fs = require("fs");
const src = fs.readFileSync(process.argv[2] || "index.html", "utf8");
const m = src.match(/const cleanName = \(s\) => \{[\s\S]*?\n\};/);
if (!m) { console.log("FAIL cleanName not found in index.html"); process.exit(1); }
const cleanName = new Function(m[0] + "; return cleanName;")();

const orig = "2027 J125 GBS250 \u00b7 Hume Tennis Head Discovery #2";
// What the old raw atob() read produced, repeated the way each sync repeated it.
let once = Buffer.from(orig, "utf8").toString("latin1");
let many = once;
for (let i = 0; i < 12; i++) many = Buffer.from(many, "utf8").toString("latin1");

const CASES = [
  ["plain ascii", "2026 JC Fawkner TC UTR Event 4", "2026 JC Fawkner TC UTR Event 4"],
  ["clean unicode", "Caf\u00e9 \u00b7 Round 2", "Caf\u00e9 \u00b7 Round 2"],
  ["corrupted once", once, orig],
  ["corrupted twelve times", many, orig],
  ["corrupted, then a clean tail added", many + " \u00b7 extra", orig + " \u00b7 extra"],
  ["not a string", 42, 42],
];

let fails = 0;
for (const [label, input, want] of CASES) {
  const got = cleanName(input);
  const ok = got === want;
  if (!ok) fails++;
  console.log(`${ok ? "PASS" : "FAIL"}  ${label}`);
  if (!ok) console.log(`      got  ${JSON.stringify(String(got).slice(0, 70))}\n      want ${JSON.stringify(String(want).slice(0, 70))}`);
}
console.log(fails ? `\n${fails} failure(s) of ${CASES.length}` : `\nall ${CASES.length} cleanName cases pass`);
process.exit(fails ? 1 : 0);
