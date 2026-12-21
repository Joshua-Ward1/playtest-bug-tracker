"use strict";
const el = id => document.getElementById(id);
const editor = el("editor"), form = el("report"), auth = el("auth");
let token = "", page = 1, current = null, registering = false;
const size = 10;

function signOut() {
  token = "";
  page = 1;
  current = null;
  editor.close();
  form.reset();
  auth.reset();
  el("rows").replaceChildren();
  el("desk").hidden = el("logout").hidden = true;
  el("intro").hidden = false;
  el("notice").textContent = "";
  mode(false);
}

function mode(create) {
  registering = create;
  el("authTitle").textContent = el("submitAuth").textContent = create ? "Create account" : "Sign in";
  el("toggle").textContent = create ? "Back to sign in" : "Create an account";
  auth.elements.password.autocomplete = create ? "new-password" : "current-password";
  el("notice").textContent = "";
}

async function api(path, method = "GET", body) {
  const headers = {"Content-Type": "application/json"};
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch(path, {method, headers, body: JSON.stringify(body)});
  if (response.status === 204) return;
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401 && token) signOut();
    throw new Error(data.error?.message || "Request failed");
  }
  return data;
}

function handle(id, action, event = "click") {
  el(id).addEventListener(event, async e => {
    e.preventDefault();
    const button = e.submitter || e.currentTarget;
    button.disabled = true;
    el("problem").textContent = el("notice").textContent = "";
    try { await action(); }
    catch (err) { el(editor.open ? "problem" : "notice").textContent = err.message; }
    finally { button.disabled = false; }
  });
}

async function list(target) {
  const data = await api("/bugs?page=" + target + "&per_page=" + size);
  if (!token) return;
  if (target > 1 && !data.items.length) return list(1);
  page = target;
  el("count").textContent = data.total + " SAVED";
  el("rows").replaceChildren();
  if (!data.total) el("rows").textContent = "No reports yet. Start with a bug you can reproduce.";
  for (const item of data.items) {
    const row = document.createElement("button");
    row.className = "row";
    row.textContent = item.title;
    const meta = document.createElement("small");
    meta.textContent = "#" + item.id + " · " + item.build;
    row.append(meta);
    row.onclick = () => edit(item);
    el("rows").append(row);
  }
  el("pager").hidden = data.total <= size;
  el("prev").hidden = page === 1;
  el("next").hidden = page * size >= data.total;
  el("position").textContent = "Page " + page + " of " + Math.ceil(data.total / size);
}

function edit(item) {
  current = item?.id;
  form.reset();
  el("problem").textContent = "";
  el("heading").textContent = current ? "Report #" + current : "New report";
  el("remove").hidden = el("copy").hidden = !current;
  for (const key of new FormData(form).keys()) form.elements[key].value = item?.[key] || "";
  editor.showModal();
}

handle("toggle", () => mode(!registering));
handle("logout", signOut);
handle("auth", async () => {
  const data = Object.fromEntries(new FormData(auth));
  if (registering) await api("/auth/register", "POST", data);
  token = (await api("/auth/login", "POST", data)).access_token;
  auth.reset();
  el("intro").hidden = true;
  el("desk").hidden = el("logout").hidden = false;
  await list(1);
}, "submit");
handle("add", () => edit());
handle("close", () => editor.close());
handle("prev", () => list(page - 1));
handle("next", () => list(page + 1));
handle("report", async () => {
  const body = Object.fromEntries(new FormData(form));
  await api(current ? "/bugs/" + current : "/bugs", current ? "PUT" : "POST", body);
  editor.close();
  await list(current ? page : 1);
}, "submit");
handle("remove", async () => {
  if (!confirm("Permanently delete this report?")) return;
  await api("/bugs/" + current, "DELETE");
  editor.close();
  await list(page);
});
handle("copy", async () => {
  const data = Object.fromEntries(new FormData(form));
  await navigator.clipboard.writeText([data.title, "Build: " + data.build,
    "Steps: " + data.steps, "Expected: " + data.expected, "Actual: " + data.actual].join("\n\n"));
  el("copy").textContent = "Copied";
  setTimeout(() => { el("copy").textContent = "Copy report"; }, 1500);
});
