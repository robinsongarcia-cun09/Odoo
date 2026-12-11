/** Portal de firma de activos CUN: sin frameworks ni servicios de terceros. */
(function () {
    "use strict";
    const form = document.getElementById("cunAssetPortalSignatureForm");
    const canvas = document.getElementById("cunSignatureCanvas");
    if (!form || !canvas) return;
    const ctx = canvas.getContext("2d");
    const error = document.getElementById("cunSignatureError");
    const clear = document.getElementById("cunClearSignature");
    let started = false;
    let drawing = false;

    function setup() {
        const rect = canvas.getBoundingClientRect();
        const ratio = Math.min(window.devicePixelRatio || 1, 2);
        canvas.width = Math.max(1, Math.round(rect.width * ratio));
        canvas.height = Math.max(1, Math.round(rect.height * ratio));
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, rect.width, rect.height);
        ctx.strokeStyle = "#1f2937";
        ctx.lineWidth = 2.3;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        started = false;
    }
    setup();
    function position(event) {
        const rect = canvas.getBoundingClientRect();
        return { x: event.clientX - rect.left, y: event.clientY - rect.top };
    }
    canvas.addEventListener("pointerdown", (event) => {
        event.preventDefault();
        drawing = true;
        canvas.setPointerCapture(event.pointerId);
        const point = position(event);
        ctx.beginPath();
        ctx.moveTo(point.x, point.y);
    });
    canvas.addEventListener("pointermove", (event) => {
        if (!drawing) return;
        event.preventDefault();
        const point = position(event);
        ctx.lineTo(point.x, point.y);
        ctx.stroke();
        started = true;
    });
    function end(event) {
        if (!drawing) return;
        drawing = false;
        try { canvas.releasePointerCapture(event.pointerId); } catch (_) { /* no op */ }
    }
    canvas.addEventListener("pointerup", end);
    canvas.addEventListener("pointercancel", end);
    clear.addEventListener("click", () => { setup(); error.textContent = ""; });
    form.addEventListener("submit", (event) => {
        if (!started) {
            event.preventDefault();
            error.textContent = "Dibuje su firma antes de continuar.";
            return;
        }
        if (!document.getElementById("cunAccept").checked) {
            event.preventDefault();
            error.textContent = "Confirme que ha leído el acta.";
            return;
        }
        document.getElementById("cunSignatureValue").value = canvas.toDataURL("image/png");
        document.getElementById("cunConfirmButton").disabled = true;
    });
})();
