/** @odoo-module **/

// Defensive fallback for Enterprise Approvals views that can re-inject the
// attach_document widget after XML inheritance. It only runs on CPE forms.
const normalize = (value) => (value || "")
    .toLocaleLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/\s+/g, " ")
    .trim();

function isActiveMarker(marker) {
    if (!marker) {
        return false;
    }
    const style = window.getComputedStyle(marker);
    return style.display !== "none" && style.visibility !== "hidden";
}

function hideCpeNativeActions() {
    const marker = [...document.querySelectorAll(".o_cun_cpe_dom_marker")]
        .find(isActiveMarker);
    if (!marker) {
        return;
    }
    const form = marker.closest(".o_form_view") || document;
    const candidates = form.querySelectorAll(
        ".o_form_statusbar button, .o_form_statusbar .btn, header button, header .btn"
    );
    for (const element of candidates) {
        const label = normalize(element.textContent);
        const isAttachDocument =
            label.includes("adjuntar documento") ||
            label.includes("adjuntar un documento") ||
            label.includes("attach document");

        // En Requisición CUN existe una única salida controlada:
        // "Cancelar requisición". Las acciones estándar Anular/Cancelar de
        // Approval se ocultan solo en este formulario y nunca se toca nuestro
        // botón action_cun_open_cancel_quotation_wizard.
        const isNativeCancel =
            (label === "anular" ||
             label === "cancelar" ||
             label === "withdraw" ||
             label === "cancel") &&
            !label.includes("requisicion");

        if (isAttachDocument || isNativeCancel) {
            element.style.setProperty("display", "none", "important");
            element.setAttribute("aria-hidden", "true");
            element.dataset.cunHiddenNativeAction = "1";
        }
    }
}

// Renombrado y señalización de la pestaña Justificación, sin `required` en el editor.
// Unicamente alcanza formularios CPE, no al resto de Approval ni a Compras.
function highlightCpeReasonTab() {
    const cpeMarkers = document.querySelectorAll('.o_cun_cpe_dom_marker');
    for (const marker of cpeMarkers) {
        if (!isActiveMarker(marker)) {
            continue;
        }
        const form = marker.closest('.o_form_view');
        if (!form) {
            continue;
        }
        const markerMissing = form.querySelector('.o_cun_reason_tab_missing_marker');
        if (!markerMissing) {
            continue;
        }

        // El indicador se calcula por el ORM. Mientras el usuario escribe,
        // el editor HTML es la fuente de verdad para una reacción inmediata.
        let missing = isActiveMarker(markerMissing);
        const editorField = form.querySelector('.o_cun_reason_editor');
        const editable = editorField?.querySelector('[contenteditable="true"]');
        if (editable) {
            const text = (editable.textContent || '')
                .replace(/[\u00a0\u200b\u200c\u200d]/g, ' ').trim();
            const meaningfulMedia = editable.querySelector('img, video, audio, iframe, object, svg');
            missing = !text && !meaningfulMedia;
        }

        // La etiqueta no tiene atributo de color dinámico nativo en Odoo 19.
        // Aplicar la clase a la pestaña ya renderizada evita duplicar páginas.
        const tabs = form.querySelectorAll('.o_notebook_headers .nav-link');
        for (const tab of tabs) {
            const currentLabel = normalize(tab.textContent);
            if (!['descripcion', 'description', 'justificacion'].includes(currentLabel)) {
                continue;
            }
            // Solo CPE: la pestaña nativa conserva estructura y contenidos;
            // reemplazamos su texto, sin duplicar campos ni tocar otros Approval.
            if (currentLabel !== 'justificacion') {
                const directText = [...tab.childNodes].find((node) =>
                    node.nodeType === 3 && ['descripcion', 'description'].includes(normalize(node.textContent))
                );
                if (directText) {
                    directText.textContent = 'Justificación';
                } else {
                    const label = [...tab.querySelectorAll('span')].find((node) =>
                        ['descripcion', 'description'].includes(normalize(node.textContent))
                    );
                    if (label) {
                        label.textContent = 'Justificación';
                    } else {
                        // Las pestañas simples de Odoo no tienen iconos anidados.
                        tab.textContent = 'Justificación';
                    }
                }
            }
            if (tab.classList.contains('o_cun_reason_tab_attention') !== missing) {
                tab.classList.toggle('o_cun_reason_tab_attention', missing);
            }
            break;
        }
    }
}

function refreshCpeFormDecorations() {
    hideCpeNativeActions();
    highlightCpeReasonTab();
}

// La edición de HTML no siempre recalcula el campo Boolean inmediatamente:
// actualizamos el color sin forzar una escritura ni disparar validaciones.
document.addEventListener('input', (event) => {
    if (event.target.closest?.('.o_cun_reason_editor')) {
        highlightCpeReasonTab();
    }
}, true);

const observer = new MutationObserver(refreshCpeFormDecorations);
observer.observe(document.documentElement, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["class", "style"],
});
refreshCpeFormDecorations();
