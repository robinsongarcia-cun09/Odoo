/** @odoo-module **/
import { Component, onMounted, onPatched, useRef } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { useService } from "@web/core/utils/hooks";

class CunOfferMatrix extends Component {
    static template = "cun_erp_provider_management.CunOfferMatrix";
    static props = { ...standardFieldProps };
    static supportedTypes = ["html"];
    setup() {
        this.area = useRef("area");
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.localChoices = new Map();
        this.lastScroll = { left: 0, top: 0 };
        this.stagingQueue = Promise.resolve();
        onMounted(() => this.renderHtml());
        onPatched(() => this.renderHtml());
    }
    renderHtml() {
        const html = this.props.record.data[this.props.name] || "";
        if (this.area.el && this.area.el.dataset.html !== String(html)) {
            const oldScroll = this.area.el.querySelector(".cun-cmp-scroll");
            if (oldScroll) {
                this.lastScroll = { left: oldScroll.scrollLeft, top: oldScroll.scrollTop };
            }
            // The server may recompute the matrix after staging one selection.
            // Preserve selections from other products while replacing the markup.
            this.area.el.innerHTML = html;
            this.area.el.dataset.html = String(html);
            const summary = document.createElement("div");
            summary.className = "cun-matrix-selection-tags";
            summary.setAttribute("aria-live", "polite");
            this.area.el.append(summary);
            for (const [product, provider] of this.localChoices) {
                this.markChoice(product, provider);
            }
            const newScroll = this.area.el.querySelector(".cun-cmp-scroll");
            if (newScroll) {
                newScroll.scrollLeft = this.lastScroll.left;
                newScroll.scrollTop = this.lastScroll.top;
            }
            this.updateSummary();
        }
    }
    updateSummary() {
        const summary = this.area.el?.querySelector(".cun-matrix-selection-tags");
        if (!summary) return;
        summary.replaceChildren();
        const selected = this.area.el.querySelectorAll(".cun-matrix-check:checked");
        const title = document.createElement("strong");
        title.textContent = `Proveedores seleccionados (${selected.length} productos): `;
        summary.append(title);
        for (const checkbox of selected) {
            const badge = document.createElement("span");
            badge.className = "cun-matrix-tag";
            badge.textContent = `${checkbox.dataset.label || "Producto"}: ${checkbox.dataset.vendor || "Proveedor"}`;
            summary.append(badge);
        }
        this.updateSelectedTotals();
    }
    updateSelectedTotals() {
        if (!this.area.el) return;
        const totals = new Map();
        let totalCun = 0;
        for (const input of this.area.el.querySelectorAll('input.cun-matrix-check:checked')) {
            const value = Number(input.dataset.total);
            if (!Number.isFinite(value)) continue;
            const provider = input.dataset.provider;
            totals.set(provider, (totals.get(provider) || 0) + value);
            totalCun += value;
        }
        const format = (amount, symbol) => `${symbol || ''} ${new Intl.NumberFormat('es-CO', {
            minimumFractionDigits: 2, maximumFractionDigits: 2,
        }).format(amount)}`.trim();
        const fields = this.area.el.querySelectorAll('.cun-selected-provider-total');
        for (const field of fields) {
            const amount = totals.get(field.dataset.provider);
            field.textContent = amount === undefined ? 'No seleccionado' : format(amount, field.dataset.symbol);
        }
        const grand = this.area.el.querySelector('.cun-selected-grand-total');
        if (grand) {
            const symbol = fields[0]?.dataset.symbol || '';
            grand.textContent = totals.size ? format(totalCun, symbol) : 'Pendiente de selección';
        }
    }
    markChoice(product, provider) {
        const peers = this.area.el?.querySelectorAll("input.cun-matrix-check") || [];
        for (const peer of peers) {
            if (peer.dataset.product !== String(product)) continue;
            const chosen = peer.dataset.provider === String(provider);
            peer.checked = chosen;
            peer.closest("td")?.classList.toggle("cun-chosen-offer", chosen);
        }
    }
    async onChange(ev) {
        const checkbox = ev.target.closest("input.cun-matrix-check");
        if (!checkbox) return;
        const product = checkbox.dataset.product;
        const provider = checkbox.dataset.provider;
        // A checkbox represents the ONE winning offer of this product.
        // Clicking an already-selected offer must not silently erase its winner;
        // choosing another provider in the same product replaces it instead.
        if (!checkbox.checked) {
            checkbox.checked = true;
            this.markChoice(product, provider);
            this.updateSummary();
            return;
        }
        const wizardId = this.props.record.resId;
        if (!wizardId || !product || !provider) return;
        // Only one winner is permitted FOR THIS PRODUCT, not for the requisition.
        // Clicking another provider in another product must retain both choices.
        const previous = this.localChoices.get(product) ||
            [...this.area.el.querySelectorAll("input.cun-matrix-check:checked")]
                .find((item) => item.dataset.product === product && item !== checkbox)?.dataset.provider;
        const scroll = this.area.el.querySelector(".cun-cmp-scroll");
        if (scroll) this.lastScroll = { left: scroll.scrollLeft, top: scroll.scrollTop };
        this.localChoices.set(product, provider);
        this.markChoice(product, provider);
        this.updateSummary();
        checkbox.disabled = true;
        try {
            // Serialize writes to the JSON selection map: parallel ORM calls could
            // read the same old map and overwrite another product's winner.
            const next = this.stagingQueue.catch(() => {}).then(() =>
                this.orm.call("cun.requisition.price.comparison.wizard", "action_stage_matrix_choice", [[wizardId], Number(product), Number(provider)])
            );
            this.stagingQueue = next;
            await next;
        } catch (error) {
            if (previous) {
                this.localChoices.set(product, previous);
                this.markChoice(product, previous);
            } else {
                this.localChoices.delete(product);
                checkbox.checked = false;
                checkbox.closest("td")?.classList.remove("cun-chosen-offer");
            }
            this.updateSummary();
            this.notification.add("No se pudo guardar esta selección. Verifique permisos y vuelva a intentarlo.", { type: "danger" });
        } finally {
            checkbox.disabled = false;
            const currentScroll = this.area.el?.querySelector(".cun-cmp-scroll");
            if (currentScroll) {
                currentScroll.scrollLeft = this.lastScroll.left;
                currentScroll.scrollTop = this.lastScroll.top;
            }
        }
    }

}
registry.category("fields").add("cun_offer_matrix", { component: CunOfferMatrix });
