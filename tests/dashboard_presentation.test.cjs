// The offline dashboard must keep all connection data in this tab.
const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const read = name => fs.readFileSync(path.join(__dirname, "../dashboard", name), "utf8");

class Element {
  value = "";
  children = [];
  events = {};
  classList = {toggle() {}};
  replaceChildren(...children) { this.children = children; }
  append(...children) { this.children.push(...children); }
  addEventListener(name, handler) { this.events[name] = handler; }
  setAttribute() {}
  removeAttribute() {}
  focus() {}
  scrollIntoView() {}
  select() {}
  showModal() { this.open = true; }
  close() { this.open = false; }
}

function record(i) {
  const server = "node-" + i + ".example";
  const secret = "0123456789abcdef0123456789abcdef";
  return {
    rank:i, candidate_id:String(i).padStart(64, "0"), server, port:443, secret,
    tg_link:"tg://proxy?server=" + server + "&port=443&secret=" + secret,
    latest_observed_at:new Date(2025,2,21,12,i).getTime()/1000,
    evidence_expires_at:Date.now()/1000+900, provisional:false, evidence_status:"fresh",
    verification_profile:"telegram_session", strict_eligible:true,
    strict_policy:{required_dc_ids:[2,4], min_success_rate:.8, min_ping_count:3,
      max_p95_ms:500, max_jitter_ms:100, min_successes:3},
    attempts:3, successes:3, strict_successes:3, success_rate:1,
    dc_ids_verified:[2,4], ping_count:9, telegram_median_ms:70, telegram_p95_ms:108.5,
    telegram_jitter_ms:2, reliability_lower_bound:.4385,
  };
}

function setup() {
  const elements = new Map(), posts = [], sent = [];
  function get(id) {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  }
  const snapshot = {
    mode:"mtproto", network:"mci", state:"ready", source_reports:[],
    summary:{network:"mci", run_id:"first", provisional:false, interrupted:false,
      verification_profile:"telegram_session", verified:8, tested:8, strict_verified:8, transport_reachable:8},
    rows:Array.from({length:8}, (_,i)=>record(i+1)),
  };
  const sandbox = vm.createContext({
    Map, URL, URLSearchParams, atob, AbortController, snapshot, sent,
    document:{hidden:false, getElementById:get, createElement:()=>new Element(), addEventListener() {}},
    history:{replaceState() {}}, location:{search:"?network=mci"}, navigator:{clipboard:{writeText:async text=>posts.push(text)}},
    setTimeout() {}, clearTimeout() {}, fetch() { return new Promise(()=>{}); },
  });
  const run = script => vm.runInContext(script, sandbox);
  run(read("dashboard.js"));
  run(`
    snapshots.set(mode,snapshot);
    controlToken='test';
    libraryRequest=async data=>{
      if (data.action === "list") return {sources:[], favourites:[]};
      if (data.action === "media_report") return {report:null};
      sent.push(data);
      return {saved:true};
    };
    render(snapshot,true);
  `);
  const input = (id,value) => {
    get(id)[typeof value==="boolean" ? "checked" : "value"] = value;
    get(id).events.input();
  };
  const copy = () => get("copy-preview").events.click();
  const preview = get("post-preview");
  preview.open = true;
  preview.events.toggle();
  return {get,run,posts,sent,snapshot,sandbox,input,copy,preview:get("preview-text")};
}

test("six navigation destinations exist, with unique IDs and six distinct goals", () => {
  const html = read("index.html");
  const ids = [...html.matchAll(/ id="([^"]+)"/g)].map(match => match[1]);
  assert.equal(ids.length, new Set(ids).size);
  const links = [...html.match(/<nav[\s\S]+?<\/nav>/)[0].matchAll(/href="#([^"]+)"/g)].map(match=>match[1]);
  assert.equal(new Set(links).size,6);
  for (const target of links) assert.ok(ids.includes(target));
  const goals = html.match(/<select id="choice-goal">[\s\S]+?<\/select>/)[0];
  for (const goal of ["message","stability","balanced","download","video","lite"]) assert.ok(goals.includes('value="'+goal+'"'));
});

test("custom template uses selected observations, Persian date, type and measured P95", async () => {
  const {input,preview,posts,copy,get} = setup();
  input("share-limit","3");
  input("share-heading","فهرست من");
  input("share-item","مورد {n}");
  input("share-channel","exampleChannel");
  for(const option of ["date","type","latency"]) input("share-"+option,true);
  await copy();
  assert.equal(preview.value, posts[0]);
  assert.match(posts[0],/🚀 \*\*فهرست من\*\*/);
  assert.match(posts[0],/۱۲:۰۳ · ۱۴۰۴\/۰۱\/۰۱/);
  assert.match(posts[0],/مورد ۳ · MTProto · P95 108 ms/);
  assert.equal(posts[0].match(/https:/g).length,3);
  assert.match(posts[0],/@exampleChannel$/);
  input("share-limit","5");
  input("share-no-channel",true);
  assert.doesNotMatch(preview.value,/@/);
  assert.equal(preview.value.match(/https:/g).length,5);
  get("share-reset").events.click();
  assert.match(preview.value,/@SymexVPN$/);
  assert.equal(preview.value.match(/https:/g).length,8);
});

