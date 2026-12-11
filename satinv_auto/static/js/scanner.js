// QR code + barcode scanning: camera, image upload, USB scanner, or typing
let camera = null;

function scannerHTML() {
  return `
    <div id="reader"></div>
    <p class="no-print">
      <button type="button" id="cam-start">📷 Start camera</button>
      <button type="button" id="cam-stop" class="secondary">Stop</button>
    </p>
    <label>Or scan from a photo
      <input type="file" id="scan-file" accept="image/*"></label>
    <div id="file-reader" hidden></div>
    <form id="manual-scan" class="form-grid">
      ${field("code", "USB scanner / type code, then press Enter", "text", 'required autocomplete="off" placeholder="LOT-000001"')}
      <button>Find</button>
    </form>`;
}

function newReader(elementId) {
  if (!window.Html5Qrcode) throw new Error("Scanner library did not load. Check your internet connection.");
  const f = Html5QrcodeSupportedFormats;
  return new Html5Qrcode(elementId, {
    formatsToSupport: [f.QR_CODE, f.CODE_128, f.CODE_39, f.EAN_13, f.EAN_8, f.UPC_A, f.DATA_MATRIX],
  });
}

async function stopCamera() {
  const active = camera;
  camera = null;
  if (!active) return;
  try { await active.stop(); active.clear(); } catch (e) { /* already stopped */ }
}

// onCode(text) is called after any successful scan
function attachScanner(onCode) {
  const button = $("#cam-start");
  button.onclick = () => run(async () => {
    await stopCamera();
    const reader = newReader("reader");
    let handled = false;
    await reader.start(
      { facingMode: "environment" },
      { fps: 10, qrbox: (w, h) => ({ width: Math.floor(w * 0.85), height: Math.floor(h * 0.6) }) },
      async (decoded) => {
        if (handled) return; // one result per scan
        handled = true;
        if (navigator.vibrate) navigator.vibrate(150);
        await stopCamera();
        run(() => onCode(decoded.trim()));
      },
    );
    camera = reader;
    if (!button.isConnected) await stopCamera(); // user left the page while starting
  });
  $("#cam-stop").onclick = stopCamera;

  $("#scan-file").onchange = (event) => run(async () => {
    const file = event.target.files[0];
    if (!file) return;
    await stopCamera();
    let decoded;
    try { decoded = await newReader("file-reader").scanFile(file, false); }
    catch (e) { throw new Error("No QR code or barcode found in that photo"); }
    event.target.value = "";
    await onCode(decoded.trim());
  });

  // A USB/Bluetooth scanner types the code like a keyboard and presses Enter
  onSubmit("#manual-scan", async (data, form) => {
    await onCode(data.code.trim());
    form.reset();
  });
}
