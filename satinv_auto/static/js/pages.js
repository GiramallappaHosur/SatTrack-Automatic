// One function per screen
const alertHTML = (list) => list.length
  ? list.map((a) => `<div class="alert ${a.level}"><b>${a.type}</b> — ${esc(a.message)}</div>`).join("")
  : "<p>✅ No alerts. Everything is under control.</p>";

const exportButton = '<button class="secondary small" id="export">⬇ Export CSV</button>';

const pages = {
  async dashboard() {
    const d = await api("/api/dashboard");
    const stats = [["Part types", d.components], ["Units (excluding rejected)", d.units],
      ["Pending QC", d.pending_qc], ["Pending dispatch", d.pending_dispatch],
      ["Open NCRs", d.open_ncr], ["QC pass rate", d.pass_rate === null ? "—" : d.pass_rate + "%"]];
    return {
      html: `<h2>Dashboard</h2>
        <div class="stats">${stats.map(([k, v]) => `<div class="card">${k}<b>${v}</b></div>`).join("")}</div>
        <h3>Live alerts</h3>${alertHTML(d.alerts)}`,
    };
  },

  async alerts() {
    const list = await api("/api/alerts");
    return {
      html: `<h2>Stock, dispatch &amp; quality alerts</h2>
        <p><button id="notify">🔔 Enable desktop notifications</button></p>${alertHTML(list)}`,
      ready() {
        $("#notify").onclick = () => run(async () => {
          if (!window.Notification) throw new Error("Notifications are not supported here");
          const permission = await Notification.requestPermission();
          toast(permission === "granted" ? "Notifications enabled" : "Notifications are blocked", permission !== "granted");
        });
      },
    };
  },

  async scan() {
    return {
      html: `<h2>Scan QR code / barcode</h2>
        <div class="card">${scannerHTML()}</div><div id="scan-result"></div>`,
      ready() { attachScanner(showScanResult); },
    };
  },

  async components() {
    const list = await api("/api/components");
    const form = can("store") ? `<form id="component-form" class="card form-grid">
      ${field("part_number", "Part number")}${field("name", "Name")}
      ${select("subsystem", "Subsystem", ["Power", "Attitude Control", "Communication", "On-board Computer", "Thermal", "Structure", "Payload", "Propulsion"].map((x) => [x, x]))}
      ${field("supplier", "Supplier", "text", "")}
      ${select("grade", "Grade", ["Space", "Rad-Hard", "Military", "Industrial", "Commercial"].map((x) => [x, x]))}
      ${field("unit", "Unit", "text", 'required value="pcs"')}
      ${field("min_stock", "Minimum stock", "number", 'required min="0" value="5"')}
      <button>Add component</button></form>` : "";
    return {
      html: `<h2>Component catalogue</h2>${form}<div class="card">${exportButton}
        ${table(["Part no.", "Name", "Subsystem", "Supplier", "Grade", "Approved stock", "Minimum"],
          list.map((c) => [c.part_number, c.name, c.subsystem, c.supplier, c.grade, `${c.available} ${c.unit}`, c.min_stock].map(esc)))}</div>`,
      ready() {
        $("#export").onclick = () => downloadCSV("components.csv", list);
        onSubmit("#component-form", async (data) => {
          await api("/api/components", data); toast("Component added"); await render();
        });
      },
    };
  },

  async stock() {
    const [lots, parts] = await Promise.all([api("/api/lots"), api("/api/components")]);
    const form = can("store") ? `<form id="lot-form" class="card form-grid">
      ${select("component_id", "Component", parts.map((p) => [p.id, `${p.part_number} - ${p.name}`]))}
      ${field("batch_no", "Batch / serial no.")}
      ${field("quantity", "Quantity", "number", 'required min="1"')}
      ${field("location", "Storage location")}
      ${field("expiry_date", "Expiry date (optional)", "date", "")}
      <button>Receive stock</button></form>` : "";
    return {
      html: `<h2>Stock lots</h2>${form}<div class="card">${exportButton}
        ${table(["Code", "Part", "Batch", "Qty", "Reserved", "Location", "Expiry", "QC status", "Label"],
          lots.map((l, i) => [esc(l.code), esc(l.part_number), esc(l.batch_no), l.quantity, l.reserved,
            esc(l.location), esc(l.expiry_date || "—"), tag(l.status),
            `<button class="small" data-label="${i}">QR + Barcode</button>`]))}</div>`,
      ready() {
        $("#export").onclick = () => downloadCSV("stock.csv", lots);
        document.querySelectorAll("[data-label]").forEach((b) => (b.onclick = () => showLabel(lots[b.dataset.label])));
        onSubmit("#lot-form", async (data) => {
          const { code } = await api("/api/lots", data);
          await render();
          toast(`${code} received and sent to quarantine`);
          showLabel((await api("/api/scan/" + code)));
        });
      },
    };
  },

  async quality() {
    const [inspections, ncrs, limits, parts] = await Promise.all(
      ["inspections", "ncrs", "qc-limits", "components"].map((x) => api("/api/" + x)));
    const checks = [["visual_ok", "Visual inspection OK"], ["dimension_ok", "Dimensions OK"],
      ["electrical_ok", "Electrical / functional test OK"], ["document_ok", "Certificate & documents OK"]];
    const form = can("qc") ? `<div class="card"><h3>New inspection</h3>${scannerHTML()}
      <hr><form id="qc-form">
      ${field("code", "Lot code", "text", 'required id="qc-code"')}
      ${checks.map(([n, t]) => `<p><label><input type="checkbox" name="${n}">${t}</label></p>`).join("")}
      <p>${field("remarks", "Remarks (required if anything fails)", "text", "")}</p>
      <p id="limit-hint"></p>
      <p>${field("measured_value", "Measured test value (needed if this part has automatic limits)", "number", 'step="any"')}</p>
      <p>Unticked boxes count as FAILED. If the part has automatic limits, the measured value
      decides the electrical / functional result and that tick box is ignored.</p><button>Submit inspection</button></form></div>` : "";
    return {
      html: `<h2>Quality management</h2>
        <div class="card"><h3>Automatic quality limits</h3>
        ${can("qc") ? `<form id="limit-form" class="form-grid">
          ${select("component_id", "Component", parts.map((p) => [p.id, `${p.part_number} - ${p.name}`]))}
          ${field("parameter", "Test name (e.g. Voltage)")}${field("unit", "Unit (e.g. V)")}
          ${field("min_value", "Minimum allowed", "number", 'required step="any"')}
          ${field("max_value", "Maximum allowed", "number", 'required step="any"')}
          <button>Save limit</button></form>` : ""}
        ${table(["Part no.", "Test", "Minimum", "Maximum", "Unit"], limits.map((q) =>
          [q.part_number, q.parameter, q.min_value, q.max_value, q.unit].map(esc)))}</div>
        ${form}
        <div class="card"><h3>Non-Conformance Reports</h3>
        ${table(["NCR", "Lot", "Problem", "Status", "Corrective action"], ncrs.map((n) => [
          "#" + n.id, esc(n.code), esc(n.description), tag(n.status),
          n.status === "OPEN" && can("qc") ? `<button class="small" data-close="${n.id}">Close NCR</button>` : esc(n.corrective_action)]))}</div>
        <div class="card"><h3>Inspection history</h3>${exportButton}
        ${table(["Date", "Lot", "Result", "Inspector", "Remarks"], inspections.map((i) =>
          [esc(i.created_at), esc(i.code), tag(i.result), esc(i.inspector), esc(i.remarks)]))}</div>`,
      ready() {
        $("#export").onclick = () => downloadCSV("inspections.csv", inspections);
        onSubmit("#limit-form", async (data) => {
          await api("/api/qc-limits", data); await render(); toast("Automatic limit saved");
        });
        // Show the limit for whichever lot is typed or scanned
        const showLimit = async () => {
          const code = $("#qc-code").value.trim();
          let message = "";
          if (code) {
            try {
              const lot = await api("/api/scan/" + encodeURIComponent(code));
              const q = limits.find((x) => x.component_id === lot.component_id);
              message = q ? `Automatic check: ${q.parameter} must be ${q.min_value} to ${q.max_value} ${q.unit}`
                          : "No automatic limit for this part. All four checks are manual.";
            } catch (e) { message = e.message; }
          }
          if ($("#limit-hint")) $("#limit-hint").textContent = message;
        };
        if (can("qc")) $("#qc-code").onchange = showLimit;
        if (can("qc")) attachScanner(async (code) => {
          const lot = await api("/api/scan/" + encodeURIComponent(code));
          $("#qc-code").value = lot.code;
          await showLimit();
          toast(`${lot.code}: ${lot.name}`);
        });
        onSubmit("#qc-form", async (data) => {
          checks.forEach(([n]) => (data[n] = data[n] === "on"));
          const { result } = await api("/api/inspections", data);
          await render(); toast("Inspection saved: " + result, result === "FAIL");
        });
        document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => run(async () => {
          const action = prompt("What corrective action was taken?");
          if (!action) return;
          await api(`/api/ncrs/${b.dataset.close}/close`, { corrective_action: action });
          await render();
        })));
      },
    };
  },

  async dispatch() {
    const orders = await api("/api/dispatches");
    const pending = orders.filter((o) => o.status === "PENDING");
    const forms = can("store") ? `
      <form id="order-form" class="card form-grid">
        ${field("customer", "Customer")}${field("mission", "Mission / project", "text", "")}
        ${field("due_date", "Dispatch due date", "date")}<button>Create order</button></form>
      ${pending.length ? `<div class="card"><h3>Pick items by scanning</h3>
        <form id="item-form" class="form-grid">
        ${select("order_id", "Order", pending.map((o) => [o.id, `DSP-${o.id} - ${o.customer}`]))}
        ${field("code", "Lot code", "text", 'required id="item-code"')}
        ${field("quantity", "Quantity", "number", 'required min="1" value="1"')}
        <button>Add to order</button></form><hr>${scannerHTML()}</div>` : ""}` : "";
    const actions = (o) => {
      if (!can("store")) return "";
      const button = (a, t, c = "") => `<button class="small ${c}" data-order="${o.id}" data-action="${a}">${t}</button>`;
      if (o.status === "PENDING") return button("ship", "🚚 Dispatch") + button("cancel", "Cancel", "danger");
      return o.status === "DISPATCHED" ? button("deliver", "Mark delivered") : "";
    };
    return {
      html: `<h2>Dispatch</h2>${forms}<div class="card">${exportButton}
        ${table(["Order", "Customer", "Mission", "Due", "Items", "Status", "Actions"], orders.map((o) => [
          "DSP-" + o.id, esc(o.customer), esc(o.mission), esc(o.due_date),
          o.items.map((i) => `${esc(i.code)} (${esc(i.part_number)}) × ${i.quantity}`).join("<br>") || "—",
          tag(o.status), actions(o)]))}</div>`,
      ready() {
        $("#export").onclick = () => downloadCSV("dispatches.csv", orders);
        onSubmit("#order-form", async (data) => {
          await api("/api/dispatches", data); await render(); toast("Order created");
        });
        onSubmit("#item-form", async (data) => {
          await api(`/api/dispatches/${data.order_id}/items`, data);
          await render(); toast("Item reserved for order");
        });
        if ($("#item-form")) attachScanner(async (code) => {
          const lot = await api("/api/scan/" + encodeURIComponent(code));
          $("#item-code").value = lot.code;
          toast(`${lot.code}: ${lot.status}, ${lot.quantity - lot.reserved} free. Check quantity, then Add.`, lot.status !== "APPROVED");
        });
        document.querySelectorAll("[data-action]").forEach((b) => (b.onclick = () => run(async () => {
          if (!confirm(`${b.dataset.action.toUpperCase()} order DSP-${b.dataset.order}?`)) return;
          await api(`/api/dispatches/${b.dataset.order}/${b.dataset.action}`, {});
          await render(); toast("Order updated");
        })));
      },
    };
  },

  async activity() {
    const list = await api("/api/activity");
    return {
      html: `<h2>Audit log (latest 200)</h2><div class="card">${exportButton}
        ${table(["Time", "User", "Action", "Details"], list.map((a) => [a.created_at, a.username, a.action, a.details].map(esc)))}</div>`,
      ready() { $("#export").onclick = () => downloadCSV("audit-log.csv", list); },
    };
  },

  async account() {
    let admin = "";
    if (currentUser.role === "admin") {
      const users = await api("/api/users");
      admin = `<h3>Add user</h3><form id="user-form" class="card form-grid">
        ${field("username", "Username")}${field("password", "Password (8+ characters)", "password", 'required minlength="8"')}
        ${select("role", "Role", ["viewer", "store", "qc", "admin"].map((r) => [r, r]))}<button>Add user</button></form>
        <div class="card">${table(["Username", "Role"], users.map((u) => [esc(u.username), esc(u.role)]))}</div>`;
    }
    return {
      html: `<h2>Account</h2><form id="password-form" class="card form-grid">
        ${field("old_password", "Old password", "password")}
        ${field("new_password", "New password (8+ characters)", "password", 'required minlength="8"')}
        <button>Change password</button></form>${admin}`,
      ready() {
        onSubmit("#password-form", async (data, form) => {
          await api("/api/password", data); form.reset(); toast("Password changed");
        });
        onSubmit("#user-form", async (data) => {
          await api("/api/users", data); await render(); toast("User added");
        });
      },
    };
  },
};

