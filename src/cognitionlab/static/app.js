"use strict";

// Data always enters the DOM as text. The browser never handles credentials.
const $ = id => document.getElementById(id);
const node = (tag, cls, ...children) => {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  el.append(...children.filter(v => v !== undefined && v !== null));
  return el;
};
const box = (cls, ...children) => node("div", cls, ...children);
const line = (...children) => box("between", ...children);
const hint = text => node("p", "muted", text);
const tag = (text, kind = "") => node("span", "tag " + kind, text);
const label = text => node("span", "eyebrow", text);
const code = text => node("code", "", text);
const section = text => node("h2", "", text);
const sub = text => node("h3", "", text);
const rule = () => node("hr");
const button = (text, click, cls = "btn") => {
  const el = node("button", cls, text);
  el.type = "button";
  el.onclick = click;
  return el;
};
const fold = (title, ...content) => node("details", "", node("summary", "", title), ...content);
const raw = (title, record) => fold(title, node("pre", "", JSON.stringify(record, null, 2)));
const money = n => n == null ? "—" : "$" + n.toFixed(n > 0 && n < 0.01 ? 6 : 2);
const decimal = n => n == null ? "—" : n.toLocaleString("en-US", {maximumFractionDigits: 5});
const list = values => [...new Set(values)];
const humanize = name => name.replaceAll("_", " ").replace(/^./, c => c.toUpperCase());

