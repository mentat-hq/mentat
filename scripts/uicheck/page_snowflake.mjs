// A saved analysis with a query on the real test account, on mentat's own page: what it asks is shown before anything goes out, a wrong user and a
// wrong key say so, the key file signs in, and the charts' numbers are those that Snowflake itself computes. By hand, on a computer with the test
// user's folder (handoff.d/snowflake-page-check.md): CI has no account. It only reads, a few thousand rows.
//   node scripts/uicheck/page_snowflake.mjs [--shots DIR]
// Neither the account nor the user is printed, and a picture is only made once they are covered.
import { execFileSync, spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { address, browser, end, fakeModel, hands, ok, sleep, start, temp, until } from "./page_browser.mjs";
import { anyPort, pageHome, python } from "./page_start.mjs";

const ROOT = fs.realpathSync(path.join(path.dirname(new URL(import.meta.url).pathname), "..", "..")), shots = process.argv[process.argv.indexOf("--shots") + 1 || Infinity];
const TEST = process.env.MENTAT_SNOWFLAKE_TEST || path.join(os.homedir(), ".config", "mentat-snowflake-test"), KEY = path.join(TEST, "key.p8"), str = JSON.stringify;
if (!fs.existsSync(KEY)) { console.error(`No test account on this computer: ${TEST} has no key.p8.`); process.exit(2); }
const ENV = Object.fromEntries(fs.readFileSync(path.join(TEST, "env"), "utf8").split("\n").filter((l) => l.includes("=")).map((l) => [l.slice(0, l.indexOf("=")), l.slice(l.indexOf("=") + 1).trim()]));
const account = ENV.ACCOUNT.toLowerCase().replaceAll("_", "-"), user = ENV.TEST_USER, NOBODY = "NOBODY_SUCH_UICHECK";

// Everything that may not be seen, the longest first, also in the parts that an address is made of.
const secret = [...new Set([...Object.values(ENV), account, ...account.split(/[-.]/)].filter((v) => v && v.length > 3 && v !== os.userInfo().username).flatMap((v) => [v, v.replaceAll("_", "-"), v.replaceAll("-", "_")]))].sort((a, b) => b.length - a.length);
const covers = new RegExp(secret.map((v) => v.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"), "gi"), hide = (s) => String(s).replace(covers, "•••");
if ([account, user].some((v) => !v || hide(v) === v)) { console.error("The test account or its user couldn't be covered."); process.exit(2); }
for (const how of ["log", "error"]) { const say = console[how].bind(console); console[how] = (...a) => say(...a.map(hide)); }

const home = path.join(temp, "home"), project = path.join(home, "fab"), data = path.join(home, ".local", "share", "mentat"), file = path.join(project, "yield.mentat");
const DRIVER = path.join(os.homedir(), ".cache", "mentat", "uicheck-snowflake");  // fetched once for this check, apart from the person's own
const nonce = () => `uicheck-${randomBytes(6).toString("hex")}`;
const LOTS = ["L0100", "L0040"], SINCE = "2026-01-01";
const sql = (lot, mark) => ["SELECT WAFER_ID, ETCH_TOOL, STARTED_AT, YIELD_PCT", "FROM FAB.WAFERS", `WHERE LOT_ID < '${lot}' AND STARTED_AT >= {since}`, `  AND '${mark}' <> ''`];
const save = (lot, mark) => fs.writeFileSync(file, str({ mentat: 1, id: "y13ldch3ck", version: 1, name: "Yield by etcher", inputs: [{ name: "since", ask: "Since", type: "date", start: SINCE }],
  tables: { wafers: { from: { database: `snowflake/${account}/mentat_test`, sql: sql(lot, mark) }, expect: { wafer: { kind: "category", column: "WAFER_ID" }, tool: { kind: "category", column: "ETCH_TOOL" }, started: { kind: "time", column: "STARTED_AT" }, yield_pct: { kind: "number", column: "YIELD_PCT" } } } },
  charts: { box: { title: "Yield by etcher", table: "wafers", chart: { chart: "compare", y: "yield_pct", group: "tool" } } } }));

// Beside mentat, by the same driver: what Snowflake itself computes, and which queries reached it.
const DIRECT = `
import glob, json, sys, warnings
warnings.simplefilter("ignore")
sys.path.insert(0, glob.glob(sys.argv[1] + "/[0-9]*-*")[0])
import snowflake.connector
told = json.load(sys.stdin)
with snowflake.connector.connect(**told["connect"], authenticator="SNOWFLAKE_JWT", secondary_roles="NONE") as c:
    print(json.dumps([c.cursor().execute(q).fetchall() for q in told["asks"]], default=str))
`;
function direct(...asks) {
  const r = spawnSync(python(ROOT), ["-I", "-c", DIRECT, DRIVER], { input: str({ connect: { account, user, private_key_file: KEY, database: "MENTAT_TEST" }, asks }), encoding: "utf8", cwd: temp });
  if (r.status) throw new Error("the direct query failed: " + r.stderr.trim().split("\n").at(-1));
  return JSON.parse(r.stdout);
}
const began = new Date(Date.now() - 60000).toISOString();
/** The queries with this word that reached Snowflake, as [type, role, how it went]. */
const reached = (mark) => direct(`SELECT QUERY_TYPE, ROLE_NAME, EXECUTION_STATUS FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY_BY_USER(END_TIME_RANGE_START => '${began}'::TIMESTAMP_LTZ, RESULT_LIMIT => 10000)) WHERE CONTAINS(QUERY_TEXT, '${mark}') AND QUERY_TYPE <> 'DESCRIBE' AND NOT CONTAINS(QUERY_TEXT, 'QUERY_HISTORY')`)[0];
const truth = (lot) => Object.fromEntries(direct(`SELECT ETCH_TOOL, COUNT(*), COUNT(YIELD_PCT), MIN(YIELD_PCT), PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY YIELD_PCT), MEDIAN(YIELD_PCT), PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY YIELD_PCT), MAX(YIELD_PCT)
  FROM FAB.WAFERS WHERE LOT_ID < '${lot}' AND STARTED_AT >= '${SINCE}' GROUP BY 1`)[0].map(([tool, rows, ...n]) => [tool, { rows: Number(rows), n: n.map(Number) }]));
/** mentat's program that talks to Snowflake: nothing else of it can. */
const helpers = () => spawnSync("pgrep", ["-f", path.join(ROOT, "src", "mentat", "erg", "snowdriver.py")], { encoding: "utf8" }).stdout.trim();

async function main() {
  for (const dir of [project, path.join(data, "engine"), DRIVER]) fs.mkdirSync(dir, { recursive: true });
  fs.symlinkSync(DRIVER, path.join(data, "engine", "snowflake"));
  const wrong = path.join(temp, "wrong.p8");
  execFileSync("openssl", ["genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", wrong], { stdio: "ignore" });
  fs.chmodSync(wrong, 0o600);
  const first = nonce();
  save(LOTS[0], first);
  const env = pageHome(ROOT, home, project, { orchestrator: false, workerWorktrees: false, autoChecks: false }, await fakeModel({ model: "fake:1b", turns: [], default: "OK." }));
  ok(!helpers(), "no other check of this kind is running");
  const web = start(python(ROOT), anyPort(project), env), b = await browser(), page = await b.open(await address(web)), { run, cdp } = page, { click, write, text } = hands(page);
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  const shot = async (name) => {
    if (!shots) return;
    fs.mkdirSync(shots, { recursive: true });
    await run(`(() => { const re = new RegExp(${str(covers.source)}, "gi"), back = window.__back = [];
      for (const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); w.nextNode();) { const n = w.currentNode, was = n.data, now = was.replace(re, "•••"); if (now !== was) { back.push(() => { n.data = was; }); n.data = now; } }
      for (const i of document.querySelectorAll("input, textarea")) { const was = i.value, now = was.replace(re, "•••"); if (now !== was) { back.push(() => { i.value = was; }); i.value = now; } } })()`);
    const seen = await run(`document.body.innerText + [...document.querySelectorAll("input, textarea")].map((i) => i.value).join(" ")`);
    if (hide(seen) !== seen) throw new Error("a name would be in the picture");
    fs.writeFileSync(path.join(shots, name + ".png"), Buffer.from((await cdp("Page.captureScreenshot")).result.data, "base64"));
    await run("window.__back.forEach((f) => f())");
  };
  last = async () => { await shot("failed"); console.error((await text("#fileView")).slice(0, 1500)); };
  const form = () => until("the form", () => run(`!!document.querySelector(".an-sign") && document.querySelector(".an-run").ariaLabel === "Run"`), 30000);
  const shown = () => run(`[...document.querySelectorAll(".an-query pre:not(.gap, .lit)")].map((l) => l.textContent.trim())`), lines = (lot, mark) => str(sql(lot, mark).map((l) => l.trim().replace("{since}", `Since: ${SINCE}`)));
  const clickYes = async () => { await sleep(400); await click(".an-sign .yn.yes"); };  // the button takes no click in its first 300 ms
  const fill = async (n, words) => { await run(`document.querySelectorAll(".an-way input")[${n}].select()`); await run(`document.querySelectorAll(".an-way input")[${n}].focus()`); await write(words); };
  const signIn = async (who, key) => { await fill(0, who); await fill(1, key); await clickYes(); };
  const kept = () => (fs.existsSync(path.join(data, "databases.json")) ? JSON.parse(fs.readFileSync(path.join(data, "databases.json"), "utf8")) : {});
  /** A run that the person asked for, until its charts are there: what came to the page. */
  const clickRun = async () => { await sleep(400); await click(".an-run"); };  // with the query in sight it is the yes to it
  const charts = async () => {
    const got = await until("the charts", () => run(`window.__ran.findLast((m) => m.charts || m.why || m.sign) && !document.querySelector(".an-page.old") && document.querySelector(".an-run").ariaLabel === "Run" && window.__ran.at(-1)`), 60000);
    if (!got.charts) throw new Error("no charts came: " + str(got));
    return got;
  };
  const again = () => run("window.__ran = []");
  const same = async (lot, got) => {
    const own = truth(lot), boxes = got.charts.box.compare.boxes, near = (a, b) => Math.abs(a - b) < 1e-6;
    if (process.env.MENTAT_UICHECK_SHOW) console.log(str(boxes), str(own), str(got.said));
    const rows = Object.values(own).reduce((n, one) => n + one.rows, 0);
    ok(rows > 100 && boxes.length === Object.keys(own).length && boxes.every((x) => [x.n, ...x.box].every((v, i) => near(v, own[x.name]?.n[i]))) && got.rows === rows,
      `the ${boxes.length} boxes over ${rows.toLocaleString("en")} wafers have the counts, quartiles, medians and ends that Snowflake computes`);
    ok((await text(".an-from")).includes(`${rows.toLocaleString("en")} rows`) && await run(`document.querySelectorAll(".an-page .ch-box svg *").length > 10`), "they are drawn, and the line below says how many rows");
  };

  await until("the page", () => run(`!!window.mentatApp && !!document.activeElement?.closest("#input")`));
  await run(`window.__ran = []; window.addEventListener("message", (e) => { if (e.data?.type === "analysis_ran") window.__ran.push(e.data); })`);
  await run(`mentatApp.Files.openFile("yield.mentat")`);
  await until("the analysis", async () => (await text(".an-from")) === "Not run yet");
  await click(".an-run");
  await form();
  ok((await text(".an-sign h2")) === `${account}.snowflakecomputing.com` && str(await shown()) === lines(LOTS[0], first), "Run shows the server and the whole query first");
  await shot("1-first");
  await sleep(400);
  await run(`document.querySelector(".an-sign .yn.yes").click()`);
  await sleep(1500);
  ok(!helpers() && await run(`!!document.querySelector(".an-sign") && !document.querySelector(".an-bad") && window.__ran.filter((m) => m.sign).length === 1`), "until the person clicks, and for a click by a script, mentat starts nothing that could reach Snowflake");

  await click(`.an-sign .fv-turn button`, "With a key file");
  await signIn(NOBODY, KEY);
  await until("the refusal", () => run(`!!document.querySelector(".an-bad")`), 240000);
  await form();
  console.log("     a wrong user: " + await text(".an-bad"));
  ok((await text(".an-bad")).includes(`for ${NOBODY}. Check the user name.`), "a wrong user is refused, and it says to look at the name");
  await shot("2-wrong-user");
  await signIn(user, wrong);
  await until("the refusal", async () => (await text(".an-bad")).includes(user), 30000);
  await form();
  console.log("     a wrong key: " + await text(".an-bad"));
  ok((await text(".an-bad")).includes("the public half of this key"), "a wrong key is refused, and it says what the key needs");
  ok(!Object.keys(kept()).length, "neither is remembered");
  await shot("3-wrong-key");
  ok(!reached(first).length, "Snowflake's own list has no such query so far");

  await again();
  await signIn(user, KEY);
  await until("the columns", () => run(`!!document.querySelector(".qp-ok:not(.off)")`), 60000);
  ok((await text(".qp-list")).includes("4 columns") && !reached(first).length, "after the sign-in its 4 columns are there, and the query hasn't run");
  await shot("4-columns");
  await clickRun();
  const got = await charts();
  await same(LOTS[0], got);
  await shot("5-charts");
  ok(helpers(), "mentat's program for Snowflake is there now, so its absence before meant something");
  const went = reached(first);
  ok(went.length === 1 && went[0][0] === "SELECT" && went[0][2] === "SUCCESS", `Snowflake's own list has it once, as the role ${went[0]?.[1]}`);
  const login = kept()[`snowflake/${account}/mentat_test`];
  ok(login?.user === user && login.key_file === KEY && !str(kept()).includes("PRIVATE KEY") && (fs.statSync(path.join(data, "databases.json")).mode & 0o77) === 0, "mentat keeps the user and where the key file is, not the key, and only this account can read that");

  await again();
  await click(".an-run");
  await charts();
  ok(reached(first).length === 2, "the same query runs again without a question");

  const second = nonce();
  save(LOTS[1], second);
  await again();
  await click(".an-run");
  await form();
  ok(str(await shown()) === lines(LOTS[1], second) && !(await run(`!!document.querySelector(".an-sign .fv-turn")`)) && (await text(".an-sign .yn.yes")) === "Read columns", "a changed query is shown again, without a new sign-in");
  await shot("6-changed");
  ok(!reached(second).length, "and hasn't reached Snowflake");
  await again();
  await clickRun();
  const all = await charts();
  await same(LOTS[1], all);
  ok(reached(second).length === 1, "after the click it has");

  const tools = all.charts.box.compare.boxes.slice(0, 2).map((x) => x.name);
  await again();
  await click(".an-query-open");
  await until("the query", () => run(`!!document.querySelector(".qp-list")`));
  await run(`[...document.querySelectorAll(".qp-list .qp-row")].find((r) => r.querySelector("span").textContent === "ETCH_TOOL").click()`);
  await until("the tools that the run saw", async () => (await text(".qp-side")).includes(tools[0]));
  for (const t of tools) await run(`[...document.querySelectorAll(".qp-side .qp-row")].find((r) => r.textContent === ${str(t)}).click()`);
  await until("the filter in the query", async () => (await text(".an-query")).includes(`ETCH_TOOL: ${tools.join(", ")}`));
  await shot("7-filter");
  await clickRun();
  const some = await charts(), own = truth(LOTS[1]), rows = tools.reduce((n, t) => n + own[t].rows, 0);
  ok(str(some.charts.box?.compare?.boxes.map((x) => x.name)) === str(tools) && some.rows === rows && rows < all.rows, `with two tools chosen only their ${rows.toLocaleString("en")} wafers come`);
  ok(reached(second).length === 2, "and that is a query of its own");
  ok(!b.errors.length, "the page had no error");
}

let failed = 0, last = async () => {};
for (const s of ["SIGINT", "SIGTERM", "SIGHUP"]) process.on(s, async () => { await end(); process.exit(1); });  // the folder names the account
try { await main(); } catch (e) { failed = 1; console.error("FAIL " + e.message); await last().catch((x) => console.error(x.message)); } finally { await end(); }
await until("its end", () => !helpers(), 12000).catch(() => {});  // it signs off first
if (helpers()) { failed = 1; console.error("FAIL mentat's program for Snowflake is still there"); }
process.exit(failed);
