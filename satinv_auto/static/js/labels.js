// Generate a printable label containing a QR code and a Code-128 barcode
function showLabel(lot) {
  if (!window.QRCode || !window.JsBarcode) {
    return toast("Label libraries did not load. Check your internet connection.", true);
  }
  $("#label-card")?.remove();
  const card = document.createElement("div");
  card.id = "label-card";
  card.className = "card";
  card.innerHTML = `
    <div id="label-area">
      <div id="qr"></div>
      <div>
        <b>${esc(lot.part_number)}</b><br>${esc(lot.name)}<br>
        Batch: ${esc(lot.batch_no)}<br>
        <svg id="barcode"></svg>
      </div>
    </div>
    <p class="no-print"><button onclick="window.print()">🖨️ Print label</button></p>`;
  $("#page").prepend(card);
  new QRCode($("#qr"), { text: lot.code, width: 128, height: 128 });
  JsBarcode("#barcode", lot.code, { format: "CODE128", width: 2, height: 60, displayValue: true });
  card.scrollIntoView({ behavior: "smooth" });
}
