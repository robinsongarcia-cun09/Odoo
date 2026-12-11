/** @odoo-module **/
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

class CunAssetPdf extends Component {
    static template = "cun_erp_asset_assignment.AssetPdf";
    static props = { ...standardFieldProps };
    get url() {
        const url = this.props.record.data[this.props.name];
        return typeof url === "string" && (/^\/cun\/activos\/acta\/\d+\/(delivery|return)\/(preview|final)$/.test(url) || /^\/cun\/activos\/paz-y-salvo\/\d+$/.test(url)) ? url : false;
    }
}
registry.category("fields").add("cun_asset_pdf", { component: CunAssetPdf, supportedTypes: ["char"] });
