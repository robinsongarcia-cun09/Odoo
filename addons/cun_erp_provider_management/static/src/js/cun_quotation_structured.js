/** @odoo-module **/

function initStructuredProposalForm(form) {
    const currencyCode = form.dataset.currencyCode || "COP";
    const formatter = new Intl.NumberFormat("es-CO", {
        style: "currency",
        currency: currencyCode,
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    });

    // Separa visualmente moneda e importe para no forzar la anchura de la tabla.
    // El valor mostrado sigue siendo el importe íntegro, con dos decimales.
    function renderMoney(node, amount) {
        if (!node) return;
        const safeAmount = Number.isFinite(amount) ? amount : 0;
        const parts = formatter.formatToParts(safeAmount);
        const currency = parts.filter((part) => part.type === "currency")
            .map((part) => part.value).join("");
        const numeric = parts.filter((part) => part.type !== "currency" && part.type !== "literal")
            .map((part) => part.value).join("");
        const label = formatter.format(safeAmount);
        const currencyNode = document.createElement("small");
        currencyNode.className = "cun-quote-money-symbol";
        currencyNode.textContent = currency;
        currencyNode.setAttribute("aria-hidden", "true");
        const numberNode = document.createElement("span");
        numberNode.className = "cun-quote-money-number";
        numberNode.textContent = numeric;
        numberNode.setAttribute("aria-hidden", "true");
        node.replaceChildren(currencyNode, numberNode);
        node.setAttribute("aria-label", label);
        node.title = label;
    }

    function numberValue(input) {
        const rawValue = String(input?.value || "0").trim().replace(",", ".");
        const value = Number.parseFloat(rawValue);
        return Number.isFinite(value) ? value : 0;
    }

    function refresh() {
        let subtotal = 0;
        let taxes = 0;
        form.querySelectorAll(".o_cun_proposal_line").forEach((row) => {
            const quantity = Number.parseFloat(row.dataset.quantity || "0") || 0;
            const price = numberValue(row.querySelector(".o_cun_price_unit"));
            const taxPercent = numberValue(row.querySelector(".o_cun_tax_percent"));
            const base = quantity * price;
            const tax = base * taxPercent / 100;
            const total = base + tax;
            subtotal += base;
            taxes += tax;
            const target = row.querySelector(".o_cun_line_total");
            if (target) {
                renderMoney(target, total);
            }
        });
        const subtotalNode = form.querySelector(".o_cun_subtotal");
        const taxNode = form.querySelector(".o_cun_tax_total");
        const totalNode = form.querySelector(".o_cun_grand_total");
        renderMoney(subtotalNode, subtotal);
        renderMoney(taxNode, taxes);
        renderMoney(totalNode, subtotal + taxes);
    }


    function initCollapsibleSections() {
        // Acordeón inicialmente cerrado en todas las secciones del formulario.
        // Solo afecta a la presentación: los campos siguen habilitados y
        // los borradores, PDF y validaciones del servidor no cambian.
        const setCollapsed = (section, collapsed) => {
            section.classList.toggle("cun-quote-section-collapsed", collapsed);
            const button = section.querySelector(":scope > .cun-quote-section-head .cun-quote-collapse-btn");
            if (!button) return;
            button.setAttribute("aria-expanded", collapsed ? "false" : "true");
            button.setAttribute("aria-label", collapsed ? "Expandir sección" : "Contraer sección");
            const icon = button.querySelector("i");
            if (icon) icon.className = collapsed ? "fa fa-chevron-down" : "fa fa-chevron-up";
        };

        form.querySelectorAll(".cun-quote-section").forEach((section) => {
            const header = section.querySelector(":scope > .cun-quote-section-head");
            if (!header || header.querySelector(".cun-quote-collapse-btn")) return;
            header.classList.add("cun-quote-section-head-collapsible");

            const button = document.createElement("button");
            button.type = "button";
            button.className = "cun-quote-collapse-btn";
            button.innerHTML = '<i class="fa fa-chevron-down" aria-hidden="true"></i>';
            button.addEventListener("click", () => {
                setCollapsed(section, !section.classList.contains("cun-quote-section-collapsed"));
            });
            header.appendChild(button);
            header.addEventListener("click", (event) => {
                if (!event.target.closest("button, a, input, select, textarea, .cun-help-tooltip")) {
                    button.click();
                }
            });
            setCollapsed(section, true);
        });
        // Los mensajes del navegador deben poder enfocar el campo inválido.
        // expandir primero su sección para evitar "invalid form control is not focusable".
        form.addEventListener("invalid", (event) => {
            const section = event.target.closest(".cun-quote-section");
            if (section) setCollapsed(section, false);
        }, true);
    }

    function initCharacterCounters() {
        const inputs = form.querySelectorAll("input[maxlength], textarea[maxlength]");
        for (const input of inputs) {
            if (!input.name) continue;
            const counter = form.querySelector(`[data-cun-quote-count-for="${input.name}"]`);
            if (!counter) continue;
            const update = () => {
                const length = input.value.length;
                const max = input.maxLength;
                const exceeded = length > max;
                counter.textContent = `${length} / ${max} caracteres` +
                    (exceeded ? ` — Excede el límite en ${length - max}` : "");
                counter.classList.toggle("cun-quote-char-counter-full", length === max);
                counter.classList.toggle("cun-quote-char-counter-exceeded", exceeded);
                input.setCustomValidity(exceeded ? `Máximo permitido: ${max} caracteres.` : "");
            };
            input.addEventListener("input", update);
            input.addEventListener("change", update);
            update();
        }
    }

    function initTableHelps() {
        // La ayuda de cabecera nunca debe quedar dentro de .table-responsive:
        // ese contenedor la recorta cuando hay desplazamiento horizontal.
        const triggers = [...form.querySelectorAll(".o_cun_proposal_table .cun-help-tooltip")];
        if (!triggers.length) return;
        const popup = document.createElement("div");
        popup.id = `cun-quote-table-help-${Math.random().toString(36).slice(2)}`;
        popup.className = "cun-quote-floating-help";
        popup.setAttribute("role", "tooltip");
        popup.hidden = true;
        document.body.appendChild(popup);
        let active = null;
        let pinned = null;

        const place = () => {
            if (!active || popup.hidden) return;
            if (active.getClientRects().length === 0) { hide(); return; }
            const r = active.getBoundingClientRect();
            const w = popup.offsetWidth;
            const h = popup.offsetHeight;
            const left = Math.max(12, Math.min(r.left + r.width / 2 - w / 2, window.innerWidth - w - 12));
            const above = r.top - h - 10 >= 12;
            const top = above ? r.top - h - 10 : Math.min(r.bottom + 10, window.innerHeight - h - 12);
            popup.style.left = `${left}px`;
            popup.style.top = `${Math.max(12, top)}px`;
        };
        function hide() {
            if (active) active.setAttribute("aria-expanded", "false");
            active = null;
            pinned = null;
            popup.hidden = true;
        }
        function show(trigger) {
            if (active && active !== trigger) active.setAttribute("aria-expanded", "false");
            const source = trigger.querySelector(".cun-help-tooltip-box");
            if (!source) return;
            active = trigger;
            popup.textContent = source.textContent.trim();
            popup.hidden = false;
            trigger.setAttribute("aria-expanded", "true");
            place();
        }
        triggers.forEach((trigger) => {
            trigger.removeAttribute("title");
            trigger.setAttribute("aria-describedby", popup.id);
            trigger.setAttribute("aria-expanded", "false");
            trigger.addEventListener("mouseenter", () => show(trigger));
            trigger.addEventListener("mouseleave", () => { if (pinned !== trigger) hide(); });
            trigger.addEventListener("focus", () => show(trigger));
            trigger.addEventListener("blur", () => { if (pinned !== trigger) hide(); });
            trigger.addEventListener("click", (event) => {
                event.stopPropagation();
                if (pinned === trigger) hide();
                else { pinned = trigger; show(trigger); }
            });
            trigger.addEventListener("keydown", (event) => {
                if (event.key === "Escape") { hide(); trigger.blur(); }
                if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    trigger.click();
                }
            });
        });
        document.addEventListener("click", (event) => {
            if (active && !event.target.closest(".o_cun_proposal_table .cun-help-tooltip")) hide();
        });
        window.addEventListener("resize", place);
        window.addEventListener("scroll", place, true);
    }

    function initFieldFormats() {
        // No convertimos datos inválidos silenciosamente (1e3 -> 13 sería peligroso
        // en una propuesta comercial). Se impide escribirlos y las pegadas se
        // señalan con una validación explícita, también comprobada en Python.
        const controls = [...form.querySelectorAll("[data-cun-format]")];
        const checks = {
            integer: (v) => /^[0-9]+$/.test(v),
            decimal: (v) => /^[0-9]+(?:[.,][0-9]+)?$/.test(v),
            percent: (v) => /^[0-9]+(?:[.,][0-9]+)?$/.test(v) && Number(v.replace(",", ".")) <= 100,
            city: (v) => /^[\p{L} ,.’'\-]+$/u.test(v) && /\p{L}/u.test(v),
            address: (v) => /^[\p{L}\p{N} #,./°ºª&():'’\-]+$/u.test(v),
        };
        const messages = {
            integer: "Ingresa solo números enteros no negativos (0, 1, 2...). Sin letras, signos ni decimales.",
            decimal: "Ingresa solo números positivos o cero. Puedes usar coma o punto decimal, sin $, signos ni separadores de miles.",
            percent: "El IVA debe ser un número entre 0 y 100; admite coma o punto decimal, sin el símbolo %.",
            city: "Escribe una ciudad con letras, tildes, espacios, comas, puntos o guiones; no números ni símbolos.",
            address: "La dirección admite letras, números y signos habituales (#, -, /, punto y coma). No utilices símbolos especiales ajenos a una dirección.",
        };
        const valid = (control, v) => !v.trim() || checks[control.dataset.cunFormat](v);
        function validate(control) {
            const ok = valid(control, control.value);
            control.setCustomValidity(ok ? "" : messages[control.dataset.cunFormat]);
            control.classList.toggle("is-invalid", !ok);
            const container = control.closest(".input-group") || control;
            let message = container.nextElementSibling;
            if (!message?.classList.contains("cun-quote-input-error")) {
                message = document.createElement("small");
                message.className = "cun-quote-input-error";
                container.insertAdjacentElement("afterend", message);
            }
            message.textContent = ok ? "" : messages[control.dataset.cunFormat];
            message.hidden = ok;
            return ok;
        }
        controls.forEach((control) => {
            control.addEventListener("beforeinput", (event) => {
                if (event.isComposing || event.inputType !== "insertText" || !event.data) return;
                const start = control.selectionStart ?? control.value.length;
                const end = control.selectionEnd ?? start;
                const candidate = control.value.slice(0, start) + event.data + control.value.slice(end);
                // Las entradas parciales 1, y 1. son necesarias al digitar decimales.
                const format = control.dataset.cunFormat;
                const partialDecimal = (format === "decimal" || format === "percent")
                    && /^[0-9]+[.,]?$/.test(candidate);
                if (!valid(control, candidate) && !partialDecimal) event.preventDefault();
            });
            control.addEventListener("input", () => {
                validate(control);
                if (control.matches(".o_cun_price_unit, .o_cun_tax_percent")) refresh();
            });
            control.addEventListener("change", () => validate(control));
            validate(control);
        });
        form.addEventListener("submit", (event) => {
            const invalid = controls.find((control) => !validate(control));
            if (!invalid) return;
            event.preventDefault();
            const section = invalid.closest(".cun-quote-section");
            const toggle = section?.querySelector(".cun-quote-collapse-btn[aria-expanded='false']");
            toggle?.click();
            invalid.focus();
            invalid.reportValidity();
        });
    }

    function initPdfDialog() {
        const dialog = form.querySelector(".o_cun_quote_pdf_dialog");
        const frame = form.querySelector(".o_cun_quote_pdf_frame");
        const title = form.querySelector(".o_cun_quote_pdf_title");
        const closeButton = form.querySelector(".o_cun_close_pdf_dialog");
        const triggers = form.querySelectorAll(".o_cun_open_pdf_dialog");

        if (!dialog || !frame || !triggers.length) {
            return;
        }

        function closeDialog() {
            if (typeof dialog.close === "function" && dialog.open) {
                dialog.close();
            } else {
                dialog.removeAttribute("open");
            }
            frame.src = "about:blank";
        }

        triggers.forEach((trigger) => {
            trigger.addEventListener("click", () => {
                const url = trigger.dataset.pdfUrl || "";
                if (!url) {
                    return;
                }
                frame.src = url;
                if (title) {
                    title.textContent = trigger.dataset.pdfTitle || "PDF de propuesta";
                }
                if (typeof dialog.showModal === "function" && !dialog.open) {
                    dialog.showModal();
                } else {
                    dialog.setAttribute("open", "open");
                }
            });
        });

        closeButton?.addEventListener("click", closeDialog);
        dialog.addEventListener("cancel", (event) => {
            event.preventDefault();
            closeDialog();
        });
        dialog.addEventListener("click", (event) => {
            if (event.target === dialog) {
                closeDialog();
            }
        });
    }

    function initWarrantyOtherDialog() {
        const typeSelect = form.querySelector(".o_cun_warranty_type");
        const dialog = form.querySelector(".o_cun_warranty_other_dialog");
        const input = form.querySelector(".o_cun_warranty_other_input");
        const summary = form.querySelector(".o_cun_warranty_other_summary");
        const preview = form.querySelector(".o_cun_warranty_other_preview");
        const openButton = form.querySelector(".o_cun_open_warranty_other");
        const closeButton = form.querySelector(".o_cun_close_warranty_other");
        const cancelButton = form.querySelector(".o_cun_cancel_warranty_other");
        const saveButton = form.querySelector(".o_cun_save_warranty_other");

        if (!typeSelect || !dialog || !input || !summary) {
            return;
        }

        let valueBeforeOpen = input.value || "";

        function isOther() {
            return typeSelect.value === "other";
        }

        function updatePreview() {
            const value = input.value.trim();
            if (preview) {
                preview.textContent = value || "Pendiente de definir";
            }
        }

        function syncVisibility() {
            summary.classList.toggle("d-none", !isOther());
            if (!isOther()) {
                input.value = "";
                input.setCustomValidity("");
                updatePreview();
            }
        }

        function openDialog() {
            if (!isOther()) {
                return;
            }
            valueBeforeOpen = input.value || "";
            if (typeof dialog.showModal === "function" && !dialog.open) {
                dialog.showModal();
            } else {
                dialog.setAttribute("open", "open");
            }
            window.setTimeout(() => input.focus(), 0);
        }

        function closeDialog() {
            if (typeof dialog.close === "function" && dialog.open) {
                dialog.close();
            } else {
                dialog.removeAttribute("open");
            }
        }

        function cancelDialog() {
            input.value = valueBeforeOpen;
            updatePreview();
            if (!input.value.trim() && isOther()) {
                typeSelect.value = "";
                syncVisibility();
            }
            closeDialog();
        }

        function saveDialog() {
            const value = input.value.trim();
            if (!value) {
                input.setCustomValidity(
                    "Describe el otro tipo de garantía o selecciona otro tipo."
                );
                input.reportValidity();
                return;
            }
            input.setCustomValidity("");
            updatePreview();
            closeDialog();
        }

        typeSelect.addEventListener("change", () => {
            syncVisibility();
            if (isOther()) {
                openDialog();
            }
        });

        openButton?.addEventListener("click", openDialog);
        closeButton?.addEventListener("click", cancelDialog);
        cancelButton?.addEventListener("click", cancelDialog);
        saveButton?.addEventListener("click", saveDialog);

        dialog.addEventListener("cancel", (event) => {
            event.preventDefault();
            cancelDialog();
        });

        form.addEventListener("submit", (event) => {
            const submitterValue = event.submitter?.value || "";
            if (
                submitterValue === "submit"
                && isOther()
                && !input.value.trim()
            ) {
                event.preventDefault();
                input.setCustomValidity(
                    "Describe el otro tipo de garantía seleccionado."
                );
                openDialog();
                window.setTimeout(() => input.reportValidity(), 0);
            }
        });

        updatePreview();
        syncVisibility();
    }

    form.addEventListener("input", (event) => {
        if (event.target.matches(".o_cun_price_unit, .o_cun_tax_percent")) refresh();
    });
    form.addEventListener("change", (event) => {
        if (event.target.matches(".o_cun_price_unit, .o_cun_tax_percent")) refresh();

        if (event.target.matches('input[name="proposal_source_pdf"]')) {
            const file = event.target.files && event.target.files[0];
            if (file && file.type && file.type !== "application/pdf") {
                event.target.setCustomValidity("Seleccione un archivo PDF.");
            } else {
                event.target.setCustomValidity("");
            }
        }
    });
    initCollapsibleSections();
    initCharacterCounters();
    initTableHelps();
    initFieldFormats();
    initPdfDialog();
    initWarrantyOtherDialog();
    refresh();
}

function initStructuredProposalForms() {
    document.querySelectorAll(".o_cun_structured_proposal").forEach((form) => {
        if (form.dataset.cunTotalsInitialized === "1") {
            return;
        }
        form.dataset.cunTotalsInitialized = "1";
        initStructuredProposalForm(form);
    });
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initStructuredProposalForms, { once: true });
} else {
    initStructuredProposalForms();
}
