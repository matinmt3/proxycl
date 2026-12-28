// Execute the shipped client with a small DOM substitute; no browser or npm packages.
const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

class Element {
  constructor() {
    this.value = "";
    this.classList = {toggle() {}};
    this.children = [];
    this.listeners = {};
  }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  setAttribute() {}
  removeAttribute() {}
  addEventListener(type, callback) { this.listeners[type] = callback; }
  focus() {}
  select() {}
}

function client() {
  const elements = new Map();
  const listeners = {};
  const element = id => {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  };
  element("protocol").value = "all";
  element("sortBy").value = "score";
  element("limit").value = "10";
  const context = vm.createContext({
    URL, URLSearchParams, AbortController, Map, console, atob,
    location: {search: ""}, history: {replaceState() {}}, navigator: {},
    setTimeout() { return 0; }, clearTimeout() {},
    fetch() { return new Promise(() => {}); },
    document: {hidden: false, getElementById: element,
      createElement() { return new Element(); }, addEventListener(type, fn) { listeners[type] = fn; }},
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, "../dashboard/dashboard.js"), "utf8"), context);
  return {context, element, listeners};
}

function strongRow(extra = {}) {
  return {
    server: "proxy.example", port: 443, source: "fixture", rank: 1, evidence_expires_at: Date.now() / 1000 + 1800,
    secret: "00112233445566778899aabbccddeeff",
    tg_link: "tg://proxy?server=proxy.example&port=443&secret=00112233445566778899aabbccddeeff",
    verification_profile: "telegram_session", strict_eligible: true,
    attempts: 3, successes: 3, strict_successes: 3, success_rate: 1,
    dc_ids_verified: [2, 4], ping_count: 9,
    telegram_median_ms: 100, telegram_p95_ms: 120, telegram_jitter_ms: 5,
    reliability_lower_bound: .4385, avg_latency_ms: 2000, stability: .9, score: .8,
    strict_policy: {min_successes: 3, min_success_rate: .8, required_dc_ids: [2,4], min_ping_count: 3, max_p95_ms: 1500, max_jitter_ms: 500},
    ...extra,
  };
}

function allText(element) {
  return [element.textContent || "", ...element.children.map(allText)].join(" ");
}

test("choice controls send scope and selected IDs, separate from the new scan byte cap", () => {
  const {context, element} = client();
  element("control-network").value = "home";
  element("control-scope").value = "all";
  element("choice-goal").value = "download";
  element("control-data-mib").value = "12";
  assert.equal(vm.runInContext("controlPayload('start').data_mib", context), 12);
  assert.equal(vm.runInContext("controlPayload('resume').data_mib", context), 12);
  assert.equal(vm.runInContext("controlPayload('quick-open').data_mib", context), undefined);
  vm.runInContext("compareSelection.add('a'.repeat(64))", context);
  assert.deepEqual(JSON.parse(vm.runInContext("JSON.stringify(controlPayload('compare'))", context)),
    {action: "compare", mode: "mtproto", network:"home", goal:"download", candidate_ids:["a".repeat(64)]});
  element("control-data-mib").value = "8589934592";
  assert.throws(() => vm.runInContext("controlPayload('start')", context), /MiB/);
});

test("quick link requires this job, matching endpoint and fresh proof at click time", () => {
  const {context, element} = client();
  const proof = strongRow({candidate_id:"a".repeat(64), provisional:false, evidence_status:"fresh"});
  const now = Date.now() / 1000;
  const entry = {candidate_id:proof.candidate_id, server:proof.server, port:443, link:proof.tg_link,
                 tested_at:now - 2, expires_at:now + 60, proof};
  context.job = {id:"one", state:"complete", action:"quick-open", choice:{mode:"mtproto", goal:"message", network:"home", choices:[entry]}};
  element("choice-goal").value = "message";
  vm.runInContext("network='home'; choiceJob='one'; controlJob=job; renderChoice()", context);
  const actions = () => element("choice-result").children.flatMap(row => row.children.filter(child => child.href));
  const first = actions()[0];
  assert.ok(first?.href);
  let blocked = false;
  vm.runInContext("resetChoices(); network='mobile'", context);
  first.listeners.click({preventDefault() {blocked=true;}});
  assert.equal(blocked, true);
  assert.equal(actions().length, 0);
  vm.runInContext("network='home'; choiceJob='one'; renderChoice()", context);
  const second = actions()[0];
  entry.expires_at = now - 1;
  blocked = false;
  second.listeners.click({preventDefault() {blocked=true;}});
  assert.equal(blocked, true);
  entry.expires_at = now + 60;
  entry.link = proof.tg_link.replace("proxy.example", "other.example");
  vm.runInContext("renderChoice()", context);
  assert.equal(actions().length, 0);
});

test("paused polls still remove a quick-open link at its own expiry", () => {
  const {context, element} = client();
  let clock = Date.now();
  const proof = strongRow({candidate_id:"a".repeat(64), provisional:false, evidence_status:"fresh"});
  const row = {candidate_id:proof.candidate_id, server:proof.server, port:443, link:proof.tg_link,
               tested_at:(clock - 1000)/1000, expires_at:(clock + 1000)/1000, proof};
  context.Date = class extends Date { static now() {return clock;} };
  let callback;
  context.setTimeout = (fn, delay) => { assert.equal(delay,1000); callback=fn; return 1; };
  context.job = {id:"one",state:"complete",action:"quick-open",choice:{mode:"mtproto",network:"home",goal:"message",choices:[row]}};
  element("choice-goal").value = "message";
  vm.runInContext("paused=true; network='home'; choiceJob='one'; controlJob=job; renderChoice()",context);
  assert.ok(element("choice-result").children[0].children.some(child=>child.href));
  clock += 1000; callback();
  assert.equal(element("choice-result").children.length,0);
});

function webRow(path = "base/path", dd = false) {
  const inner = (dd ? "dd" : "") + "00112233445566778899aabbccddeeff";
  const server = "relay.example" + (path ? "/" + path : "");
  const encoded = path ? Buffer.concat([Buffer.from([0x70]), Buffer.from(inner, "hex")]).toString("base64url") : inner;
  const query = new URLSearchParams({server, secret: encoded});
  return strongRow({kind: "webproxy", protocol: "webproxy", server, secret: inner, tg_link: "tg://webproxy?" + query, web_link: "https://t.me/webproxy?" + query});
}

