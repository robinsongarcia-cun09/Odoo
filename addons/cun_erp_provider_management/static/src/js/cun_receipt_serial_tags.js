/** @odoo-module **/

import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { TagsList } from "@web/core/tags_list/tags_list";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/**
 * Readonly CUN presentation for the normal Inventory operation row.
 * The field is recomputed from stock.move.line.lot_id/lot_name by the ORM.
 * TagsList is the same native Odoo component used by many2many_tags.
 * No writes, no serial generation, no interference with the Details wizard.
 */
export class CunReceiptSerialTags extends Component {
    static template = "cun_erp_provider_management.CunReceiptSerialTags";
    static components = { TagsList };
    static props = { ...standardFieldProps };

    get tags() {
        const raw = this.props.record.data[this.props.name] || "";
        const serials = String(raw).split("\n").map((name) => name.trim()).filter(Boolean);
        return serials.map((name, index) => ({ id: index + 1, text: name, title: name }));
    }
    get isMissing() {
        return this.props.record.data.cun_serial_status === "missing";
    }
}

registry.category("fields").add("cun_receipt_serial_tags", {
    component: CunReceiptSerialTags,
    supportedTypes: ["char"],
});
