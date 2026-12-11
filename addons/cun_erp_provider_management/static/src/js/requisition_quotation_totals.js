/** @odoo-module **/

function parseNumericValue(value) {
    if (value === null || value === undefined || value === "") {
        return 0;
    }
    const normalized = String(value)
        .trim()
        .replace(/\s/g, "")
        .replace(",", ".");
    const parsed = Number.parseFloat(normalized);
    return Number.isFinite(parsed) ? parsed : 0;
}

function formatAmount(value) {
    const safeValue = Number.isFinite(value) ? value : 0;
    return new Intl.NumberFormat("es-CO", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    }).format(safeValue);
}

function selectedCurrency(select) {
    if (!select) {
        return "";
    }
    const option = select.options[select.selectedIndex];
    return option ? option.textContent.trim() : "";
}

function updateQuotationForm(form) {
    let grandTotal = 0;

    form.querySelectorAll(".cun-quotation-line").forEach((row) => {
        const quantity = parseNumericValue(row.dataset.quantity);
        const priceUnit = parseNumericValue(
            row.querySelector(".cun-price-unit")?.value
        );
        const taxPercent = parseNumericValue(
            row.querySelector(".cun-tax-percent")?.value
        );

        const subtotal = quantity * priceUnit;
        const taxAmount = subtotal * (taxPercent / 100);
        const lineTotal = subtotal + taxAmount;

        grandTotal += lineTotal;

        const totalElement = row.querySelector(".cun-line-total");
        if (totalElement) {
            totalElement.textContent = formatAmount(lineTotal);
        }
    });

    form.querySelectorAll(".cun-proposal-grand-total").forEach((element) => {
        element.textContent = formatAmount(grandTotal);
    });

    const currency = selectedCurrency(
        form.querySelector(".cun-proposal-currency-select")
    );
    form.querySelectorAll(".cun-proposal-currency").forEach((element) => {
        element.textContent = currency;
    });
}

function bindQuotationForm(form) {
    if (form.dataset.cunTotalsBound === "1") {
        return;
    }
    form.dataset.cunTotalsBound = "1";

    form.addEventListener("input", (event) => {
        if (
            event.target.matches(".cun-price-unit") ||
            event.target.matches(".cun-tax-percent")
        ) {
            updateQuotationForm(form);
        }
    });

    form.addEventListener("change", (event) => {
        if (event.target.matches(".cun-proposal-currency-select")) {
            updateQuotationForm(form);
        }
    });

    updateQuotationForm(form);
}

function initializeQuotationTotals() {
    document.querySelectorAll(
        'form[action*="/proveedores/cotizacion/"], form[action*="/my/cotizaciones/"]'
    ).forEach(bindQuotationForm);
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeQuotationTotals);
} else {
    initializeQuotationTotals();
}