test("WEB relay actions match path and inner secret while keeping all strict gates", () => {
  const {context} = client();
  vm.runInContext("mode = 'webproxy'", context);
  for (const path of ["", "base/path"]) for (const dd of [false, true]) {
    context.row = webRow(path, dd);
    assert.equal(vm.runInContext("safeConnection(row)", context), context.row.tg_link);
  }
  for (const extra of [
    {strict_eligible: false}, {ping_count: 1}, {dc_ids_verified: [2]}, {protocol: "mtproto"},
    {tg_link: "tg://proxy?server=relay.example&port=443&secret=00112233445566778899aabbccddeeff"},
    {web_link: webRow("other").web_link}, {tg_link: webRow("other").tg_link},
    {web_link: webRow().web_link + "&port=443"},
    {web_link: webRow().web_link.replace("t.me", "evil.example")},
    {web_link: "https://t.me/webproxy?server=relay.example%2Fbase%2Fpath&secret=00112233445566778899aabbccddeeff"},
  ]) {
    context.row = {...webRow(), ...extra};
    assert.equal(vm.runInContext("safeConnection(row)", context), null);
  }
});

test("WEB direct app action and HTTPS copy stay distinct and show compatibility limitation", () => {
  const {context} = client();
  vm.runInContext("mode = 'webproxy'", context);
  context.row = webRow();
  const card = vm.runInContext("resultCard(row)", context);
  const text = allText(card);
  assert.match(text, /اتصال Telegram WEB/);
  assert.match(text, /کپی لینک HTTPS وب/);
  assert.match(text, /تلگرام سازگار با WEB/);
  assert.match(text, /لینک HTTPS.*درست باز نشود/);
  assert.doesNotMatch(text, /relay.example\/base\/path:443/);
});

test("control payloads separate ALL count time and explicit resume target", () => {
  const {context, element} = client();
  element("control-network").value = "MOBILE";
  element("control-scope").value = "all";
  assert.deepEqual(JSON.parse(vm.runInContext("JSON.stringify(controlPayload('start'))", context)), {action: "start", mode: "mtproto", network: "mobile"});
  element("control-scope").value = "count";
  element("control-count").value = "25";
  assert.equal(vm.runInContext("controlPayload('start').count", context), 25);
  element("control-scope").value = "10";
  assert.equal(vm.runInContext("controlPayload('start').minutes", context), 10);
  element("control-resume-kind").value = "recheck";
  assert.equal(vm.runInContext("controlPayload('resume').command", context), "recheck");
  assert.equal(vm.runInContext("controlPayload('resume').minutes", context), undefined);
});

test("invalid control fields never become shell commands or scan payloads", () => {
  const {context, element} = client();
  element("control-scope").value = "all";
  for (const network of ["../mobile", "CON", "wifi;echo", "", "a".repeat(33)]) {
    element("control-network").value = network;
    assert.throws(() => vm.runInContext("controlPayload('start')", context), /نام شبکه/);
  }
  element("control-network").value = "wifi";
  element("control-scope").value = "count";
  for (const count of ["0", "1000001", "1.5", "25;echo", ""]) {
    element("control-count").value = count;
    assert.throws(() => vm.runInContext("controlPayload('start')", context), /تعداد باید/);
  }
});

test("single active job disables new scans and only its matching scope can stop", () => {
  const {context, element} = client();
  vm.runInContext("controlToken = 'local-token'; controlJob = {mode:'webproxy',network:'mobile',state:'running'}; mode='mtproto'; network='mobile'; renderControl()", context);
  assert.equal(element("control-start").disabled, true);
  assert.equal(element("control-resume").disabled, true);
  assert.equal(element("control-stop").disabled, true);
  vm.runInContext("mode='webproxy'; renderControl()", context);
  assert.equal(element("control-stop").disabled, false);
  vm.runInContext("controlJob.state='stopping'; renderControl()", context);
  assert.equal(element("control-stop").disabled, true);
});

test("plain quality reasons describe observed reconnect and latency limits", () => {
  const {context} = client();
  context.row = strongRow({attempts: 8, strict_successes: 7});
  assert.match(vm.runInContext("qualityReason(row, true)", context), /شکست اتصال مجدد/);
  context.row = strongRow({telegram_p95_ms: 1000});
  assert.match(vm.runInContext("qualityReason(row, true)", context), /پاسخ تلگرام کندتر/);
  context.row = strongRow();
  assert.match(vm.runInContext("qualityReason(row, true)", context), /نمونهٔ کوتاه/);
});

test("strict cards show encrypted Telegram RTT and counts rather than download speed", () => {
  const {context} = client();
  context.row = strongRow();
  const card = vm.runInContext("resultCard(row)", context);
  const text = allText(card);
  assert.match(text, /Telegram RTT p95.*120 ms/);
  assert.match(text, /3\s*\/\s*3/);
  assert.match(text, /مدت آزمون.*2000 ms/);
  assert.match(text, /9 پاسخ پینگ معتبر/);
  assert.doesNotMatch(text, /download|Mbps|MB\/s|Speed:/i);
});

test("fast single-sample and malformed proof never get usable Telegram actions", () => {
  const {context} = client();
  for (const extra of [
    {attempts: 1, successes: 1, strict_successes: 1, ping_count: 3, avg_latency_ms: 1},
    {verification_profile: "transport"}, {strict_policy: null}, {dc_ids_verified: [2]},
    {ping_count: 8}, {telegram_p95_ms: 1501}, {strict_eligible: "true"},
  ]) {
    context.row = strongRow(extra);
    assert.equal(vm.runInContext("safeConnection(row)", context), null);
  }
  context.row = strongRow();
  assert.equal(vm.runInContext("safeConnection(row)", context), context.row.tg_link);
});

test("legacy snapshot is transport evidence and requests a strict rescan", () => {
  const {context, element} = client();
  context.current = {state: "ready", summary: {verified: 1}, source_reports: [], rows: [strongRow({verification_profile: undefined, strict_policy: undefined, attempts: 1, successes: 1})]};
  vm.runInContext("render(current, true)", context);
  assert.match(element("verification-status").textContent, /شواهد اتصال.*دوباره آزمون/);
  const text = allText(element("results"));
  assert.match(text, /نمونه کافی نیست/);
  assert.doesNotMatch(text, /Telegram session verified/);
  assert.equal(element("count-verified").textContent, "0");
});

