// Login, navigation and automatic alert checking
let renderCount = 0;
let seenAlerts = new Set();

async function render() {
  const ticket = ++renderCount;
  await stopCamera();
  const name = location.hash.slice(1) in pages ? location.hash.slice(1) : "dashboard";
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.hash === "#" + name));
  const page = await pages[name]();
  if (ticket !== renderCount) return; // a newer page was opened meanwhile
  $("#page").innerHTML = page.html;
  page.ready?.();
  checkAlerts();
}

async function checkAlerts() {
  if (!currentUser) return;
  try {
    const list = await api("/api/alerts");
    $("#alert-badge").textContent = list.length;
    const fresh = list.filter((a) => a.level !== "info" && !seenAlerts.has(a.key));
    seenAlerts = new Set(list.map((a) => a.key));
    if (fresh.length) {
      const message = fresh.length === 1 ? fresh[0].message : `${fresh.length} new stock/dispatch/quality alerts`;
      toast("⚠ " + message, true);
      if (window.Notification && Notification.permission === "granted") {
        try { new Notification("SatTrack alert", { body: message }); } catch (e) { /* some phones block this */ }
      }
    }
  } catch (e) { /* retried on the next check */ }
}

function showLogin() {
  currentUser = null;
  stopCamera();
  $("#app-view").hidden = true;
  $("#login-view").hidden = false;
  $("#page").innerHTML = "";
}

function showApp(user) {
  currentUser = user;
  seenAlerts = new Set();
  $("#login-view").hidden = true;
  $("#app-view").hidden = false;
  $("#who").textContent = `${user.username} (${user.role})`;
  run(render);
}

onSubmit("#login-form", async (data, form) => {
  showApp(await api("/api/login", data));
  form.reset();
});
$("#logout").onclick = () => run(async () => { await api("/api/logout", {}); showLogin(); });
window.addEventListener("hashchange", () => currentUser && run(render));
// Every 30 seconds: check alerts and refresh the read-only screens.
// Pages with forms are not refreshed, so typing is never lost.
setInterval(() => {
  if (!currentUser) return;
  const page = location.hash.slice(1) || "dashboard";
  const printing = $("#label-card");
  if (["dashboard", "alerts"].includes(page) && !printing) run(render);
  else checkAlerts();
}, 30000);
api("/api/me").then(showApp).catch(showLogin);