test("invalid caption, label or channel cannot insert extra destinations or override checks", async () => {
  const {get,input,posts,copy,preview,snapshot} = setup();
  for (const [field,value] of [["heading","t.me/fake"],["heading","abc\u202e"],["item","{n} {n}"],["channel","@Short_"]]) {
    input("share-"+field,value);
    assert.equal(get("copy-preview").disabled,true);
    assert.equal(preview.value,"");
    await copy();
    input("share-"+field,"");
  }
  snapshot.summary.strict_verified=0;
  input("share-type",true);
  assert.equal(preview.value,"");
  await copy();
  assert.equal(posts.length,0);
});

test("exclude only successful previous clipboard writes for the same network", async () => {
  const {input,copy,posts,preview,sandbox,get,run} = setup();
  input("share-limit","3");
  input("share-unique",true);
  const original = preview.value;
  const clipboard = sandbox.navigator.clipboard;
  sandbox.navigator.clipboard = {writeText:async()=>{throw Error()}};
  await copy();
  get("copy-dialog").close();
  assert.equal(preview.value,original);
  sandbox.navigator.clipboard = clipboard;
  await copy();
  assert.equal(posts[0], original);
  assert.doesNotMatch(preview.value,/node-1\./);
  assert.match(preview.value,/node-4\./);
  run("network=snapshot.summary.network=snapshot.network='wifi'; refreshShare()");
  assert.match(preview.value,/node-1\./);
});

test("preview drops expired or rejected rows before copy and clears on close", async () => {
  const {get,copy,posts,preview,snapshot} = setup();
  snapshot.rows[0].last_recheck_failed = true;
  snapshot.rows[1].evidence_expires_at = Date.now()/1000-10;
  await copy();
  assert.doesNotMatch(posts[0],/node-[12]\./);
  assert.equal(preview.value,posts[0]);
  get("post-preview").open=false;
  get("post-preview").events.toggle();
  assert.equal(preview.value,"");
});

test("feedback submits the displayed identity without a secret and rejects changed runs", async () => {
  const {get,sent,run,snapshot} = setup();
  const choose = () => {
    run("feedbackButton(snapshot.rows[0]).events.click()");
    get("feedback-outcome").value="drops";
  };
  const submit = () => get("feedback-form").events.submit({preventDefault() {}});
  choose();
  assert.equal(get("feedback-dialog").open, true);
  snapshot.summary.run_id="second";
  await submit();
  assert.match(get("feedback-info").textContent, /منقضی/);
  assert.equal(sent.length,0);
  get("feedback-cancel").events.click();
  choose();
  await submit();
  assert.deepEqual(JSON.parse(JSON.stringify(sent)), [{
    action:"feedback",mode:"mtproto",network:"mci",rank:1,candidate_id:snapshot.rows[0].candidate_id,outcome:"drops",
  }]);
});

test("filtered results beyond rank ten cannot post feedback against another result", () => {
  const {run, snapshot} = setup();
  snapshot.rows[0].rank = 11;
  assert.equal(run("feedbackReady(snapshot.rows[0])"), false);
});

test("home rechecks the approved profile and skips stale or interrupted evidence", () => {
  const {get,run,snapshot,sent} = setup();
  get("control-network").value = "mci";
  get("choice-goal").value = "download";
  run("sendControl = action => sent.push(controlPayload(action)); renderControl()");
  const connect = () => get("home-quick").events.click();
  connect();
  assert.deepEqual(JSON.parse(JSON.stringify(sent)), [
    {action:"quick-open", mode:"mtproto", network:"mci", goal:"message"}
  ]);
  snapshot.summary.interrupted = true;
  connect();
  assert.equal(sent.length, 1);
  snapshot.summary.interrupted = false;
  run("render(snapshot,true)");
  for (const row of snapshot.rows) row.evidence_expires_at = Date.now()/1000-1;
  connect();
  assert.equal(sent.length, 1);
});

test("history scopes counts to one network and skips inconsistent periods", () => {
  const {get,run,snapshot} = setup();
  const week = {ok:1,slow:0,media_slow:0,drops:2,failed:0,unsure:0,reports:3,checks:5,qualified:4};
  snapshot.experience = {week,month:{...week,reports:5},by_hour:[{hour:14,qualified:4,checks:6}]};
  run("renderExperience(snapshot)");
  assert.equal(get("experience-periods").children.length,1);
  assert.equal(get("experience-hours").children.length,1);
  run("network='other'; renderExperience(snapshot)");
  assert.equal(get("experience-panel").hidden,true);
  assert.equal(get("experience-periods").children.length,0);
});