test("Telegram latency sorting uses p95 instead of connection setup duration", () => {
  const {context, element} = client();
  context.current = {rows: [strongRow({rank: 1, avg_latency_ms: 1, telegram_p95_ms: 400}), strongRow({rank: 2, avg_latency_ms: 2000, telegram_p95_ms: 120})]};
  element("sortBy").value = "telegram_p95_ms";
  assert.deepEqual(Array.from(vm.runInContext("filteredRows(current).rows.map(row => row.rank)", context)), [2,1]);
});

test("a strict snapshot label cannot promote missing proof into counters or badges", () => {
  const {context, element} = client();
  context.current = {state: "ready", source_reports: [],
    summary: {verification_profile: "telegram_session", tested: 1, verified: 1, strict_verified: 1, transport_reachable: 1},
    rows: [strongRow({strict_policy: undefined})]};
  vm.runInContext("render(current, true)", context);
  assert.equal(element("count-verified").textContent, "0");
  assert.match(element("verification-status").textContent, /آزمون دقیق معتبر نیست/);
  assert.equal(element("results").children.length, 0);
});

test("web copy actions accept default ports, SOCKS and IPv6", () => {
  const {context} = client();
  vm.runInContext("mode = 'web'", context);
  for (const row of [
    {server: "proxy.example", port: 80, protocol: "http", uri: "http://proxy.example:80"},
    {server: "proxy.example", port: 443, protocol: "https", uri: "https://proxy.example:443"},
    {server: "proxy.example", port: 1080, protocol: "socks5", uri: "socks5://proxy.example:1080"},
    {server: "2001:db8::1", port: 8080, protocol: "http", uri: "http://[2001:db8::1]:8080"},
  ]) {
    context.row = {...row, evidence_expires_at: Date.now() / 1000 + 1800};
    assert.equal(vm.runInContext("safeConnection(row)", context), row.uri);
  }
});

test("connection actions reject credentials, wrong endpoints and injected schemes", () => {
  const {context} = client();
  vm.runInContext("mode = 'web'", context);
  for (const uri of ["javascript:alert(1)", "http://other.example:80", "http://user:pass@proxy.example:80", "http://proxy.example:80/#unsafe"]) {
    context.row = {server: "proxy.example", port: 80, protocol: "http", uri};
    assert.equal(vm.runInContext("safeConnection(row)", context), null);
  }
  vm.runInContext("mode = 'mtproto'", context);
  context.row = strongRow();
  assert.equal(vm.runInContext("safeConnection(row)", context), context.row.tg_link);
  context.row.tg_link += "&port=80";
  assert.equal(vm.runInContext("safeConnection(row)", context), null);
});

test("default top ten keeps the published ranking and filters before limiting", () => {
  const {context, element} = client();
  vm.runInContext("mode = 'web'", context);
  context.snapshot = {rows: Array.from({length: 12}, (_, index) => ({
    rank: index + 1, server: `proxy-${index}.example`, source: index % 2 ? "other" : "feed",
    protocol: index % 2 ? "socks5" : "http", score: 1 - index / 100,
    avg_latency_ms: index === 11 ? null : 100 - index,
  }))};
  assert.equal(vm.runInContext("filteredRows(snapshot).rows.length", context), 10);
  assert.deepEqual(Array.from(vm.runInContext("filteredRows(snapshot).rows.map(row => row.rank)", context)), [1,2,3,4,5,6,7,8,9,10]);
  element("protocol").value = "socks5";
  element("search").value = "OTHER";
  assert.equal(vm.runInContext("filteredRows(snapshot).total", context), 6);
  element("sortBy").value = "avg_latency_ms";
  assert.equal(vm.runInContext("filteredRows(snapshot).rows.at(-1).rank", context), 12);
});

test("refresh replaces same-count, same-second snapshots and source health", () => {
  const {context, element} = client();
  context.current = {state: "ready", summary: {completed_at: "2026-10-08T12:00:00+00:00"},
    rows: [{rank: 1, server: "first.example", port: 443, score: .8, source: "feed"}],
    source_reports: [{name: "feed", status: "ok", count: 1}]};
  vm.runInContext("render(current)", context);
  context.current = {...context.current,
    rows: [{rank: 1, server: "second.example", port: 443, score: .8, source: "feed"}],
    source_reports: [{name: "feed", status: "ok", count: 9}]};
  vm.runInContext("render(current)", context);
  assert.equal(element("results").children[0].children[0].children[1].children[0].textContent, "second.example:443");
  assert.equal(element("source-list").children[0].textContent, "feed · ok · 9 نامزد");
  context.current.summary.run_id = "one";
  vm.runInContext("render(current)", context);
  context.current.summary.run_id = "two";
  vm.runInContext("render(current)", context);
  assert.match(vm.runInContext("renderedIdentity", context), /two/);
});

test("Telegram Web Link uses matched HTTPS share links and never HTTP proxy URIs", () => {
  const {context, element} = client();
  vm.runInContext("selectMode('telegram')", context);
  assert.equal(vm.runInContext("mode", context), "telegram");
  assert.match(element("mode-title").textContent, /MTProto/);
  assert.equal(element("protocol-field").hidden, true);
  context.row = strongRow({server: "proxy.example", port: 443, secret: "00112233445566778899aabbccddeeff",
    web_link: "https://t.me/proxy?server=proxy.example&port=443&secret=00112233445566778899aabbccddeeff",
    uri: "http://proxy.example:443"});
  assert.equal(vm.runInContext("safeConnection(row)", context), context.row.web_link);
  for (const prefix of ["http://t.me/proxy", "https://t.me.evil.example/proxy", "https://t.me:8443/proxy", "https://user@t.me/proxy", "https://t.me/other"]) {
    context.row.web_link = prefix + "?server=proxy.example&port=443&secret=00112233445566778899aabbccddeeff";
    assert.equal(vm.runInContext("safeConnection(row)", context), null);
  }
});

test("three RTL keyboard tabs cycle and legacy share format remains supported", () => {
  const {context, element} = client();
  const arrow = {key: "ArrowRight", preventDefault() {}};
  for (const expected of ["web", "webproxy", "mtproto"]) {
    const current = vm.runInContext("mode", context);
    element(`tab-${current}`).listeners.keydown(arrow);
    assert.equal(vm.runInContext("mode", context), expected);
  }
  element("tab-mtproto").listeners.keydown({key: "End", preventDefault() {}});
  assert.equal(vm.runInContext("mode", context), "web");
  assert.match(element("mode-title").textContent, /HTTP.*SOCKS/);
  assert.equal(element("protocol-field").hidden, false);
});

