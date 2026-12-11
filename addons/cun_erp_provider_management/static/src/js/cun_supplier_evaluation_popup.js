/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * Encuestas estrictamente contextualizadas a la OC / requisición CUN abierta.
 * No mostrar encuestas mientras el usuario trabaja en otras áreas del ERP.
 * No sustituye la validación Python del paso de compra correspondiente.
 */
registry.category("services").add("cun_supplier_evaluation_popup", {
    dependencies: ["orm", "action", "notification"],
    start(env, { orm, action, notification }) {
        let busy = false;
        let modalOpen = false;
        let snoozedUntil = 0;
        let lastRoute = "";
        let warnedRoute = "";

        function currentPurchaseContext() {
            const path = window.location.pathname || "";
            // URL de Odoo 19: /odoo/approval.request/107/purchase.order/85
            // y /odoo/purchase.order/85. Nunca usar IDs de otra pantalla.
            const order = path.match(/(?:^|\/)purchase\.order\/(?:purchase\.order\/)?(\d+)(?=\/|$)/);
            if (order) {
                return { order_id: Number(order[1]) };
            }
            const request = path.match(/(?:^|\/)approval\.request\/(?:approval\.request\/)?(\d+)(?=\/|$)/);
            if (request) {
                return { requisition_id: Number(request[1]) };
            }
            return null;
        }

        async function checkPending() {
            const route = window.location.pathname || "";
            if (route !== lastRoute) {
                // Una nueva entrada a la OC debe volver a ofrecer la encuesta,
                // aunque el modal se hubiese cerrado en una visita anterior.
                snoozedUntil = 0;
                lastRoute = route;
            }
            const context = currentPurchaseContext();
            if (!context || busy || modalOpen || Date.now() < snoozedUntil || document.hidden) {
                return;
            }
            busy = true;
            try {
                const due = await orm.call(
                    "cun.supplier.evaluation", "get_my_due_evaluation", [], context);
                // Una navegación ocurrida durante el RPC no debe abrir una
                // encuesta fuera del documento que originó la consulta.
                if (due?.res_id && JSON.stringify(context) === JSON.stringify(currentPurchaseContext())) {
                    modalOpen = true;
                    await action.doAction(due, {
                        onClose: () => {
                            modalOpen = false;
                            // No insistir cada 30 segundos en la misma pantalla.
                            // Se mostrará de nuevo al regresar a esta OC,
                            // recargarla o intentar el paso CUN protegido.
                            snoozedUntil = Number.POSITIVE_INFINITY;
                        },
                    });
                }
            } catch (error) {
                modalOpen = false;
                snoozedUntil = Date.now() + 60000;
                // No ocultar fallas técnicas de apertura: antes el evaluador
                // simplemente nunca veía la encuesta, sin explicación.
                if (route !== warnedRoute && currentPurchaseContext()) {
                    warnedRoute = route;
                    notification.add(
                        "No fue posible abrir la evaluación automáticamente. " +
                        "Ingrese a la pestaña Evaluaciones CUN de esta OC para responderla.",
                        { title: "Evaluación CUN pendiente", type: "warning" }
                    );
                }
                console.warn("CUN: no se pudo consultar la evaluación de esta compra", error);
            } finally {
                busy = false;
            }
        }

        setTimeout(checkPending, 1200);
        setInterval(checkPending, 8000);
        return { checkPending };
    },
});
