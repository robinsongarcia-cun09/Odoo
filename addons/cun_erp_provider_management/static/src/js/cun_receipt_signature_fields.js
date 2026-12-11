/** @odoo-module **/

// Presentation only. Python is authoritative for the signature and document.
const CONFIG = {
    signer_name: {limit: 120, widget: 'o_cun_sign_field_name'},
    signer_document: {limit: 20, widget: 'o_cun_sign_field_document'},
    signer_position: {limit: 100, widget: 'o_cun_sign_field_position'},
    observations: {limit: 1000, widget: 'o_cun_sign_field_observations'},
};

function signatureField(input) {
    if (!(input instanceof HTMLInputElement || input instanceof HTMLTextAreaElement)) return null;
    const dialog = input.closest('.o_cun_receipt_signature_modal');
    if (!dialog) return null;
    const widget = input.closest('.o_field_widget');
    for (const [name, config] of Object.entries(CONFIG)) {
        if (input.name === name || widget?.getAttribute('name') === name ||
            widget?.classList.contains(config.widget) || input.closest('.' + config.widget)) {
            return {name, dialog, config};
        }
    }
    return null;
}

function updateField(input, info) {
    input.maxLength = info.config.limit;
    if (info.name === 'signer_document') {
        input.inputMode = 'numeric';
        input.autocomplete = 'off';
        const valid = !input.value || /^[0-9]{1,20}$/.test(input.value);
        input.setCustomValidity(valid ? '' : 'El documento admite solo números, máximo 20 dígitos.');
    }
    const counter = info.dialog.querySelector('[data-cun-sign-count="' + info.name + '"]');
    if (counter) counter.textContent = input.value.length + ' / ' + info.config.limit;
}

// Events are delegated, since Odoo mounts its transient form asynchronously.
document.addEventListener('focusin', (event) => {
    const info = signatureField(event.target);
    if (info) updateField(event.target, info);
}, true);

document.addEventListener('beforeinput', (event) => {
    const info = signatureField(event.target);
    if (info?.name === 'signer_document' && event.data && /[^0-9]/.test(event.data)) {
        event.preventDefault();
    }
}, true);

document.addEventListener('paste', (event) => {
    const info = signatureField(event.target);
    if (info?.name !== 'signer_document') return;
    const pasted = event.clipboardData?.getData('text') || '';
    if (pasted && !/^[0-9]+$/.test(pasted)) {
        event.preventDefault();
        event.target.setCustomValidity('Pegue solo números, sin puntos ni guiones.');
        event.target.reportValidity();
    }
}, true);

document.addEventListener('input', (event) => {
    const info = signatureField(event.target);
    if (info) updateField(event.target, info);
}, true);

document.addEventListener('change', (event) => {
    const info = signatureField(event.target);
    if (info) updateField(event.target, info);
}, true);
