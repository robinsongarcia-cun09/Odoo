/** @odoo-module **/

import { Component, onMounted, onWillUnmount, xml } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/**
 * Autoapertura en la vista real de purchase.order. `record.resId` viene del
 * formulario Odoo, no de URL ni de temporizadores. Ante un fallo, el botón
 * nativo «Responder evaluación» sigue disponible en esta misma OC.
 */
const attempted = new Set();

class CunEvalOcLauncher extends Component {
    static props = { ...standardFieldProps };
    static template = xml`<span class="d-none"/>`;

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        onMounted(() => { void this.openForCurrentOrder(); });
        // Si se abandona la OC y se vuelve a ella, volver a ofrecer la
        // encuesta. El modal estándar `target: new` conserva la vista debajo.
        onWillUnmount(() => {
            const id = Number(this.props.record?.resId);
            if (Number.isSafeInteger(id)) {
                attempted.delete(id);
            }
        });
    }

    async openForCurrentOrder() {
        const id = Number(this.props.record?.resId);
        if (!Number.isSafeInteger(id) || id <= 0 || attempted.has(id)) {
            return;
        }
        attempted.add(id);
        try {
            const result = await this.orm.call(
                "cun.supplier.evaluation", "get_my_due_evaluation", [], { order_id: id }
            );
            if (result?.res_id && Number(this.props.record?.resId) === id) {
                await this.action.doAction(result);
            }
        } catch (error) {
            // No se sustituye el formulario por una notificación sin salida.
            // El botón Python en la OC es la alternativa independiente de JS.
            console.error("CUN: autoapertura de evaluación fallida en OC", id, error);
        }
    }
}

registry.category("fields").add("cun_eval_oc_launcher", {
    component: CunEvalOcLauncher,
    supportedTypes: ["integer"],
});
