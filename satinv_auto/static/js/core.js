// Shared helper functions
const $ = (selector) => document.querySelector(selector);
let currentUser = null;

// Escape text before putting it into HTML (prevents script injection)
const esc = (value) => String(value ?? "").replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const can = (role) => currentUser.role === "admin" || currentUser.role === role;
const tag = (value) => `<span class="tag ${esc(value)}">${esc(value)}</span>`;

// All communication with the Flask backend goes through this function
async function api(url, data) {
  const options = data === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
  const response = await fetch(url, options);
  const result = await response.json().catch(() => ({ error: "Server error" }));
  if (!response.ok) {
    if (response.status === 401 && url !== "/api/login") showLogin();
    throw new Error(result.error || "Request failed");
  }
  return result;
}

let toastTimer;
function toast(message, isError = false) {
  const box = $("#toast");
  box.textContent = message;
  box.className = isError ? "error" : "";
  box.style.display = "block";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (box.style.display = "none"), 4000);
}

// Run an action and show any error to the user
async function run(action) {
  try { await action(); } catch (error) { toast(error.message, true); }
}

// Build a table. Each cell must already be safe HTML.
function table(headings, rowList) {
  if (!rowList.length) return "<p>No records yet.</p>";
  return `<div class="table-wrap"><table>
    <thead><tr>${headings.map((h) => `<th>${h}</th>`).join("")}</tr></thead>
    <tbody>${rowList.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody>
  </table></div>`;
}

function field(name, label, type = "text", extra = "required") {
  return `<label>${label}<input name="${name}" type="${type}" ${extra}></label>`;
}

function select(name, label, options) {
  return `<label>${label}<select name="${name}">${options
    .map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join("")}</select></label>`;
}

// Send a form to the backend when it is submitted
function onSubmit(selector, handler) {
  const form = $(selector);
  if (!form) return;
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const button = form.querySelector("button:not([type=button])");
    button.disabled = true; // stops accidental double submission
    run(() => handler(Object.fromEntries(new FormData(form)), form))
      .finally(() => (button.disabled = false));
  });
}

// Download any list as a CSV file (opens in Excel)
function downloadCSV(filename, records) {
  if (!records.length) return toast("Nothing to export", true);
  const keys = Object.keys(records[0]).filter((k) => typeof records[0][k] !== "object" || records[0][k] === null);
  const cell = (v) => {
    let s = String(v ?? "");
    if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; // stops spreadsheet formula injection
    return `"${s.replace(/"/g, '""')}"`;
  };
  const csv = [keys.join(","), ...records.map((r) => keys.map((k) => cell(r[k])).join(","))].join("\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  link.download = filename;
  link.click();
  URL.revokeObjectURL(link.href);
}
