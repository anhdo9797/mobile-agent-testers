"use strict";
const el = id => document.getElementById(id);
const token = new URLSearchParams(location.hash.slice(1)).get("t") || "";
let frames = [], selection = null, last = "";

function select(index) {
  selection = index;
  const i = index ?? frames.length - 1;
  const frame = frames[i];
  if (!frame) return;
  el("frame").textContent = "#" + frame.id + " · " + frame.action;
  el("count").textContent = (i + 1) + " of " + frames.length;
  el("prev").disabled = i === 0;
  el("next").disabled = i === frames.length - 1;
  el("latest").disabled = selection === null;
  el("shot").src = "/api/frame?" + new URLSearchParams({n: frame.id, t: token});
  el("shot").hidden = false;
}
el("prev").onclick = () => select((selection ?? frames.length - 1) - 1);
el("next").onclick = () => select(selection + 1);
el("latest").onclick = () => select(null);

function node(tag, text) {
  const n = document.createElement(tag);
  n.textContent = text;
  return n;
}
function finding(issue) {
  const card = document.createElement("article");
  const badge = node("b", issue.severity);
  badge.className = issue.severity;
  card.append(badge, node("h3", issue.title), node("small", issue.screen));
  for (const key of ["steps", "actual", "expected"]) {
    card.append(node("h4", key), node("p", issue[key]));
  }
  for (const id of issue.screens) {
    const button = node("button", "Screen " + id);
    button.onclick = () => {
      select(frames.findIndex(f => f.id === id));
      el("shot").scrollIntoView({block: "nearest"});
    };
    card.append(button);
  }
  return card;
}

function render(data) {
  document.title = data.app + " · Local QA";
  el("app").textContent = data.app;
  el("meta").textContent = [data.platform, data.device, data.persona, new Date(data.started).toLocaleString()].join("  ·  ");
  el("status").textContent = data.status;
  el("status").className = data.status;
  el("mission").textContent = data.mission;
  el("summary").textContent = data.summary || (data.status === "running" ? "Testing in progress…" : "No final summary.");
  el("score").textContent = data.score == null ? "" : data.score + "/10";
  el("skipped").textContent = data.skipped ? data.skipped + " actions omitted from the replay trace." : "";
  el("map").hidden = !data.map;
  el("map").href = "/#t=" + encodeURIComponent(token);
  frames = data.frames;
  select(selection);
  el("total").textContent = "Findings · " + data.issues.length;
  el("issues").replaceChildren(...data.issues.map(finding));
  if (!data.issues.length) el("issues").append(node("p", "No issues reported."));
}

async function refresh() {
  try {
    const r = await fetch("/api/local", {headers: {"X-Dashboard-Token": token}});
    if (!r.ok) throw new Error("Open the private report URL returned by mobile-qa.");
    const raw = await r.text();
    const data = JSON.parse(raw);
    if (raw !== last) render(data);
    last = raw;
    el("error").hidden = true;
    if (data.status === "running") setTimeout(refresh, 1500);
  } catch (err) {
    el("error").hidden = false;
    el("error").textContent = err.message + " To reconnect, use qa_report or ./local.sh report.";
  }
}
refresh();