async function showScanResult(code) {
  const box = $("#scan-result");
  box.innerHTML = "";
  const lot = await api("/api/scan/" + encodeURIComponent(code));
  const details = [["Code", lot.code], ["Part number", lot.part_number], ["Component", lot.name],
    ["Subsystem", lot.subsystem], ["Batch", lot.batch_no], ["Quantity", `${lot.quantity} ${lot.unit}`],
    ["Reserved", lot.reserved], ["Location", lot.location], ["Expiry", lot.expiry_date || "—"]];
  box.innerHTML = `<div class="card"><h3>${esc(lot.name)} ${tag(lot.status)}</h3>
    ${table(["Field", "Value"], details.map((r) => r.map(esc)))}
    <p><button id="result-label">QR + Barcode label</button></p></div>
    ${can("store") ? `<form id="issue-form" class="card form-grid">
      ${field("quantity", "Quantity to issue (stock OUT)", "number", 'required min="1"')}
      ${field("reason", "Reason / project")}<button>Issue stock</button></form>` : ""}`;
  $("#result-label").onclick = () => showLabel(lot);
  onSubmit("#issue-form", async (data) => {
    await api(`/api/lots/${lot.code}/issue`, data);
    toast("Stock issued"); await showScanResult(lot.code);
  });
}