test("interrupted scans display partial results and skipped candidates accurately", () => {
  const {context, element} = client();
  context.current = {state: "ready", summary: {completed_at: "2026-10-08T12:00:00+00:00",
    interrupted: true, selected: 8, tested: 3, skipped: 5, verified: 1, eligible: 1},
    rows: [{rank: 1, server: "partial.example", port: 443, source: "feed", score: .8}], source_reports: []};
  vm.runInContext("render(current, true)", context);
  assert.equal(element("partial-note").hidden, false);
  assert.match(element("partial-note").textContent, /اسکن متوقف شد.*موقت/);
  assert.match(element("scan-meta").textContent, /آزموده‌نشده: 5/);
  assert.match(element("scan-time-label").textContent, /توقف/);
  assert.equal(element("count-tested").textContent, "3");
  assert.equal(element("tested-description").textContent, "نامزدهای دارای نمونه");
  assert.match(element("results-title").textContent, /موقت/);
});

test("Telegram share links require a valid row secret and matching decoded identity", () => {
  const {context} = client();
  vm.runInContext("selectMode('telegram')", context);
  context.row = strongRow({web_link: "https://t.me/proxy?server=proxy.example&port=443&secret=00112233445566778899aabbccddeeff"});
  for (const secret of [undefined, null, false, 1, "", "abcdefghijklmnop"]) {
    context.row.secret = secret;
    assert.equal(vm.runInContext("safeConnection(row)", context), null);
  }
  context.row.secret = Buffer.from("00112233445566778899aabbccddeeff", "hex").toString("base64url");
  assert.equal(vm.runInContext("safeConnection(row)", context), context.row.web_link);
  context.row.secret = "dd00112233445566778899aabbccddeeff";
  assert.equal(vm.runInContext("safeConnection(row)", context), null);
  const key = "fa".repeat(16);
  for (const hex of [key, "dd" + key, "ee" + key + Buffer.from("example.org").toString("hex")]) {
    context.row.secret = Buffer.from(hex, "hex").toString("base64url");
    context.row.web_link = `https://t.me/proxy?server=proxy.example&port=443&secret=${hex}`;
    assert.equal(vm.runInContext("safeConnection(row)", context), context.row.web_link);
  }
});

function liveProgress(extra = {}) {
  return {version: 1, mode: "mtproto", network: "mobile", command: "best10", run_id: "live-1",
    updated_at: new Date().toISOString(), stage: "finalists", completed: 2, total: 20,
    qualified: 1, remaining_seconds: 90, active: true, resumable: true, ...extra};
}

test("live stage updates even while the saved result run ID stays the same", () => {
  const {context, element} = client();
  context.current = {state: "missing", rows: [], summary: {run_id: "same"}, source_reports: [], network: "mobile", progress: liveProgress()};
  vm.runInContext("render(current)", context);
  assert.match(element("progress-label").textContent, /بازآزمایی پایدار/);
  assert.match(element("progress-meta").textContent, /2 \/ 20.*1 واجد شرایط.*حدود 2 دقیقه/);
  assert.equal(element("scan-progress").value, 2);
  assert.equal(element("network-label").textContent, "شبکه: mobile");
  context.current.progress.completed = 3;
  vm.runInContext("render(current)", context);
  assert.equal(element("scan-progress").value, 3);
  assert.equal(element("results").children.length, 0);
});

test("HTTP single-stage testing is a supported live stage", () => {
  const {context, element} = client();
  vm.runInContext("mode='web'", context);
  context.current = {state: "missing", rows: [], summary: {}, source_reports: [], network: "mobile", progress: liveProgress({mode: "web", stage: "testing"})};
  vm.runInContext("render(current, true)", context);
  assert.equal(element("scan-progress").value, 2);
  assert.match(element("progress-label").textContent, /آزمون پروکسی/);
  assert.match(element("progress-meta").textContent, /2 \/ 20/);
});

test("resume and recheck commands keep the exact mode and safe network label", () => {
  const {context, element} = client();
  context.current = {state: "missing", rows: [], summary: {}, source_reports: [], network: "mobile", progress: liveProgress({active: false, stage: "stopped", command: "recheck"})};
  vm.runInContext("render(current)", context);
  assert.equal(element("copy-resume").hidden, false);
  assert.equal(vm.runInContext("terminalCommand(current, true)", context), "python main.py recheck --mode mtproto --network mobile --resume");
  assert.equal(vm.runInContext("terminalCommand(current, false, true)", context), "python main.py recheck --mode mtproto --network mobile");
  context.current.network = "wifi; arbitrary command";
  assert.match(vm.runInContext("terminalCommand(current)", context), /--network default$/);
  assert.doesNotMatch(vm.runInContext("terminalCommand(current)", context), /arbitrary/);
});

test("completed progress never offers resume even when an older writer left the flag enabled", () => {
  const {context, element} = client();
  for (const total of [0, 5]) {
    context.current = {state: "ready", rows: [], summary: {}, source_reports: [], network: "mobile", progress: liveProgress({stage: "complete", active: false, total, completed: total, qualified: 0, resumable: true})};
    vm.runInContext("render(current, true)", context);
    assert.equal(element("copy-resume").hidden, true);
    assert.match(element("progress-label").textContent, /آزمون کامل شد/);
    assert.doesNotMatch(element("progress-meta").textContent, /اسکن ذخیره‌شده را ادامه دهید/);
  }
});

test("stale heartbeat is never shown as an active scan or resumable instruction", () => {
  const {context, element} = client();
  context.current = {state: "missing", rows: [], summary: {}, source_reports: [], network: "mobile", progress_state: "stale", progress: liveProgress({updated_at: new Date(Date.now() - 600000).toISOString()})};
  vm.runInContext("render(current)", context);
  assert.match(element("progress-meta").textContent, /پیام فعالیت قدیمی/);
  assert.equal(element("copy-resume").hidden, true);
  assert.equal(element("scan-progress").value, 0);
});

test("history is plain past evidence and cannot create connection actions", () => {
  const {context, element} = client();
  context.current = {state: "missing", rows: [], summary: {}, source_reports: [], network: "mobile", history: [
    {mode: "mtproto", network: "mobile", server: "<script>alert(1)</script>", port: 443, last_tested: Date.now()/1000,
      successes: 7, attempts: 8, p95_ms: 120, qualified: true, historical_successes: 14, historical_attempts: 16, run_count: 2,
      tg_link: "tg://proxy"},
    {mode: "mtproto", network: "other", server: "other-network", port: 443}, null,
  ]};
  vm.runInContext("render(current)", context);
  const history = element("history-list");
  assert.equal(history.children.length, 1);
  assert.match(allText(history), /در آن زمان واجد شرایط.*14 \/ 16 در 2 اجرا/);
  assert.equal(history.children[0].children.length, 0);
  assert.equal(element("results").children.length, 0);
});

