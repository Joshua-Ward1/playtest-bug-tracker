"use strict";
const el = (id) => document.getElementById(id);
const auth = el("auth"),
  editor = el("editor"),
  form = el("report"),
  security = el("security");
const size = 10;
let user = null,
  page = 1,
  current = null,
  mode = "register",
  listRequest = 0;

function showPassword(visible) {
  el("password").type = visible ? "text" : "password";
  el("reveal").setAttribute("aria-label", visible ? "Hide password" : "Show password");
  el("reveal").setAttribute("aria-pressed", String(visible));
}

const modes = {
  register: {
    title: "Join Playtest",
    submit: "Create account",
    prompt: "Already have an account?",
    toggle: "Sign in",
  },
  session: {
    title: "Sign in",
    submit: "Sign in",
    prompt: "New to Playtest?",
    toggle: "Create an account",
  },
  recover: { title: "Reset password", submit: "Reset password", prompt: "", toggle: "Back to sign in" },
};

function setMode(next) {
  mode = next;
  const labels = modes[mode];
  const reset = mode === "recover";
  const login = mode === "session";
  el("authTitle").textContent = labels.title;
  el("submitAuth").textContent = labels.submit;
  el("prompt").textContent = labels.prompt;
  el("toggle").textContent = labels.toggle;
  el("passwordLabel").textContent = reset ? "New password" : "Password";
  el("password").autocomplete = login ? "current-password" : "new-password";
  el("password").placeholder = login ? "Enter your password" : "Create a password";
  el("password").minLength = login ? 1 : 15;
  el("hint").hidden = login;
  el("forgot").hidden = !login;
  el("instructions").hidden = el("recoveryField").hidden = el("recovery").disabled = !reset;
  el("notice").textContent = el("password").value = el("recovery").value = "";
  showPassword(false);
}

function showIntro() {
  user = current = null;
  page = 1;
  listRequest++;
  document.querySelectorAll("dialog[open]").forEach((dialog) => dialog.close());
  for (const item of [auth, form, el("replace")]) item.reset();
  el("code").value = "";
  el("count").textContent = el("deskNotice").textContent = "";
  el("rows").replaceChildren();
  el("desk").hidden = el("logout").hidden = el("pager").hidden = true;
  el("intro").hidden = false;
  document.body.classList.remove("signed");
  setMode("session");
}

async function api(path, method = "GET", body) {
  const headers = { "Content-Type": "application/json", "X-Playtest": "web" };
  const owner = user;
  // The cookie is shared between tabs. This ID is specific to the open workspace.
  if (owner) headers["X-Playtest-User"] = String(owner.id);
  const response = await fetch(path, { method, headers, body: JSON.stringify(body) });
  if (response.status === 204) return;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = data.error?.message || "Couldn’t reach Playtest. Try again shortly.";
    if (response.status === 401 && owner && user === owner) {
      showIntro();
      throw new Error("Your session ended. Please sign in again.");
    }
    throw new Error(message);
  }
  return data;
}

function errorTarget() {
  if (editor.open) return el("problem");
  if (security.open) return el("codeError");
  return el(user ? "deskNotice" : "notice");
}

function handle(id, action, event = "click") {
  el(id).addEventListener(event, async (e) => {
    e.preventDefault();
    const buttons =
      event === "submit" ? [...e.currentTarget.querySelectorAll("button")] : [e.currentTarget];
    buttons.forEach((button) => (button.disabled = true));
    errorTarget().textContent = "";
    try {
      await action();
    } catch (err) {
      errorTarget().textContent = err.message;
    } finally {
      buttons.forEach((button) => (button.disabled = false));
    }
  });
}

async function list(target) {
  // An older page request can finish after a user switches pages or signs out.
  const request = ++listRequest;
  const data = await api("/bugs?page=" + target + "&per_page=" + size);
  if (!user || request !== listRequest) return;
  if (target > 1 && !data.items.length) return list(1);
  page = target;
  el("count").textContent = data.total + " saved · Private to you";
  el("rows").replaceChildren();
  if (!data.total) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "No reports yet. Choose New report to log your first bug.";
    el("rows").append(empty);
  }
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

async function enter(account) {
  user = account;
  auth.reset();
  showPassword(false);
  el("intro").hidden = true;
  el("desk").hidden = el("logout").hidden = false;
  el("deskNotice").textContent = "";
  el("manage").textContent = account.has_recovery ? "Replace recovery code" : "Set up a recovery code";
  document.body.classList.add("signed");
  await list(1);
}

