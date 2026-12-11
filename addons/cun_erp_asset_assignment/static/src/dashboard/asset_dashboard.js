/** @odoo-module **/
import { Component, onMounted, useState } from "@odoo/owl";
import { SelectMenu } from "@web/core/select_menu/select_menu";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class CunAssetDashboard extends Component {
    static template = "cun_erp_asset_assignment.AssetDashboard";
    static components = { SelectMenu };
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = useState({
            loading: true, error: "", rows: [], companies: [], warehouses: [], can_manage: false, can_open_product: false,
            pending_requests: [], revision: 0, truncated: false, selected: null, mode: "individual", page: 1, pageSize: 10,
            sort: "plaque", direction: "asc", search: "", onlyAvailable: false,
            company: "", site: "", location: "", category: "", status: "",
            custodian: "", availability: "", assignmentType: "",
        });
        this._cache = new Map();
        this._numberFormat = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 2 });
        this._collator = new Intl.Collator("es", { numeric: true });
        onMounted(() => this.loadData());
    }
    async loadData() {
        this.state.loading = true;
        this.state.error = "";
        try {
            const data = await this.orm.call("cun.asset.dashboard", "get_data", []);
            const previousCompany = this.state.company;
            Object.assign(this.state, data);
            this.state.revision++;
            this._cache.clear();
            const activeCompany = String(data.current_company_id || "");
            const companyIsAllowed = data.companies.some((company) => String(company.id) === previousCompany);
            this.state.company = companyIsAllowed ? previousCompany : activeCompany;
            for (const field of ["site", "location", "category"]) this.state[field] = "";
            this.state.page = 1;
        } catch (error) {
            // El componente debe mantener una pantalla utilizable incluso si el RPC falla.
            // No mostrar cifras 0 como si fueran un resultado real de inventario.
            console.error("No fue posible consultar el panel de activos CUN", error);
            this.state.error = "Error consultando el inventario";
            this.state.rows = [];
            this.state.pending_requests = [];
            this.state.revision++;
            this._cache.clear();
        } finally {
            this.state.loading = false;
        }
    }
    get companyOptions() {
        // Los constructores globales (String, Number...) NO están disponibles
        // directamente en el contexto de expresiones XML de Owl.
        return this.state.companies.map((company) => ({
            ...company,
            value: String(company.id),
        }));
    }
    // Los selectores OWL entregan el valor, no un evento DOM. La búsqueda
    // dentro del menú no cambia el filtro hasta seleccionar una opción.
    selectFilter(field, value) {
        this.setFilter(field, { target: { value: value == null ? "" : String(value) } });
    }
    get filterChoices() {
        return this.memo("selectChoices", JSON.stringify([this.state.revision,this.state.company,this.state.site]), () => this._buildFilterChoices());
    }
    _buildFilterChoices() {
        const all = (rows, label = "Todas") => [{value: "", label}, ...rows];
        const named = (rows) => rows.map(r => ({value:r.value, label:r.name}));
        const text = (field) => this.uniqueOptions(field).map(v => ({value:v, label:v}));
        return {
            company: all(named(this.companyOptions)), site: all(named(this.siteOptions)),
            location: all(text("location")), category: all(text("category")),
            custodian: all(text("custodian"), "Todos"),
            status: all([{value:"available",label:"Disponible"},{value:"assigned",label:"Asignado"},
                {value:"maintenance",label:"Reparación / daño"},{value:"pending",label:"Solicitudes pendientes"},
                {value:"reserved",label:"No disponible"}], "Todos"),
            availability: all([{value:"available",label:"Disponible"},{value:"unavailable",label:"No disponible"}]),
            sort: [{value:"plaque",label:"Placa / referencia"},{value:"product",label:"Producto"},{value:"site",label:"Sede"},
                {value:"quantity",label:"Existencias"},{value:"available_qty",label:"Disponibles"}],
            direction: [{value:"asc",label:"Ascendente"},{value:"desc",label:"Descendente"}],
            pageSize: [10,25,50].map(v => ({value:v,label:String(v)})),
        };
    }
    filterLabel(field) {
        return this.filterChoices[field].find(c => c.value === this.state[field])?.label || "Todas";
    }
    selectTableOption(field, value) {
        if (value == null) return;
        const ev = {target:{value}};
        if (field === "sort") this.setSort(ev);
        else if (field === "direction") this.setDirection(ev);
        else if (field === "pageSize") this.setPageSize(ev);
    }
    setFilter(field, event) {
        this.state[field] = event.target.value;
        if (field === "availability" || field === "status") this.state.onlyAvailable = false;
        if (field === "company") {
            this.state.site = "";
            this.state.location = "";
            this.state.category = "";
            this.state.custodian = "";
        } else if (field === "site") {
            this.state.location = "";
            this.state.category = "";
            this.state.custodian = "";
        }
        this.state.page = 1;
    }
    setMode(mode) { this.state.mode = mode; this.state.page = 1; }
    setSort(event) { this.state.sort = event.target.value; this.state.page = 1; }
    setDirection(event) { this.state.direction = event.target.value; this.state.page = 1; }
    setPageSize(event) { this.state.pageSize = Number(event.target.value) || 10; this.state.page = 1; }
    toggleAvailable() {
        this.state.onlyAvailable = !this.state.onlyAvailable;
        if (this.state.onlyAvailable) {
            this.state.availability = "";
            this.state.status = "";
        }
        this.state.page = 1;
    }
    resetFilters() {
        for (const key of ["search", "site", "location", "category", "status", "custodian", "availability", "assignmentType"]) {
            this.state[key] = "";
        }
        // «Limpiar filtros» vuelve a la compañía activa, no a todas.
        this.state.company = String(this.state.current_company_id || "");
        this.state.onlyAvailable = false;
        this.state.page = 1;
    }
    get siteOptions() {
        return this.state.warehouses.filter((w) => !this.state.company || String(w.company_id) === this.state.company)
            .map((w) => ({ ...w, value: String(w.id) }));
    }
    memo(name, key, compute) {
        const cached = this._cache.get(name);
        if (cached && cached.key === key) return cached.value;
        const value = compute();
        this._cache.set(name, { key, value });
        return value;
    }
    get filterKey() {
        const s = this.state;
        return JSON.stringify([s.revision, s.company, s.site, s.location, s.category,
            s.status, s.custodian, s.search, s.availability, s.onlyAvailable, s.assignmentType]);
    }
    uniqueOptions(field) {
        const s = this.state;
        return this.memo(`options:${field}`, JSON.stringify([s.revision, s.company, s.site]), () => {
            const rows = s.rows.filter((row) =>
                (!s.company || String(row.company_id) === s.company)
                && (!s.site || String(row.warehouse_id) === s.site));
            const values = [...new Set(rows.map((row) => row[field]).filter(Boolean))];
            return values.sort(this._collator.compare);
        });
    }
    get pendingIds() {
        const s = this.state;
        return this.memo("pending", this.filterKey, () => {
            const query = s.search.trim().toLocaleLowerCase("es");
            const person = s.custodian.trim().toLocaleLowerCase("es");
            // Los filtros patrimoniales adicionales se aplican a los bienes vinculados.
            // Una solicitud sin quant sigue contando con filtros generales.
            const inventoryFilter = Boolean(s.onlyAvailable || s.availability || (s.status && s.status !== "pending"));
            const matching = inventoryFilter ? new Set(this.filteredRows.map((r) => r.pending_request_id).filter(Boolean)) : null;
            const locationMatches = s.location ? new Set(this.filteredRows.map((r) => r.pending_request_id).filter(Boolean)) : null;
            return s.pending_requests.filter((r) => {
                if (s.assignmentType && r.assignment_type !== s.assignmentType) return false;
                if (s.company && String(r.company_id) !== s.company) return false;
                if (s.site && String(r.warehouse_id) !== s.site) return false;
                if (s.location && r.location !== s.location && !locationMatches.has(r.id)) return false;
                if (person && ![r.custodian, r.environment].some(v => String(v || '').toLocaleLowerCase('es').includes(person))) return false;
                if (matching && !matching.has(r.id)) return false;
                const ownMatch = [r.name, r.custodian, r.environment, r.location].some((v) => String(v || "").toLocaleLowerCase("es").includes(query));
                if (!s.category && (!query || ownMatch)) return true;
                return r.lines.some((line) => (!s.category || line.category === s.category)
                    && (!query || ownMatch || [line.product, line.reference, line.serial, line.plaque].some((v) => String(v || "").toLocaleLowerCase("es").includes(query))));
            }).map((r) => r.id);
        });
    }
    openPending() {
        this.action.doAction({ type: "ir.actions.act_window", name: "Solicitudes pendientes",
            res_model: "cun.asset.assignment", views: [[false, "list"], [false, "form"]],
            domain: [["id", "in", [...new Set(this.state.pending_requests.filter(r => this.pendingIds.includes(r.id)).map(r => r.root_id || r.id))]], "|", ["state", "in", ["submitted", "approved", "preparing", "awaiting_signature", "return_requested", "return_transfer", "return_signature"]], ["return_child_ids", "any", [["state", "in", ["return_requested", "return_transfer", "return_signature"]]]]], target: "current" });
    }
    get filteredRows() {
        const s = this.state;
        const query = s.search.trim().toLocaleLowerCase("es");
        return this.memo("filtered", this.filterKey, () => s.rows.filter((r) => {
            if (query && ![r.product, r.reference, r.serial, r.plaque, r.custodian, r.environment, r.location].some((v) => String(v || "").toLocaleLowerCase("es").includes(query))) return false;
            if (s.assignmentType && r.assignment_type !== s.assignmentType) return false;
                if (s.company && String(r.company_id) !== s.company) return false;
            if (s.site && String(r.warehouse_id) !== s.site) return false;
            if (s.location && r.location !== s.location) return false;
            if (s.category && r.category !== s.category) return false;
            if (s.status === "pending" ? !r.pending_request_id : (s.status && r.state !== s.status)) return false;
            if (s.custodian && ![r.custodian, r.environment].some(v => String(v || '').toLocaleLowerCase('es').includes(s.custodian.trim().toLocaleLowerCase('es')))) return false;
            if (s.availability === "available" && r.available_qty <= 0) return false;
            if (s.availability === "unavailable" && r.available_qty > 0) return false;
            if (s.onlyAvailable && r.available_qty <= 0) return false;
            return true;
        }));
    }
    get stats() {
        return this.memo("stats", this.filterKey, () => {
        const rows = this.filteredRows;
        const sum = (predicate, field = "quantity") => rows.reduce((acc, r) => acc + (predicate(r) ? r[field] : 0), 0);
        return {
            available: sum((r) => r.available_qty > 0, "available_qty"),
            assigned: sum((r) => r.state === "assigned", "assigned_qty"),
            pending: this.pendingIds.length,
        };
        });
    }
    get sites() {
        return this.memo("sites", this.filterKey, () => {
        // Comparar bienes asignados contra el total de bienes identificados
        // en cada sede. Para custodias históricas sin quant conciliado,
        // incluir la unidad en el total sin duplicar las existencias físicas.
        const map = new Map();
        for (const row of this.filteredRows) {
            const key = `${row.company_id}:${row.warehouse_id || 0}:${row.site}`;
            if (!map.has(key)) {
                map.set(key, { key, name: row.site, total: 0, assigned: 0 });
            }
            const entry = map.get(key);
            const physical = Math.max(0, Number(row.quantity) || 0);
            const assigned = row.state === "assigned" ? Math.max(0, Number(row.assigned_qty) || 0) : 0;
            // La unidad históricamente asignada sin existencias conciliadas
            // debe formar parte del denominador y no superar el 100 %.
            const total = Math.max(physical, assigned);
            entry.total += total;
            entry.assigned += Math.min(assigned, total);
        }
        return [...map.values()]
            .sort((a, b) => a.name.localeCompare(b.name, "es"))
            .map((item) => ({
                ...item,
                percentage: item.total > 0 ? Math.max(0, Math.min(100, (100 * item.assigned) / item.total)) : 0,
            }));
        });
    }
    get summaryRows() {
        return this.memo("summary", this.filterKey, () => {
        const map = new Map();
        for (const r of this.filteredRows) {
            const key = `${r.company_id}:${r.warehouse_id}:${r.product_id}`;
            if (!map.has(key)) map.set(key, {
                key, product: r.product, reference: r.reference, category: r.category,
                site: r.site, company_id: r.company_id, warehouse_id: r.warehouse_id, quantity: 0, available_qty: 0, assigned: 0, product_id: r.product_id, tracking: r.tracking,
            });
            const item = map.get(key);
            item.quantity += r.quantity;
            item.available_qty += r.available_qty;
            if (r.state === "assigned") item.assigned += r.assigned_qty;
        }
        return [...map.values()];
        });
    }
    get displayedRows() {
        const rows = this.state.mode === "individual" ? this.filteredRows : this.summaryRows;
        const field = this.state.sort;
        const dir = this.state.direction === "desc" ? -1 : 1;
        return this.memo("sorted", JSON.stringify([this.filterKey, this.state.mode, field, dir]), () => [...rows].sort((a, b) => {
            const valueA = a[field] ?? "";
            const valueB = b[field] ?? "";
            if (typeof valueA === "number" && typeof valueB === "number") return dir * (valueA - valueB);
            return dir * this._collator.compare(String(valueA), String(valueB));
        }));
    }
    get pageCount() { return Math.max(1, Math.ceil(this.displayedRows.length / this.state.pageSize)); }
    get currentPageRows() { return this.displayedRows.slice((this.state.page - 1) * this.state.pageSize, this.state.page * this.state.pageSize); }
    gotoPage(page) { this.state.page = Math.max(1, Math.min(page, this.pageCount)); }
    formatCount(n) { return this._numberFormat.format(n || 0); }
    openProduct(row) {
        // Navegación nativa a Inventario; respeta los permisos estándar del usuario.
        if (!this.state.can_open_product || !row || !row.product_id) return;
        this.state.selected = null;
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Ficha del producto",
            res_model: "product.product",
            res_id: row.product_id,
            views: [[false, "form"]],
            target: "current",
        });
    }
    requestNew(row = false) {
        // Dashboard → solicitud: conservar el bien físico, su serie, sede y
        // ubicación exacta. No solicitar al colaborador información de inventario.
        const selected = row && row.product_id ? row : false;
        const context = { default_reason: "Asignación de activo al colaborador" };
        if (selected) {
            context.default_company_id = selected.company_id;
            context.default_warehouse_id = selected.warehouse_id;
            context.default_source_location_id = selected.location_id;
            context.default_line_ids = [[0, 0, {
                product_id: selected.product_id, lot_id: selected.lot_id,
                quantity: 1,
            }]];
        } else if (this.state.site) {
            const site = this.state.rows.find((r) => String(r.warehouse_id) === this.state.site && r.warehouse_id);
            if (site) {
                context.default_company_id = site.company_id;
                context.default_warehouse_id = site.warehouse_id;
            }
        }
        this.action.doAction({
            type: "ir.actions.act_window", name: "Crear solicitud de asignación",
            res_model: "cun.asset.assignment", views: [[false, "form"]],
            target: "current", context,
        });
    }
    requestSummary(row) {
        const candidate = this.filteredRows.find((unit) => unit.product_id === row.product_id
            && unit.company_id === row.company_id && unit.warehouse_id && unit.warehouse_id === row.warehouse_id
            && unit.tracking === "serial" && unit.available_qty >= 1);
        if (!candidate) {
            this.notification.add("No hay unidades disponibles en esta sede.", { type: "warning" });
            return;
        }
        this.requestNew(candidate);
    }
    inspect(row) { this.state.selected = row; }
    closeDetail() { this.state.selected = null; }
    openAssignment(row) {
        if (!row.assignment_id) {
            this.notification.add("No hay una asignación activa vinculada a este bien.", { type: "warning" });
            return;
        }
        this.closeDetail();
        this.action.doAction({
            type: "ir.actions.act_window", name: "Asignación del bien",
            res_model: "cun.asset.assignment", res_id: row.assignment_id,
            views: [[false, "form"]], target: "current",
        });
    }
}
registry.category("actions").add("cun_erp_asset_assignment.asset_dashboard", CunAssetDashboard);