const studies = {
  A: ["Memory systems", "Compare recall, updates and interference across memory architectures."],
  B: ["Goals & planning", "Track how agents recover when an obstacle interrupts a delivery."],
  C: ["Simulated affect", "Measure how changing risk signals influence later choices."],
  D: ["Metacognition", "Test whether reviewing answers improves calibration and rule transfer."],
  E: ["Human choices", "Compare gamble preferences with observed choices from 40 students."],
};
const offline = "mockllm/cognitionlab";
const isLive = config => config.models.some(m => m.id !== offline);
const options = {
  working: ["off", "full", "rolling", "summary"],
  goals: ["off", "persistent", "hierarchy"],
  reflection: ["off", "before", "confidence", "error"],
  affect: ["off", "prompt", "numeric", "adaptive"],
  priority: ["delivery", "recharge"],
};
let templates, allowed, drafts, config, study, activeId;
let estimateTimeout, pollTimeout, generation = 0, estimateVersion = 0;
let designTab = "Design", armIndex = 0, historyVersion = 0;
const view = $("workspace");
function report(message = "") {
  $("alert").textContent = message;
  $("alert").hidden = !message;
}
async function api(path, data) {
  const response = await fetch("/api/" + path, data === undefined ? {cache: "no-store"} : {
    method: "POST", headers: {"Content-Type": "application/json", "X-Lab": "1"},
    body: JSON.stringify(data),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const detail = Array.isArray(error.detail)
      ? error.detail.map(e => (e.loc || []).slice(1).join(".") + " " + e.msg).join(". ")
      : error.detail;
    throw new Error(detail || "Request failed (" + response.status + ").");
  }
  return response.json();
}
function svg(tag, attrs) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}
function hero(key, setup, cfg) {
  const [name, description] = studies[key];
  document.title = name + " · CognitionLab";
  $("title").textContent = name;
  $("code").textContent = "Experiment " + key;
  if (setup) $("intro").textContent = description;
  else $("intro").replaceChildren(tag("Hypothesis"), " ", cfg.hypothesis);
  $("jump").hidden = !setup;
  $("jump").onclick = () => $("estimate").scrollIntoView({block: "center"});
  $("page").textContent = setup ? "Experiment setup" : "Run report";
  const live = isLive(cfg);
  $("mode").replaceChildren(tag(live ? "Provider run" : "Offline fixture", live ? "live" : ""));
  $("mode").firstChild.prepend(node("span", "dot"));
  const mark = $("pattern");
  mark.toggleAttribute("hidden", !setup);
  mark.replaceChildren();
  // A decorative family of orbits identifies each protocol.
  if (setup) {
    for (let i = 0; i < 22; i++) {
      const angle = (i - 10.5) * (key.charCodeAt(0) - 61) * 0.65;
      mark.append(svg("ellipse", {
        cx: (i - 10.5) * 5.4, cy: 0, rx: 57, ry: 19 + Math.sin(i / 5) * 7,
        transform: "rotate(" + angle + " " + (i - 10.5) * 5.4 + " 0)",
        fill: "none", stroke: i === 17 ? "#d16642" : "#606dcc",
        "stroke-width": i === 17 ? 1.7 : 0.85, opacity: i === 17 ? 1 : 0.67,
      }));
    }
  }
  for (const b of $("studies").children) {
    if (setup && b.dataset.study === key) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  }
}
function menu(open) {
  const wasOpen = !$("shade").hidden;
  $("menu").setAttribute("aria-expanded", String(open));
  $("rail").classList.toggle("open", open);
  $("shade").hidden = !open;
  $("main").inert = open;
  if (open) $("dismiss").focus();
  else if (wasOpen && matchMedia("(max-width: 860px)").matches) $("menu").focus();
}
$("menu").onclick = () => menu(true);
$("dismiss").onclick = $("shade").onclick = () => menu(false);
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && !$("shade").hidden) menu(false);
});
matchMedia("(max-width: 860px)").onchange = () => menu(false);
function navigate(id) {
  generation++;
  estimateVersion++;
  activeId = id;
  clearTimeout(estimateTimeout);
  clearTimeout(pollTimeout);
  report();
  menu(false);
  window.scrollTo(0, 0);
  return generation;
}
async function historyList() {
  const version = ++historyVersion;
  try {
    const runs = await api("runs");
    if (version !== historyVersion) return;
    $("history").replaceChildren(...runs.map(run => {
      const text = box("", studies[run.study][0], node("small", "", humanize(run.state), " · ", run.id.slice(-8)));
      const entry = button(text, () => openRun(run.id), "");
      if (run.id === activeId) entry.setAttribute("aria-current", "page");
      entry.title = run.id;
      entry.append(node("span", "dot " + run.state));
      return entry;
    }));
    if (!runs.length) $("history").append(box("empty", "No saved runs yet."));
  } catch (e) {
    if (version === historyVersion) $("history").replaceChildren(box("empty", e.message));
  }
}
$("refresh").onclick = historyList;
function tabs(choices, selected, action) {
  return box("tabs", ...choices.map(name => {
    const item = button(name, () => action(name), "");
    item.setAttribute("aria-pressed", String(name === selected));
    return item;
  }));
}
function selector(title, choices, selected, action) {
  const select = node("select");
  for (const entry of choices) {
    const [id, name] = Array.isArray(entry) ? entry : [entry, humanize(entry)];
    select.add(new Option(name, id));
  }
  select.value = selected;
  select.onchange = () => action(select.value);
  return node("label", "field", node("span", "", title), select);
}
function field(obj, key, title, props = {}) {
  const el = node(props.rows ? "textarea" : "input");
  Object.assign(el, props);
  el.required = !props.optional;
  el.value = obj[key] ?? "";
  el.oninput = () => {
    obj[key] = el.type === "number" ? (el.value === "" ? null : Number(el.value)) : el.value;
    if (key === "name") {
      renderArms();
      $("settings").querySelector("select").selectedOptions[0].textContent = el.value;
    }
    scheduleEstimate();
  };
  return node("label", "field", node("span", "", title), el);
}
function numeric(obj, key, title, min, max, step = 1, optional = false) {
  return field(obj, key, title, {type: "number", min, max, step, optional});
}
function choice(obj, key, title, variants = options[key]) {
  return selector(title, variants, obj[key] ?? "", value => {
    obj[key] = value || null;
    scheduleEstimate();
  });
}
function toggle(obj, key, title) {
  const el = node("input");
  el.type = "checkbox";
  el.checked = obj[key];
  el.onchange = () => { obj[key] = el.checked; scheduleEstimate(); };
  return node("label", "check", el, title);
}
function design() {
  const compute = selector("Compute regime", [
    ["matched", "Matched budgets"],
    ["unrestricted", "Unrestricted only"],
    ["matched,unrestricted", "Both regimes"],
  ], config.regimes.join(","), val => { config.regimes = val.split(","); scheduleEstimate(); });
  const panel = box("panel stack",
    line(section("Study design"), button("Restore defaults", () => {
      if (confirm("Replace this experiment’s current settings with the default template?")) {
        drafts[study] = structuredClone(templates[study]);
        setup(study);
      }
    }, "link")),
    field(config, "hypothesis", "Hypothesis", {rows: 3, minLength: 5, maxLength: 500}),
    box("grid design-grid",
      choice(config, "phase", "Analysis phase", ["exploratory", "confirmatory"]),
      choice(config, "split", "Dataset split", [["dev", "Development"], ["heldout", "Held out"]]),
      numeric(config, "trials", "Trials per item", 1, 100),
      numeric(config, "seed", "Random seed", 0, 2147483647)),
    rule(), compute,
    hint("Unrestricted runs allow at least 10 calls per episode. Other limits stay in place."),
  );
  if (study === "E") panel.append(box("note",
    "Pachur et al. (2013), Table D1 · CC BY 3.0. Use an even number of trials to balance positions. Expected value and human agreement are separate outcomes."));
  return panel;
}
function armEditor() {
  const arm = config.arms[armIndex];
  const memory = arm.memory, control = arm.control;
  const unit = (key, name) => numeric(control, key, name, 0, 1, "any");
  const actions = box("actions");
  if (armIndex) actions.append(button("Make baseline", () => {
    config.arms.splice(armIndex, 1);
    config.arms.unshift(arm);
    editArm(0);
  }));
  if (config.arms.length < 16) actions.append(button("Duplicate", () => {
    const copy = structuredClone(arm);
    let i = 2;
    do { copy.name = arm.name.slice(0, 56) + " " + i++; }
    while (config.arms.some(a => a.name === copy.name));
    config.arms.push(copy);
    editArm(config.arms.length - 1);
  }));
  if (config.arms.length > 1) actions.append(button("Remove", () => {
    if (!confirm("Remove “" + arm.name + "” from this design?")) return;
    config.arms.splice(armIndex, 1);
    editArm(0);
  }, "btn danger"));
  return box("panel stack", line(section("Condition editor"), armIndex === 0 ? tag("Baseline") : null),
    selector("Editing", config.arms.map((a, i) => [String(i), a.name]), String(armIndex), val => editArm(Number(val))),
    field(arm, "name", "Condition name", {maxLength: 64}),
    actions, rule(), sub("Memory"),
    box("grid", choice(memory, "working", "Working memory"),
      numeric(memory, "tokens", "Memory words", 1, 32768),
      numeric(memory, "summary_tokens", "Summary words", 1, 32768),
      numeric(memory, "top_k", "Retrieval count", 1, 32768),
      numeric(memory, "decay", "Recency decay", 0, 1, "any")),
    box("grid", ...["episodic", "semantic", "procedural", "vector", "consolidate", "prioritize"]
      .map(k => toggle(memory, k, humanize(k)))),
    hint("Full history bypasses the memory word budget. The model context limit still applies."),
    rule(), sub("Goals & verification"),
    box("grid", choice(control, "goals", "Goals"), choice(control, "priority", "Priority"),
      choice(control, "reflection", "Review"), unit("confidence_threshold", "Confidence threshold"),
      numeric(control, "attention_limit", "Attention limit", 1, 32768)),
    box("grid", ...["attention", "planning", "replan", "revision"].map(k => toggle(control, k, humanize(k)))),
    rule(), sub("Simulated affect"),
    choice(control, "affect", "Update mode"),
    box("grid", unit("urgency", "Urgency"), unit("curiosity", "Curiosity"),
      unit("frustration", "Frustration"), unit("risk", "Risk")),
    hint("These numbers are controller variables. They do not measure subjective experience."));
}
function modelEditor(model, index) {
  const provider = model.id.split("/")[0];
  const names = [["mockllm", "Offline fixture"], ["openai", "OpenAI"], ["anthropic", "Anthropic"],
    ["google", "Google"], ["deepseek", "DeepSeek"], ["ollama", "Ollama"], ["openai-api", "OpenAI-compatible"]];
  const providers = selector("Provider", names, provider, value => {
    model.id = value === "mockllm" ? offline : allowed.find(id => id.startsWith(value + "/"))
      || (value === "openai-api" ? "openai-api/lab/" : value + "/");
    model.input_usd_m = model.output_usd_m = 0;
    renderSetup();
  });
  const engine = box("panel stack", line(section("Model " + (index + 1)),
    config.models.length > 1 ? button("Remove", () => {
      config.models.splice(index, 1);
      renderSetup();
    }, "btn danger") : null), providers);
  if (provider === "mockllm") {
    engine.append(box("note", code(model.id), " runs locally to check the workflow. Its scores are scripted."));
  } else {
    const fieldId = field(model, "id", "Full model ID", {maxLength: 140});
    const datalist = node("datalist");
    datalist.id = "models-" + index;
    for (const id of allowed.filter(i => i.startsWith(provider + "/"))) datalist.append(new Option(id, id));
    fieldId.querySelector("input").setAttribute("list", datalist.id);
    engine.append(fieldId, datalist, hint("Only model IDs allowed by the local server can run. Set credentials in the server environment."),
      box("grid", numeric(model, "input_usd_m", "Input USD / 1M tokens", 0, 100000, "any"),
        numeric(model, "output_usd_m", "Output USD / 1M tokens", 0, 100000, "any")));
  }
  engine.append(box("grid", numeric(model, "temperature", "Temperature (optional)", 0, 2, "any", true),
    choice(model, "reasoning", "Reasoning effort", [["", "Provider default"], "none", "minimal", "low", "medium", "high", "xhigh", "max"])),
    toggle(model, "send_seed", "Send seed to provider"));
  return engine;
}
function modelSettings() {
  const limits = config.limits;
  return box("stack", ...config.models.map(modelEditor),
    config.models.length < 8 ? button("+ Add model", () => {
      config.models.push(structuredClone(templates[study].models[0]));
      renderSetup();
    }) : null,
    box("panel stack", section("Run limits"),
      box("grid", numeric(limits, "context", "Context words", 48, 32768),
        numeric(limits, "output", "Output tokens", 16, 4096),
        numeric(limits, "calls", "Calls per episode", 1, 64),
        numeric(limits, "timeout", "Call timeout (seconds)", 1, 300)),
      numeric(config, "max_usd", "Maximum run spend (USD)", 0, 10000, "any"),
      hint("Costs use the prices you enter. Set a provider-side spending limit for billing protection.")));
}
function editArm(index) {
  armIndex = index;
  designTab = "Conditions";
  renderSetup();
  $("settings").scrollIntoView({block: "start"});
}
function renderArms() {
  $("arm-list").replaceChildren(...config.arms.map((arm, i) => {
    const el = button(node("span", "index", String(i + 1).padStart(2, "0")), () => editArm(i), "");
    el.append(arm.name || "Unnamed");
    if (!i) el.append(tag("Baseline"));
    if (designTab === "Conditions" && i === armIndex) el.setAttribute("aria-current", "true");
    return node("li", "", el);
  }));
}
function scheduleEstimate() {
  clearTimeout(estimateTimeout);
  const version = ++estimateVersion;
  const start = $("start"), meter = $("estimate");
  start.disabled = true;
  meter.replaceChildren(hint("Checking limits…"));
  estimateTimeout = setTimeout(async () => {
    try {
      if (!view.querySelector("form").checkValidity()) throw new Error("Check the highlighted settings.");
      const blocked = config.models.filter(m => m.id !== offline && !allowed.includes(m.id));
      const estimate = await api("estimate", config);
      if (version !== estimateVersion) return;
      meter.replaceChildren(...[
        ["Episodes", decimal(estimate.total)], ["Call ceiling", decimal(estimate.calls)], ["Estimated ceiling", money(estimate.usd)],
      ].map(([name, v], i) => line(name, node("strong", i ? "" : "count", v))));
      if (blocked.length) meter.append(box("notice", "This model is missing from the server allowlist."));
      else if (estimate.usd > config.max_usd) meter.append(box("notice", "Estimated cost exceeds the spending limit."));
      else start.disabled = false;
    } catch (e) {
      if (version === estimateVersion) meter.replaceChildren(box("notice", e.message));
    }
  }, 200);
}
function liveConsent(cfg) {
  return !isLive(cfg) || confirm("Send prompts to " + cfg.models.map(m => m.id).join(", ") +
    "? Configured run limit " + money(cfg.max_usd) + ". Provider charges may differ.");
}
async function startRun() {
  if (!liveConsent(config)) return;
  const token = generation;
  view.inert = true;
  report();
  try {
    const result = await api("runs", config);
    if (token === generation) openRun(result.id);
    else historyList();
  } catch (e) {
    if (token === generation) report(e.message);
  } finally {
    view.inert = false;
  }
}
function renderSetup() {
  hero(study, true, config);
  const editors = {"Design": design, "Conditions": armEditor, "Models & limits": modelSettings};
  const form = node("form", "", tabs(Object.keys(editors), designTab, name => {
    designTab = name;
    renderSetup();
  }), editors[designTab]());
  form.id = "settings";
  form.onsubmit = event => event.preventDefault();
  const armList = node("ul"), meter = box("estimate"), start = button("Start run", startRun, "btn primary");
  armList.id = "arm-list";
  meter.id = "estimate";
  meter.setAttribute("aria-live", "polite");
  start.id = "start";
  view.replaceChildren(box("setup", form, box("panel plan stack",
    line(section("Run plan"), label(config.models.length + (config.models.length > 1 ? " models" : " model"))),
    meter, start, hint(isLive(config) ? "Provider usage may incur charges." : "Scripted responses for workflow checks only."),
    rule(), line(label("Conditions · " + config.arms.length), button("Edit", () => editArm(armIndex), "link")), armList)));
  renderArms();
  scheduleEstimate();
}
function setup(key) {
  navigate(null);
  study = key;
  config = drafts[key];
  designTab = "Design";
  armIndex = 0;
  renderSetup();
  historyList();
}

