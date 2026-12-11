/** @odoo-module **/

import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";

// The default Odoo form can save a new record on page visibility change/unload.
// Limit the exception to the budget request form, leaving all other forms alone.
export class CunBudgetRequestFormController extends FormController {
    beforeVisibilityChange() {
        if (this.model.root.isNew) {
            return;
        }
        return super.beforeVisibilityChange();
    }

    beforeUnload(ev) {
        const record = this.model.root;
        if (record.isNew) {
            // Never call urgentSave for a new request. Let the browser warn on edits.
            if (record.dirty) {
                ev.preventDefault();
                ev.returnValue = "";
            }
            return;
        }
        return super.beforeUnload(ev);
    }

    async confirmDiscardNew() {
        const record = this.model.root;
        if (!(await record.isDirty())) {
            return true;
        }
        const discard = await new Promise((resolve) => {
            let confirmed = false;
            this.dialogService.add(ConfirmationDialog, {
                title: _t("Solicitud sin guardar"),
                body: _t("Los cambios de esta nueva solicitud no se han guardado. ¿Desea descartarlos?"),
                confirmLabel: _t("Descartar"),
                cancelLabel: _t("Seguir editando"),
                confirm: () => { confirmed = true; },
                cancel: () => {},
            }, { onClose: () => resolve(confirmed) });
        });
        if (discard) {
            await record.discard();
        }
        return discard;
    }

    async beforeLeave(options = {}) {
        if (this.model.root.isNew) {
            if (options.forceLeave) {
                return true;
            }
            return this.confirmDiscardNew();
        }
        return super.beforeLeave(options);
    }

    async create() {
        if (this.model.root.isNew) {
            if (await this.confirmDiscardNew()) {
                await this.model.load({ resId: false });
            }
            return;
        }
        return super.create();
    }
}

registry.category("views").add("cun_budget_request_form", {
    ...formView,
    Controller: CunBudgetRequestFormController,
});