test("staged labels never promote baseline evidence below the final policy", () => {
  const {context, element} = client();
  const row = strongRow();
  row.strict_policy.min_successes = 7;
  context.current = {state: "ready", source_reports: [], rows: [row], summary: {
    strategy: "staged", stage: "stopped", provisional: true, interrupted: true,
    verification_profile: "telegram_session", tested: 1, verified: 1, strict_verified: 1, transport_reachable: 1,
  }};
  vm.runInContext("render(current, true)", context);
  assert.equal(element("count-verified").textContent, "0");
  assert.equal(element("results").children.length, 0);
  assert.match(element("partial-note").textContent, /موقت: بازآزمایی پایدار نهایی کامل نشده/);
});

test("source quality and cooldown remain visible with attribution counts", () => {
  const {context, element} = client();
  context.current = {state: "ready", rows: [], summary: {}, source_reports: [
    {name: "feed", status: "error", count: 0, checked: 9, qualified: 2, cooldown_until: Date.now()/1000 + 1800, error: "Cooling down"},
  ]};
  vm.runInContext("render(current, true)", context);
  assert.match(allText(element("source-list")), /9 آزموده.*2 واجد شرایط هنگام آزمون.*تلاش بعدی.*Cooling down/);
  assert.equal(element("source-summary").textContent, "منابع دریافت‌شده: 0 / 1 · 0 محتوای متفاوت · 0 حساب ناشر شناخته‌شده");
});


test("expired and undated evidence never creates usable links; fresh provisional remains explicit", () => {
  const {context} = client();
  for (const evidence_expires_at of [undefined, null, Date.now()/1000 - 1]) {
    context.row = strongRow({evidence_expires_at, provisional: true});
    assert.equal(vm.runInContext("safeConnection(row)", context), null);
  }
  context.row = strongRow({provisional: true});
  assert.equal(vm.runInContext("safeConnection(row)", context), context.row.tg_link);
  assert.match(allText(vm.runInContext("resultCard(row)", context)), /موقت/);
});

test("a cached connect click rechecks expiry even before polling refresh", () => {
  const {context} = client();
  context.row = strongRow();
  const card = vm.runInContext("resultCard(row)", context);
  const nodes = current => [current, ...current.children.flatMap(nodes)];
  const link = nodes(card).find(item => item.href === context.row.tg_link);
  assert.ok(link);
  context.row.evidence_expires_at = Date.now()/1000 - 1;
  let prevented = false;
  link.listeners.click({preventDefault() { prevented = true; }});
  assert.equal(prevented, true);
});

test("server-rejected evidence stays unusable even when its saved expiry is in the future", () => {
  const {context, element} = client();
  for (const evidence_status of ["invalid", "missing", "expired"]) {
    context.row = strongRow({evidence_status});
    assert.equal(vm.runInContext("safeConnection(row)", context), null);
    context.current = {state: "ready", summary: {}, source_reports: [], rows: [context.row]};
    vm.runInContext("render(current, true)", context);
    assert.match(element("freshness").textContent, /بازآزمایی لازم/);
  }
});

test("favourite clicks carry the rendered identity as well as rank", () => {
  const {context} = client();
  vm.runInContext("controlToken='local-token'; libraryAction=payload=>{globalThis.sent=payload}", context);
  context.row = strongRow({candidate_id: "a".repeat(64)});
  const card = vm.runInContext("resultCard(row)", context);
  const nodes = current => [current, ...current.children.flatMap(nodes)];
  nodes(card).find(item => item.textContent === "افزودن به علاقه‌مندی").listeners.click();
  assert.equal(context.sent.candidate_id, context.row.candidate_id);
  assert.equal(context.sent.rank, 1);
});

test("MTProto output format changes presentation without changing connection identity", () => {
  const {context, element} = client();
  context.row = strongRow();
  element("link-format").value = "https";
  element("link-format").listeners.change();
  const share = vm.runInContext("shareConnection(safeConnection(row))", context);
  assert.equal(share, context.row.tg_link.replace("tg://proxy", "https://t.me/proxy"));
  assert.equal(vm.runInContext("mode", context), "mtproto");
  const nodes = current => [current, ...current.children.flatMap(nodes)];
  const card = vm.runInContext("resultCard(row)", context);
  assert.equal(nodes(card).find(item => item.href).href, share);
  element("limit").value = "100";
  context.snapshot = {rows: Array.from({length: 20}, (_, index) => strongRow({rank: index + 1}))};
  assert.equal(vm.runInContext("filteredRows(snapshot).rows.length", context), 10);
});

test("theme switches persist without requiring network or account data", () => {
  const {context, element} = client();
  const saved = {};
  context.localStorage = {setItem(key, value) { saved[key] = value; }};
  element("theme-toggle").listeners.click();
  assert.equal(saved["revmamad-theme"], "light");
  assert.equal(element("theme-toggle").textContent, "حالت تیره");
  element("theme-toggle").listeners.click();
  assert.equal(saved["revmamad-theme"], "dark");
});