// A report is immutable across tabs. Only poll the lightweight status endpoint.
function table(headers, rows) {
  const grid = node("table", "",
    node("thead", "", node("tr", "", ...headers.map(name => node("th", "", name)))),
    node("tbody", "", ...rows.map(cells => node("tr", "", ...cells.map(v => node("td", "", v))))));
  const frame = box("scroll", grid);
  frame.tabIndex = 0;
  return frame;
}
function interval(ci) {
  return ci ? ci.map(decimal).join(" – ") : "—";
}
function whisker(estimate, lo, hi) {
  if (!estimate) return "—";
  const plot = svg("svg", {viewBox: "0 0 124 18", width: 124, height: 18, "aria-hidden": "true"});
  const x = value => 5 + 114 * (value - lo) / (hi - lo || 1);
  plot.append(svg("line", {x1: 5, x2: 119, y1: 9, y2: 9, stroke: "#e0e5ed", "stroke-width": 2}));
  if (estimate.ci95) plot.append(svg("line", {
    x1: x(estimate.ci95[0]), x2: x(estimate.ci95[1]), y1: 9, y2: 9,
    stroke: "#919ce4", "stroke-width": 4, "stroke-linecap": "round",
  }));
  plot.append(svg("circle", {cx: x(estimate.mean), cy: 9, r: 4, fill: "#444ec2"}));
  return plot;
}
function comparisonPanel(data, cfg) {
  const panel = box("stack");
  if (!data.groups.length) return hint("No completed episodes to summarize.");
  let model = data.groups[0].model, regime = data.groups[0].regime;
  let metric = cfg.study === "E" ? "human_similarity" : "accuracy";
  function draw() {
    const groups = data.groups.filter(g => g.model === model && g.regime === regime);
    const metrics = list(groups.flatMap(g => Object.keys(g.metrics)));
    if (!metrics.includes(metric)) metric = "accuracy";
    const labels = {
      accuracy: cfg.study === "E" ? "Expected value accuracy" : "Accuracy",
      human_a: "Human A rate", choice_a: "Model A rate", ev_regret: "EV regret",
      first_option: "First option rate", human_similarity: "Human similarity",
      uniform_similarity: "Equal-choice similarity", ev_accuracy_nontie: "EV accuracy (no ties)",
      cost_usd: "Cost (USD)", brier: "Brier score",
    };
    const controls = box("filters",
      selector("Model", list(data.groups.map(g => g.model)).map(m => [m, m]), model, v => {
        model = v;
        regime = data.groups.find(g => g.model === model).regime;
        draw();
      }),
      selector("Regime", list(data.groups.filter(g => g.model === model).map(g => g.regime)), regime, v => { regime = v; draw(); }),
      selector("Metric", metrics.map(k => [k, labels[k] || humanize(k)]), metric, v => { metric = v; draw(); }));
    const order = cfg.arms.map(a => a.name);
    groups.sort((a, b) => order.indexOf(a.arm) - order.indexOf(b.arm));
    const estimates = groups.map(g => g.metrics[metric]).filter(Boolean);
    const ends = estimates.flatMap(m => [m.mean, ...(m.ci95 || [])]);
    const lo = Math.min(0, ...ends), hi = Math.max(...ends) || 1;
    const contrasts = data.comparisons.filter(c => c.model === model && c.regime === regime && c.metric === metric);
    const groupTable = table(["Condition", "Mean", "95% interval", "Rows", "Items", "Clusters"], groups.map(g => {
      const m = g.metrics[metric];
      return [box("condition", g.arm, g.baseline ? tag("Baseline") : null), decimal(m?.mean),
        m ? box("range", whisker(m, lo, hi), interval(m.ci95)) : "—", m?.n_rows ?? 0, m?.n_items ?? 0, m?.n_clusters ?? 0];
    }));
    const paired = contrasts.length ? table(
      ["Condition", "Difference", "95% interval", "Pairs", "Clusters", "p", "Holm p"],
      contrasts.map(c => [c.arm, decimal(c.delta), interval(c.ci95), c.n_pairs, c.n_clusters,
        decimal(c.p), decimal(c.p_holm)])) : hint("No paired contrast is available for this selection.");
    const coverage = table(["Condition", "Recorded", "Valid", "Invalid", "Budget", "Error"],
      groups.map(g => [g.arm, g.n_rows, ...["ok", "invalid", "budget", "error"].map(k => g.status_counts[k])]));
    panel.replaceChildren(box("panel stack", section("Condition estimates"), controls,
      metric === "human_similarity" ? box("note", "One minus mean absolute error in choice proportions. Compare with equal-choice similarity and first option rate.") : null,
      groupTable, hint("Dots show item-weighted means on a shared " + decimal(lo) + " to " + decimal(hi) + " scale. Lines show cluster bootstrap intervals.")),
      box("panel stack", section("Paired differences"),
        hint("Condition minus " + (groups.find(g => g.baseline)?.arm || "baseline") + ". Holm correction covers testable contrasts for this model and regime."),
        paired), box("panel stack", section("Response coverage"), coverage,
        ...data.warnings.map(w => hint(w))));
  }
  draw();
  return panel;
}
function affectPlot(events) {
  const points = events.filter(e => e.control?.affect);
  if (!points.length) return null;
  const traces = box("stack", sub("Simulated affect over time"));
  for (const key of ["urgency", "curiosity", "frustration", "risk"]) {
    const values = points.map(e => e.control.affect[key]);
    const graph = svg("svg", {viewBox: "0 0 146 34", width: 146, height: 34, "aria-hidden": "true"});
    const coords = values.map((v, i) => [4 + 138 * i / Math.max(1, values.length - 1), 30 - v * 26]);
    graph.append(svg("polyline", {points: coords.join(" "), stroke: "#4756c5", "stroke-width": 2, fill: "none"}));
    for (const [cx, cy] of coords) graph.append(svg("circle", {cx, cy, r: 3, fill: "#4756c5"}));
    traces.append(line(humanize(key), graph, code(values.map(decimal).join(" → "))));
  }
  return traces;
}
function memoryPanel(memory) {
  const read = memory.retrieval || {};
  const selected = read.selected || [];
  const writes = memory.events || [];
  const content = box("stack", sub("Memory & retrieval"),
    hint(writes.length + " records · " + selected.length + " retrieved · " + (read.dropped_ids || []).length + " dropped"));
  if (read.query) content.append(box("note", node("strong", "", "Query  "), read.query));
  if (selected.length) content.append(table(["Source", "Retrieved text", "Score", "Evidence"],
    selected.map(hit => [hit.component, hit.text, decimal(hit.score), code(hit.evidence.join(", "))])));
  if (writes.length) content.append(fold("Memory records", table(["ID", "Step", "Source", "Text"],
    writes.map(w => [w.id, w.step, w.source, w.text]))));
  for (const key of ["facts", "contradictions", "lessons", "consolidations", "retrieval"]) {
    if (Object.keys(memory[key] || {}).length) content.append(raw(humanize(key), memory[key]));
  }
  return content;
}
function episode(row) {
  const events = row.events, detail = box("stack"), timeline = box("timeline");
  function show(index) {
    const event = events[index], c = event.control || {};
    for (const [i, item] of [...timeline.children].entries()) item.setAttribute("aria-pressed", String(i === index));
    detail.replaceChildren(
      line(sub("Observation"), tag("Step " + event.step)),
      node("p", "observation", event.observation),
      box("grid",
        box("note", label("Action"), node("p", "", event.action || "No action")),
        box("note", label("Outcome"), node("p", "", event.outcome))),
      hint("Draft " + (event.draft?.answer ?? "—") + " · Final confidence " + decimal(event.confidence)),
      rule(), memoryPanel(event.memory || {}), rule(), sub("Goals & control"),
      line("Objective", code(c.objective ?? "Off")),
      line("Current subgoal", code(c.subgoal ?? "—")),
      line("Plan", code(c.plan?.join(" → ") || "—")),
      line("Resources left", code(c.resources ?? "—")),
      raw("Control transitions", c.transitions || []), raw("Full step record", event));
  }
  if (events.length) {
    events.forEach((event, i) => timeline.append(button("Step " + event.step, () => show(i), "btn")));
    show(0);
  } else detail.append(hint("No steps were recorded."));
  return box("stack",
    line(sub("Episode " + row.id), tag(humanize(row.status), row.status === "ok" ? "complete" : "failed")),
    hint("Item " + row.item + " · Trial " + (row.trial + 1) + " · Seed " + row.seed + " · " + row.calls.length + " calls"),
    row.error ? box("notice", row.error) : null,
    raw("Episode metrics", row.metrics), timeline, detail, affectPlot(events),
    sub("Model calls"), ...row.calls.map(c => fold("Call " + c.index + " · " + (c.usage?.total ?? "Unknown") + " tokens",
      node("pre", "", c.prompt), hint("Answer " + (c.response?.answer || "—") + " · Confidence " +
        decimal(c.response?.confidence) + " · " + decimal(c.seconds) + " s · " + money(c.estimated_usd)))));
}
function inspector(rows) {
  if (!rows.length) return hint("No completed episodes to inspect.");
  const panel = box("panel stack");
  const current = {};
  const filters = [["model", "Model"], ["regime", "Regime"], ["arm", "Condition"], ["item", "Item"], ["trial", "Trial"]];
  function draw() {
    let matches = rows;
    const controls = box("filters");
    for (const [key, title] of filters) {
      const choices = list(matches.map(row => row[key]));
      if (!choices.includes(current[key])) current[key] = choices[0];
      const entries = choices.map(v => [String(v), key === "trial" ? String(v + 1) : String(v)]);
      controls.append(selector(title, entries, String(current[key]), v => {
        current[key] = key === "trial" ? Number(v) : v;
        draw();
      }));
      matches = matches.filter(row => row[key] === current[key]);
    }
    panel.replaceChildren(section("Trial inspector"), controls, rule(), episode(matches[0]));
  }
  draw();
  return panel;
}
function downloads(id, state) {
  const links = box("actions");
  for (const [path, title] of [["config", "Configuration"], ["rows", "Raw rows"], ["manifest", "Manifest"], ["summary", "Summary"]]) {
    if (path === "summary" && state !== "complete") continue;
    const link = node("a", "btn", title, " ↓");
    link.href = "/api/runs/" + encodeURIComponent(id) + "/" + path;
    link.download = id + "-" + path + ".json";
    links.append(link);
  }
  return box("panel stack", line(section("Export JSON"), links),
    hint("Rows include prompts and recorded decisions. Review before sharing."));
}
async function openRun(id) {
  const token = navigate(id), route = "runs/" + encodeURIComponent(id);
  view.replaceChildren(hint("Opening run…"));
  historyList();
  const current = () => generation === token;
  try {
    const [cfg, initial] = await Promise.all([api(route + "/config"), api(route)]);
    if (!current()) return;
    hero(cfg.study, false, cfg);
    const status = box("panel stack"), results = box("stack"), exports = box("");
    const offlineIncluded = cfg.models.some(m => m.id === offline);
    view.replaceChildren(box("stack", status,
      offlineIncluded ? box("note", "Offline fixture · Scripted responses check the workflow. They provide no evidence about model behavior.") : null,
      results, exports));
    let lastState = "", tab = "Compare", request = 0, statusVersion = 0, stopping = false;
    const content = box("stack");
    async function showTab(name, state) {
      const ticket = ++request;
      tab = name;
      results.replaceChildren(tabs(["Compare", "Inspect trials", "Configuration"], tab, value => showTab(value, state)), content);
      content.replaceChildren(hint("Loading…"));
      if (tab === "Configuration") {
        content.replaceChildren(box("panel stack", line(section("Run configuration"), button("Use as template", () => {
          if (!confirm("Replace the current draft for this experiment with the saved settings?")) return;
          drafts[cfg.study] = structuredClone(cfg);
          setup(cfg.study);
        })), node("pre", "", JSON.stringify(cfg, null, 2))));
        return;
      }
      if (state !== "complete" && tab === "Compare") {
        content.replaceChildren(hint("Paired estimates appear when the run finishes. Inspect recorded trials while you wait."));
        return;
      }
      try {
        const data = await api(route + (tab === "Compare" ? "/summary" : "/rows"));
        if (!current() || ticket !== request) return;
        content.replaceChildren(tab === "Compare" ? comparisonPanel(data, cfg) : inspector(data));
        if (state !== "complete") content.prepend(box("notice", "Partial run. Coverage and estimates may change."));
      } catch (e) {
        if (current() && ticket === request) content.replaceChildren(hint(e.message));
      }
    }
    function update(run) {
      if (!current()) return;
      const indicator = node("progress");
      indicator.max = run.total || 1;
      indicator.value = run.done;
      indicator.setAttribute("aria-label", "Completed episodes");
      const actions = box("actions", button("New setup", () => setup(cfg.study)));
      if (["running", "paused", "failed"].includes(run.state)) {
        const stop = run.state === "running";
        const control = button(stop ? "Stop run" : "Resume run", async () => {
          if (!stop && !liveConsent(cfg)) return;
          control.disabled = true;
          statusVersion++;
          clearTimeout(pollTimeout);
          report();
          try {
            const next = await api(route + (stop ? "/stop" : "/resume"), {});
            if (current()) { stopping = stop; update(next); }
          } catch (e) {
            if (current()) { report(e.message); control.disabled = false; schedulePoll(); }
          }
        }, stop ? "btn danger" : "btn primary");
        if (stopping && stop) {
          control.disabled = true;
          control.textContent = "Stopping…";
        } else if (!stop) stopping = false;
        actions.append(control);
      }
      status.replaceChildren(
        line(box("actions", tag(humanize(run.state), run.state), code(run.id)), actions),
        line(section(run.done + " / " + run.total + " episodes"), hint(humanize(cfg.phase) + " · " + humanize(cfg.split))),
        indicator);
      if (run.error) status.append(box("notice", run.error));
      if (run.state !== lastState) {
        lastState = run.state;
        exports.replaceChildren(downloads(id, lastState));
        historyList();
        showTab(tab, lastState);
      }
      if (run.state === "running") schedulePoll();
    }
    function schedulePoll() {
      clearTimeout(pollTimeout);
      const version = ++statusVersion;
      pollTimeout = setTimeout(async () => {
        try {
          const next = await api(route);
          if (current() && version === statusVersion) { report(); update(next); }
        } catch (e) {
          if (current() && version === statusVersion) { report(e.message); schedulePoll(); }
        }
      }, 900);
    }
    update(initial);
  } catch (e) {
    if (current()) { report(e.message); view.replaceChildren(button("Retry", () => openRun(id))); }
  }
}
async function init() {
  try {
    const data = await api("templates");
    templates = data.templates;
    allowed = data.live_models;
    drafts = structuredClone(templates);
    for (const [key, [title]] of Object.entries(studies)) {
      const entry = button(node("span", "", key), () => setup(key), "");
      entry.dataset.study = key;
      entry.append(title);
      $("studies").append(entry);
    }
    setup("A");
  } catch (e) {
    report(e.message);
    $("title").textContent = "Workspace unavailable";
    view.replaceChildren(button("Reconnect", () => location.reload()));
  }
}
init();