function saveCode(value, status) {
  el("securityTitle").textContent = "Save your recovery code";
  el("codeStatus").textContent = status;
  el("replace").reset();
  el("cancelCode").hidden = el("replace").hidden = true;
  el("saveCode").hidden = false;
  el("code").type = "password";
  el("code").value = value;
  el("showCode").textContent = "Show code";
  el("copyCode").textContent = "Copy code";
  el("codeError").textContent = "";
  if (!security.open) security.showModal();
}

security.addEventListener("cancel", (e) => {
  if (el("code").value) e.preventDefault();
});
security.addEventListener("close", () => {
  el("replace").reset();
  el("code").value = "";
  el("codeError").textContent = "";
});
document.querySelectorAll(".close").forEach((button) => {
  button.onclick = () => button.closest("dialog").close();
});
handle("help", () => el("about").showModal());
handle("toggle", () => setMode(mode === "session" ? "register" : "session"));
handle("forgot", () => setMode("recover"));
el("reveal").onclick = () => showPassword(el("password").type === "password");
handle("logout", async () => {
  await api("/auth/logout", "POST");
  showIntro();
});
handle(
  "auth",
  async () => {
    const data = Object.fromEntries(new FormData(auth));
    if (mode === "recover") {
      const result = await api("/auth/recover", "POST", data);
      setMode("session");
      saveCode(
        result.recovery_code,
        "Password reset. Sign in with your new password after saving this code.",
      );
      return;
    }
    if (mode === "register") {
      const result = await api("/auth/register", "POST", data);
      setMode("session");
      saveCode(result.recovery_code, "Your account is ready.");
    }
    await enter(await api("/auth/session", "POST", data));
  },
  "submit",
);
handle("manage", () => {
  el("securityTitle").textContent = "Recovery code";
  el("cancelCode").hidden = el("replace").hidden = false;
  el("saveCode").hidden = true;
  security.showModal();
});
handle(
  "replace",
  async () => {
    const data = Object.fromEntries(new FormData(el("replace")));
    const result = await api("/auth/recovery-code", "POST", data);
    el("manage").textContent = "Replace recovery code";
    saveCode(result.recovery_code, "Your new code is ready. Older codes no longer work.");
  },
  "submit",
);
handle("showCode", () => {
  const reveal = el("code").type === "password";
  el("code").type = reveal ? "text" : "password";
  el("showCode").textContent = reveal ? "Hide code" : "Show code";
  if (reveal) el("code").select();
});
handle("copyCode", async () => {
  await navigator.clipboard.writeText(el("code").value);
  el("copyCode").textContent = "Code copied";
});
handle("done", () => security.close());

function edit(item) {
  current = item?.id;
  form.reset();
  el("problem").textContent = "";
  el("heading").textContent = current ? "Report #" + current : "New report";
  el("remove").hidden = el("copy").hidden = !current;
  for (const key of new FormData(form).keys()) form.elements[key].value = item?.[key] || "";
  editor.showModal();
}

handle("add", () => edit());
handle("prev", () => list(page - 1));
handle("next", () => list(page + 1));
handle(
  "report",
  async () => {
    const body = Object.fromEntries(new FormData(form));
    await api(current ? "/bugs/" + current : "/bugs", current ? "PUT" : "POST", body);
    editor.close();
    await list(current ? page : 1);
  },
  "submit",
);
handle("remove", async () => {
  if (!confirm("Permanently delete this report?")) return;
  await api("/bugs/" + current, "DELETE");
  editor.close();
  await list(page);
});
handle("copy", async () => {
  const data = Object.fromEntries(new FormData(form));
  await navigator.clipboard.writeText(
    [
      data.title,
      "Game / build: " + data.build,
      "Steps: " + data.steps,
      "Expected: " + data.expected,
      "Actual: " + data.actual,
    ].join("\n\n"),
  );
  el("copy").textContent = "Copied";
  setTimeout(() => {
    el("copy").textContent = "Copy report";
  }, 1500);
});

async function resume() {
  const account = await api("/auth/session").catch(() => null);
  if (account && !user && !security.open && mode === "register" && !el("email").value)
    await enter(account);
}
resume().catch((err) => {
  errorTarget().textContent = err.message;
});
window.addEventListener("pageshow", (event) => {
  if (event.persisted) location.reload();
});