test("media reports render separate measurements without exposing account or connection fields", () => {
  const {context, element} = client();
  context.report = {schema_version: 1, experimental: true, network_profile: "default", status: "complete", created_at: Date.now()/1000, logout_status: "confirmed", observed_bytes: 80*1048576, downloaded_bytes: 80*1048576, budget_bytes: 100*1048576, elapsed_seconds: 10, ranked_candidate_ids: ["a".repeat(64)], phone: "PRIVATE_PHONE", results: [{candidate_id: "a".repeat(64), status: "complete", network_profile: "default", completed_rounds: 2, proof_expires_at: Date.now()/1000 - 5, median_mbps: 12, median_ttfb_ms: 100, stalls: 0, secret: "PRIVATE_SECRET", rounds: [{status: "complete", bytes: 8*1048576, mbps: 12, elapsed_seconds: 1, short_sample: true}]}]};
  vm.runInContext("renderMedia(report)", context);
  const text = allText(element("media-report"));
  assert.match(text, /رتبهٔ مدیا 1/);
  assert.match(text, /12.00 Mbps/);
  assert.match(text, /تأیید اتصال فعلی نیست/);
  assert.match(text, /اطمینان محدود/);
  assert.doesNotMatch(text, /PRIVATE|tg:\/\//);
  context.report.network_profile = "mobile";
  vm.runInContext("renderMedia(report)", context);
  assert.match(allText(element("media-report")), /گزارش مدیای معتبر موجود نیست/);
});


test("personal source mutation cannot be overwritten by an older in-flight library response", async () => {
  const {context, element} = client();
  let releaseOld;
  let lists = 0;
  const source = {id: "a".repeat(64), name: "personal", personal: true, enabled: true};
  context.fetch = async (_url, options) => {
    const action = JSON.parse(options.body).action;
    if (action === "list") {
      lists += 1;
      if (lists === 1) return new Promise(resolve => { releaseOld = () => resolve({ok: true, json: async () => ({sources: [source], favourites: []})}); });
      return {ok: true, json: async () => ({sources: [{...source, enabled: false}], favourites: []})};
    }
    return {ok: true, json: async () => action === "media_report" ? {report: null} : {saved: true}};
  };
  vm.runInContext("controlToken='test-token'; refreshControl=async()=>{}; refresh=()=>{}", context);
  const first = vm.runInContext("refreshLibrary()", context);
  await vm.runInContext("libraryAction({action:'source_toggle',id:'a'.repeat(64),enabled:false})", context);
  releaseOld();
  await first;
  assert.equal(lists, 2);
  assert.match(allText(element("library-sources")), /غیرفعال/);
  assert.equal(element("library-sources").children[0].children[1].textContent, "فعال کردن");
});

test("the command preview and clipboard match count, time, network and budget from the scan form", async () => {
  const {context, element} = client();
  vm.runInContext("controlToken='local'", context);
  element("control-network").value = "Mobile";
  element("control-scope").value = "2";
  element("control-data-mib").value = "8";
  const writes = [];
  context.navigator.clipboard = {writeText: text => writes.push(text)};
  const click = (id = "copy-command") => element(id).listeners.click({currentTarget:element(id)});
  const prefix = "python main.py best10 --mode mtproto ";
  await click();
  assert.equal(writes[0], prefix + "--minutes 2 --data-mib 8 --network mobile");
  element("control-scope").value = "count";
  element("control-count").value = "23";
  element("control-data-mib").value = "6";
  element("control-count").listeners.input();
  assert.equal(element("scan-command").textContent, prefix + "--count 23 --data-mib 6 --network mobile");
  await click();
  assert.equal(writes[1], element("scan-command").textContent);
  element("control-scope").value = "minutes";
  element("control-minutes").value = "1.5";
  await click();
  assert.equal(writes[2], prefix + "--minutes 1.5 --data-mib 6 --network mobile");
  element("control-resume-kind").value = "recheck";
  await click("copy-resume");
  assert.equal(writes[3], "python main.py recheck --mode mtproto --data-mib 6 --network mobile --resume");
  element("control-minutes").value = "0";
  await click();
  assert.equal(element("copy-command").disabled, true);
  element("control-scope").value = "all";
  element("control-network").value = "foo && echo test";
  await click();
  element("control-network").value = "-wifi";
  element("control-data-mib").value = "0";
  await click();
  assert.equal(writes.length, 4);
  element("control-data-mib").value = "";
  await click();
  assert.equal(writes[4], prefix + "--count ALL --network=-wifi");
});

test("tighter profile limits override the 2 minute 8 MiB preset without replacing user edits", () => {
  const {context, element} = client();
  element("control-network").value = "mobile";
  element("control-scope").value = "2";
  element("control-data-mib").value = "8";
  vm.runInContext("applyLimits({default_minutes:1.75, default_data_mib:3})", context);
  assert.equal(vm.runInContext("controlPayload('start').minutes", context), 1.75);
  assert.equal(vm.runInContext("controlPayload('start').data_mib", context), 3);
  element("control-data-mib").value = "6";
  element("control-data-mib").listeners.input();
  vm.runInContext("applyLimits({default_minutes:1.75, default_data_mib:3})", context);
  assert.equal(vm.runInContext("controlPayload('start').data_mib", context), 6);
});

test("a failed recheck removes old actions and changes fresh totals even when run ID stays constant", () => {
  const {context, element} = client();
  const row = strongRow();
  context.current = {state:"ready", source_reports:[], rows:[row], summary:{
    run_id:"same", verification_profile:"telegram_session", strict_verified:1, transport_reachable:1, tested:1, verified:1
  }};
  const paint = () => vm.runInContext("render(current)", context);
  paint();
  assert.equal(element("count-verified").textContent, "1");
  row.last_recheck_failed = true;
  row.last_recheck_at = Date.now() / 1000;
  paint();
  assert.equal(vm.runInContext("safeConnection(current.rows[0])", context), null);
  assert.equal(element("count-verified").textContent, "0");
  assert.match(allText(element("results")), /بازآزمایی ناموفق/);
  row.last_recheck_failed = false;
  row.recheck_high_latency = true;
  row.recheck_p95_ms = 900;
  paint();
  assert.equal(element("count-verified").textContent, "1");
  assert.doesNotMatch(allText(element("results")), /بازآزمایی ناموفق/);
  assert.match(allText(element("results")), /900/);
  row.evidence_expires_at = Date.now() / 1000 - 1;
  paint();
  assert.equal(element("count-verified").textContent, "0");
  assert.match(element("freshness").textContent, /منقضی/);
});

test("empty reports distinguish unreadable snapshots, exhausted feed and probe budgets, and failed sources", () => {
  const {context, element} = client();
  context.current = {state:"corrupt", summary:{}, rows:[], source_reports:[]};
  const paint = () => vm.runInContext("render(current, true)", context);
  paint();
  assert.match(element("empty-description").textContent, /خواندن/);
  context.current.state = "ready";
  context.current.summary.stop_reason = "feed_data_budget";
  paint();
  assert.match(element("empty-description").textContent, /دریافت منابع/);
  context.current.summary.stop_reason = "data_budget";
  paint();
  assert.match(element("partial-note").textContent, /سقف مصرف آزمون/);
  context.current.summary = {};
  context.current.source_reports = [{name:"fixture",status:"error"}];
  paint();
  assert.match(element("empty-description").textContent, /هیچ منبعی/);
});

test("a later failed observation cancels even a cached quick link and explains why", () => {
  const {context, element} = client();
  const proof = strongRow({candidate_id:"a".repeat(64)});
  const now = Date.now()/1000;
  const choice = {candidate_id:proof.candidate_id, server:proof.server, port:443, proof, link:proof.tg_link,
    tested_at:now-5, expires_at:now+60, previous_p95_ms:100, recheck_high_latency:true};
  context.job = {id:"one", state:"complete", action:"quick-open", choice:{
    mode:"mtproto", network:"home", goal:"message", choices:[choice]
  }};
  element("choice-goal").value = "message";
  vm.runInContext("network='home'; choiceJob='one'; controlJob=job; renderChoice()", context);
  assert.match(allText(element("choice-result")), /تأخیر نسبت/);
  const link = element("choice-result").children[0].children.find(child => child.href);
  context.newer = {...proof, last_recheck_failed:true, last_recheck_at:now};
  vm.runInContext("snapshots.set(mode, {rows:[newer]})", context);
  let blocked = false;
  link.listeners.click({preventDefault() { blocked = true; }});
  assert.equal(blocked, true);
  assert.equal(element("choice-result").children.length, 0);
  assert.match(element("choice-result").textContent, /بازآزمایی ناموفق/);
});

test("an incomplete recheck clears old links and explains why without blaming the proxy", () => {
  const {context, element} = client();
  const result = element("choice-result");
  element("choice-goal").value = "message";
  for (const [stop_reason, expected] of [
    ["budget", /زمان بازآزمایی/], ["data_budget", /سقف مصرف داده/],
    ["user", /متوقف کردید/], ["incomplete", /کامل نشد/]
  ]) {
    result.append({href:"old"});
    context.job = {id:"one", state:"complete", action:"compare", choice:{
      mode:"mtproto", network:"home", goal:"message", status:"recheck_incomplete", stop_reason, choices:[]
    }};
    vm.runInContext("network='home'; choiceJob='one'; controlJob=job; renderChoice()", context);
    assert.equal(result.children.length, 0);
    assert.match(result.textContent, expected);
    assert.doesNotMatch(result.textContent, /ناموفق/);
  }
});

function strictSnapshot() {
  return {state:"ready", source_reports:[], rows:[strongRow({candidate_id:"a".repeat(64)})],
    summary:{run_id:"one", verification_profile:"telegram_session", strict_verified:1, transport_reachable:1, tested:1, verified:1}};
}

test("resuming the same scan replaces provisional cards even when proof expiry has not changed", () => {
  const {context, element} = client();
  context.current = strictSnapshot();
  Object.assign(context.current.summary, {interrupted:true, provisional:true});
  vm.runInContext("controlToken='test'; render(current)", context);
  assert.match(allText(element("results")), /موقت/);
  Object.assign(context.current.summary, {resumed:true, interrupted:false, provisional:false});
  vm.runInContext("render(current)", context);
  assert.equal(element("count-verified").textContent, "1");
  assert.doesNotMatch(allText(element("results")), /موقت/);
  assert.match(allText(element("results")), /برای مقایسه/);
});

test("cards gain or lose personal actions when control availability changes after a snapshot", async () => {
  const {context, element} = client();
  context.current = strictSnapshot();
  vm.runInContext("snapshots.set(mode,current); render(current); refreshLibrary=async()=>{}", context);
  assert.doesNotMatch(allText(element("results")), /برای مقایسه/);
  for (const enabled of [true, false]) {
    context.fetch = async () => ({ok:true, json:async () => ({enabled, token:"a".repeat(48)})});
    await vm.runInContext("refreshControl()", context);
    assert.equal(allText(element("results")).includes("برای مقایسه"), enabled);
    assert.equal(allText(element("results")).includes("افزودن به علاقه‌مندی"), enabled);
  }
});

test("switching network clears old personal actions and fetches the new scope despite a pending list", async () => {
  const {context, element} = client();
  const requests = [];
  let releaseOld;
  context.libraryRequest = async payload => {
    if (payload.action === "media_report") return {report:null};
    requests.push(payload.network);
    if (requests.length === 2) await new Promise(resolve => { releaseOld = resolve; });
    return {sources:[{id:"s",name:"source-"+payload.network,enabled:true}],
      favourites:[{id:"f",server:"proxy-"+payload.network,port:443}]};
  };
  vm.runInContext("controlToken='local'; paused=true; refresh=()=>{}; libraryAction=p=>{globalThis.sent=p}", context);
  await vm.runInContext("refreshLibrary()", context);
  const oldRemove = element("library-favourites").children[0].children[1];
  const oldToggle = element("library-sources").children[0].children[1];
  element("media-report").append({textContent:"old media", children:[]});
  const pending = vm.runInContext("refreshLibrary()", context);
  element("control-network").value = "mobile";
  element("control-network").listeners.change();
  assert.equal(element("favourites-recheck").disabled, true);
  assert.equal(element("library-favourites").children.length, 0);
  assert.equal(element("library-sources").children.length, 0);
  assert.doesNotMatch(allText(element("media-report")), /old media/);
  oldRemove.listeners.click();
  oldToggle.listeners.click();
  assert.equal(context.sent, undefined);
  releaseOld();
  await pending;
  assert.deepEqual(requests, ["default", "default", "mobile"]);
  assert.match(allText(element("library-favourites")), /proxy-mobile/);
  assert.equal(element("favourites-recheck").disabled, false);
  element("library-favourites").children[0].children[1].listeners.click();
  assert.equal(context.sent.action, "favourite_remove");
});

test("cached card actions stop after a newer rejection or a network switch", () => {
  const {context} = client();
  for (const change of ["snapshots.set(mode, {...current, rows:[denied]})", "network='mobile'"]) {
    context.current = strictSnapshot();
    context.proxy = strongRow({candidate_id:"f".repeat(64), latest_observed_at:Date.now()/1000-60});
    context.denied = {...context.proxy, last_recheck_failed:true, last_recheck_at:Date.now()/1000};
    vm.runInContext("network='home'; snapshots.clear(); controlToken='local'; copyText=libraryAction=()=>{globalThis.sent=true}", context);
    const card = vm.runInContext("resultCard(proxy)", context);
    const actions = card.children.find(c => c.className === "result-actions").children;
    vm.runInContext(change, context);
    let blocked = false;
    for (const button of actions) button.listeners.click({preventDefault() { blocked = true; }});
    assert.equal(blocked, true);
    assert.equal(context.sent, undefined);
    assert.equal(vm.runInContext("compareSelection.size", context), 0);
  }
});

function shareClient(rows, mode = "mtproto", network = "mci") {
  const ui = client();
  const {context} = ui;
  const reports = [];
  context.navigator.clipboard = {async writeText(text) { reports.push(text); }};
  context.current = strictSnapshot();
  Object.assign(context.current, {network, mode, rows});
  const n = rows.length;
  Object.assign(context.current.summary, {network, strict_verified:n, transport_reachable:n, tested:n, verified:n});
  const paint = () => vm.runInContext("network=current.network; mode=current.mode; snapshots.set(mode,current); render(current,true)", context);
  paint();
  const press = async extra => {
    let blocked = false;
    await ui.listeners.keydown({ctrlKey:true, key:"s", preventDefault() {blocked=true;}, ...extra});
    return blocked;
  };
  return {...ui, reports, paint, press};
}

function shareRow(i, extra = {}) {
  const server = "test-" + i + ".example";
  return strongRow({rank:i, server, source:"personal", candidate_id:String(i).padStart(64, "0"),
    latest_observed_at:new Date(2024, 3, 5, 8, 0, 0).getTime()/1000 + i*60,
    tg_link:strongRow().tg_link.replace("proxy.example",server), ...extra});
}

test("Ctrl+S copies the exact Persian Telegram post with filtered rank order and local test time", async () => {
  const rows = [shareRow(1), shareRow(2, {source:"hidden"}), shareRow(3, {avg_latency_ms:50})];
  const {reports, element, press} = shareClient(rows);
  element("search").value = "personal";
  element("search").listeners.input();
  element("sortBy").value = "avg_latency_ms";
  element("sortBy").listeners.change();
  assert.equal(element("copy-telegram-list").hidden, false);
  assert.equal(await press({key:"س",code:"KeyS"}),true);
  assert.deepEqual(reports, [[
    "🚀 **پروکسی‌های تست‌شده تلگرام**", "",
    "📡 اپراتور: همراه اول", "🕐 زمان تست: ۰۸:۰۳", "✅ هر ۲ پروکسی با موفقیت متصل شدند.", "",
    "**لیست پروکسی‌ها:**", "", "1️⃣ پروکسی شماره ۱", rows[2].tg_link.replace("tg://","https://t.me/"), "",
    "2️⃣ پروکسی شماره ۲", rows[0].tg_link.replace("tg://","https://t.me/"), "",
    "⚠️ توجه: پروکسی‌ها در زمان تست فعال بوده‌اند؛ پایداری اتصال در ساعات آینده تضمین‌شده نیست.", "",
    "📌 پروکسی‌های جدید و تست‌شده:", "@SymexVPN",
  ].join("\n")]);
  assert.equal(element("share-toast").hidden, false);
  assert.match(element("share-toast").textContent, /۲/);
});

test("touch copy includes at most ten different Telegram links and renumbers at click time", async () => {
  const rows = Array.from({length:11}, (_,i) => shareRow(i+1));
  const {reports, element} = shareClient(rows, "mtproto", "irancell");
  const copy = element("copy-telegram-list").listeners.click;
  await copy();
  assert.match(reports[0], /اپراتور: ایرانسل/);
  assert.match(reports[0], /🔟 پروکسی شماره ۱۰/);
  assert.doesNotMatch(reports[0], /test-11/);
  Object.assign(rows[0], {evidence_expires_at:Date.now()/1000-1});
  Object.assign(rows[1], {last_recheck_failed:true});
  Object.assign(rows[2], {provisional:true});
  Object.assign(rows[3], {tg_link:rows[3].tg_link + "&unexpected=1"});
  Object.assign(rows[4], {tg_link:rows[0].tg_link});
  Object.assign(rows[5], {latest_observed_at:Date.now()/1000 + 600});
  Object.assign(rows[6], rows[7]);
  await copy();
  assert.match(reports[1], /هر ۳ پروکسی/);
  assert.match(reports[1], /1️⃣ پروکسی شماره ۱\nhttps:\/\/t.me\/proxy\?server=test-8/);
  assert.equal(reports[1].match(/https:/g).length,3);
  assert.doesNotMatch(reports[1], /test-[1-7]\.|test-11|unexpected/);
});

test("sharing requires a complete fresh Telegram list on the selected network", async () => {
  const ui = shareClient([shareRow(1)]);
  const {context, paint, press, element} = ui;
  for (const key of ["provisional","interrupted"]) {
    context.current.summary[key] = true;
    paint();
    assert.equal(element("copy-telegram-list").hidden, true);
    await press();
    context.current.summary[key] = false;
  }
  for (const patch of [{verification_profile:"transport"}, {network:"other"}, {strict_verified:0}]) {
    const saved = context.current.summary;
    context.current.summary = {...saved, ...patch};
    paint();
    await press();
    context.current.summary = saved;
  }
  paint();
  vm.runInContext("network='mobile'", context);
  await press();
  paint();
  context.current.rows[0].last_recheck_failed = true;
  await press();
  assert.equal(ui.reports.length, 0);
  const web = shareClient([shareRow(1)],"web");
  assert.equal(web.element("copy-telegram-list").hidden, true);
  assert.equal(await web.press(), false);
  assert.equal(web.reports.length, 0);
});

test("Telegram WEB and HTTPS sharing support Cmd+S, ignore editing and preserve manual copy fallback", async () => {
  const {reports, press, element, context} = shareClient([{...webRow(), latest_observed_at:Date.now()/1000-10}], "webproxy", "default");
  for (const target of [{tagName:"INPUT"}, {tagName:"SELECT"}, {tagName:"TEXTAREA"}, {isContentEditable:true}])
    assert.equal(await press({target}), false);
  for (const extra of [{ctrlKey:false}, {key:"t"}, {shiftKey:true}, {altKey:true}, {isComposing:true}])
    assert.equal(await press(extra), false);
  await press({repeat:true});
  assert.equal(reports.length, 0);
  assert.equal(await press({ctrlKey:false,metaKey:true}),true);
  assert.match(reports[0], /اپراتور: نامشخص/);
  assert.match(reports[0], /✅ ۱ پروکسی با موفقیت متصل شد\./);
  assert.ok(reports[0].includes(webRow().web_link));
  context.navigator.clipboard.writeText = async () => {throw Error("denied")};
  await element("copy-telegram-list").listeners.click();
  assert.equal(element("copy-text").value, reports[0]);
  const telegram = shareClient([shareRow(1,{web_link:shareRow(1).tg_link.replace("tg://","https://t.me/")})],"telegram","home");
  await telegram.press();
  assert.match(telegram.reports[0], /اپراتور: home/);
  assert.match(telegram.reports[0], /https:\/\/t.me\/proxy\?server=test-1/);
});
