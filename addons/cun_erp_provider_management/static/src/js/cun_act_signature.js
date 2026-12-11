/** @odoo-module **/

function setupSignatureForm(form) {
    const canvas = form.querySelector('.o_cun_signature_pad');
    const hidden = form.querySelector('.o_cun_signature_data');
    const clear = form.querySelector('.o_cun_signature_clear');
    if (!canvas || !hidden) return;

    const ctx = canvas.getContext('2d');
    let drawing = false;
    let dirty = false;
    let last = null;

    function resizeCanvas() {
        const rect = canvas.getBoundingClientRect();
        const ratio = window.devicePixelRatio || 1;
        const snapshot = dirty ? canvas.toDataURL('image/png') : null;
        canvas.width = Math.max(1, Math.floor(rect.width * ratio));
        canvas.height = Math.max(1, Math.floor(rect.height * ratio));
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        ctx.lineWidth = 2.2;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        ctx.strokeStyle = '#17212b';
        if (snapshot) {
            const img = new Image();
            img.onload = () => ctx.drawImage(img, 0, 0, rect.width, rect.height);
            img.src = snapshot;
        }
    }

    function point(ev) {
        const rect = canvas.getBoundingClientRect();
        return {x: ev.clientX - rect.left, y: ev.clientY - rect.top};
    }

    canvas.addEventListener('pointerdown', (ev) => {
        ev.preventDefault();
        canvas.setPointerCapture(ev.pointerId);
        drawing = true;
        dirty = true;
        last = point(ev);
        // A tap/click without movement still counts as a visible signature stroke.
        ctx.beginPath();
        ctx.arc(last.x, last.y, 1.1, 0, Math.PI * 2);
        ctx.fillStyle = '#17212b';
        ctx.fill();
    });
    canvas.addEventListener('pointermove', (ev) => {
        if (!drawing) return;
        ev.preventDefault();
        const current = point(ev);
        ctx.beginPath();
        ctx.moveTo(last.x, last.y);
        ctx.lineTo(current.x, current.y);
        ctx.stroke();
        last = current;
    });
    const stop = () => { drawing = false; last = null; };
    canvas.addEventListener('pointerup', stop);
    canvas.addEventListener('pointercancel', stop);

    if (clear) {
        clear.addEventListener('click', () => {
            const rect = canvas.getBoundingClientRect();
            ctx.clearRect(0, 0, rect.width, rect.height);
            hidden.value = '';
            dirty = false;
        });
    }

    // Interactive character counts for the same fields validated in the Python model.
    for (const [name, limit] of Object.entries({signer_name: 120, signer_document: 20, signer_position: 100})) {
        const field = form.querySelector('[name="' + name + '"]');
        const counter = form.querySelector('[data-cun-signature-counter="' + name + '"]');
        if (!field || !counter) continue;
        const sync = () => { counter.textContent = field.value.length + ' / ' + limit + (name === 'signer_document' ? ' dígitos' : ' caracteres'); };
        field.addEventListener('input', sync);
        sync();
    }

    const documentInput = form.querySelector('[data-cun-only-digits]');
    if (documentInput) {
        documentInput.addEventListener('beforeinput', (ev) => {
            if (ev.data && /[^0-9]/.test(ev.data)) ev.preventDefault();
        });
        documentInput.addEventListener('paste', (ev) => {
            const pasted = ev.clipboardData?.getData('text') || '';
            if (pasted && !/^[0-9]+$/.test(pasted)) {
                ev.preventDefault();
                documentInput.setCustomValidity('Pegue únicamente dígitos, sin puntos ni guiones.');
                documentInput.reportValidity();
            }
        });
        documentInput.addEventListener('input', () => documentInput.setCustomValidity(''));
    }

    form.addEventListener('submit', (ev) => {
        if (documentInput && !/^[0-9]{1,20}$/.test(documentInput.value)) {
            ev.preventDefault();
            documentInput.setCustomValidity('Ingrese un documento de 1 a 20 dígitos, solo números.');
            documentInput.reportValidity();
            return;
        }
        if (!dirty) {
            ev.preventDefault();
            window.alert('Debe dibujar la firma antes de continuar.');
            return;
        }
        hidden.value = canvas.toDataURL('image/png');
    });

    resizeCanvas();
    window.addEventListener('resize', resizeCanvas);
}

function initCunSignatureForms() {
    document.querySelectorAll('.o_cun_signature_form').forEach((form) => {
        if (form.dataset.cunSignatureReady === '1') return;
        form.dataset.cunSignatureReady = '1';
        setupSignatureForm(form);
    });
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initCunSignatureForms, {once: true});
} else {
    initCunSignatureForms();
}
