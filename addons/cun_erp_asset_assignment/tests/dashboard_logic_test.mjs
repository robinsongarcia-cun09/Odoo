// Pruebas de lógica del componente sin instalar Odoo: node tests/dashboard_logic_test.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source = fs.readFileSync(new URL('../static/src/dashboard/asset_dashboard.js', import.meta.url), 'utf8')
    .replace(/^import .*;\s*$/gm, '').replace('export class', 'class');
let action;
const ctx = { SelectMenu: class {}, Component: class {}, onMounted: () => {}, useState: value => value,
    registry: { category: () => ({ add: () => {} }) },
    useService: name => name === 'action' ? { doAction: value => { action = value; } } : {} };
vm.runInNewContext(source + '\nthis.Dashboard = CunAssetDashboard;', ctx);
const dash = new ctx.Dashboard(); dash.setup();
const base = { product_id: 1, product: 'Portátil', reference: 'P01', serial: 'S01', plaque: '', category: 'TI',
    site: 'Bogotá', location: 'Stock', custodian: '', company_id: 1, quantity: 1, available_qty: 0, assigned_qty: 0, state: 'pending', tracking: 'serial' };
Object.assign(dash.state, { current_company_id: 1, company: '1', warehouses: [
    {id: 1, name: 'Bogotá', company_id: 1}, {id: 2, name: 'Bogotá', company_id: 1}],
    rows: [{...base, key: 'a', warehouse_id: 1, pending_request_id: 10},
        {...base, key: 'b', warehouse_id: 1, pending_request_id: 10, serial: 'S02'},
        {...base, key: 'c', warehouse_id: 2, pending_request_id: false, state: 'available', available_qty: 1},
        {...base, key: 'd', warehouse_id: 1, pending_request_id: 12, state: 'assigned', assigned_qty: 1}],
    pending_requests: [{id: 10, name: 'CUN-ACT-10', company_id: 1, warehouse_id: 1, location: 'Stock', custodian: 'Ana', lines: [base, base]},
        {id: 11, name: 'CUN-ACT-11', company_id: 1, warehouse_id: 2, location: 'Stock', custodian: 'Luis', lines: [base]},
        {id: 12, name: 'CUN-ACT-12', company_id: 1, warehouse_id: 1, location: 'Stock', custodian: 'Ana', lines: [base]}], revision: 1 });
const filter = (field, value) => dash.setFilter(field, {target:{value}});
assert.equal(dash.stats.pending, 3); // una solicitud sin quant también cuenta
assert.equal(dash.stats.available, 1);
assert.strictEqual(dash.filteredRows, dash.filteredRows);
assert.strictEqual(dash.displayedRows, dash.displayedRows);
filter('site', '1'); assert.equal(dash.stats.pending, 2); assert.equal(dash.stats.available, 0);
filter('status', 'pending'); assert.equal(dash.filteredRows.length, 3); // devolución bajo custodia también
assert.equal(dash.stats.pending, 2);
dash.openPending(); assert.equal(JSON.stringify(action.domain[0]), '["id","in",[10,12]]');
filter('site', '2'); assert.equal(dash.stats.pending, 1); assert.equal(dash.filteredRows.length, 0);
dash.resetFilters(); assert.equal(dash.stats.pending, 3);
dash.toggleAvailable(); assert.equal(dash.stats.pending, 0); assert.equal(dash.stats.available, 1);
filter('availability','unavailable'); assert.equal(dash.state.onlyAvailable, false); assert.equal(dash.stats.pending, 2);
dash.resetFilters(); filter('search','CUN-ACT-11'); assert.equal(dash.stats.pending, 1);
dash.resetFilters(); dash.setMode('summary'); assert.equal(dash.displayedRows.length, 2);
let picked; dash.requestNew = row => {picked = row;};
dash.requestSummary(dash.displayedRows.find(r => r.warehouse_id === 2)); assert.equal(picked.warehouse_id,2);
console.log('OK: 15+ aserciones de filtros, KPI, caché, sedes y selección de series.');
let previousAction = action;
dash.state.can_open_product = false;
dash.openProduct(base);
assert.strictEqual(action, previousAction);
dash.state.can_open_product = true;
dash.openProduct(base);
assert.equal(action.res_model, 'product.product');
assert.equal(action.res_id, base.product_id);
console.log('OK: navegación de producto limitada al administrador informado por backend.');
// El botón y el enlace no dependen del estado de la solicitud.
const template = fs.readFileSync(new URL('../static/src/dashboard/asset_dashboard.xml', import.meta.url), 'utf8');
assert.match(template, /<t t-if="state\.selected\.assignment_id"><button.*?>Ver solicitud<\/button>/);
assert.match(template, /<dt>Solicitud vinculada<\/dt>/);
const draft = {...base, state:'reserved', state_label:'Comprometido en borrador', assignment_id:73, assignment_name:'CUN-ASIG-00073'};
dash.inspect(draft);
dash.openAssignment(draft);
assert.equal(action.res_model, 'cun.asset.assignment');
assert.equal(action.res_id, 73);
assert.equal(dash.state.selected, null);
previousAction = action;
let warning;
dash.notification.add = message => { warning = message; };
dash.openAssignment({...draft, assignment_id:false, assignment_name:''});
assert.strictEqual(action, previousAction);
assert.ok(warning);
console.log('OK: enlace a borrador autorizado, referencia visible y sin navegación cuando no hay acceso.');

dash.resetFilters();
assert.equal(dash.filterChoices.site.length, 3);
dash.selectFilter('site','2'); assert.equal(dash.state.site,'2');
assert.equal(dash.stats.available,1);
dash.selectFilter('site',null); assert.equal(dash.state.site,'');
dash.selectTableOption('pageSize',25); assert.equal(dash.state.pageSize,25);
dash.selectTableOption('direction','desc'); assert.equal(dash.state.direction,'desc');
assert.equal(dash.filterLabel('pageSize'),'25');
console.log('OK: selectores OWL, opciones por sede, limpiar selección, paginación y orden.');

// Las devoluciones siguen contando como operaciones pendientes, pero navegan a la entrega original.
dash.resetFilters(); dash.state.pending_requests = [{id:101,root_id:73,name:'CUN-ASIG-00073',company_id:1,warehouse_id:1,location:'Stock',custodian:'Ana',lines:[base]},{id:102,root_id:73,name:'CUN-ASIG-00073',company_id:1,warehouse_id:1,location:'Stock',custodian:'Ana',lines:[base]}]; dash.state.revision++;
assert.equal(dash.stats.pending,2); dash.openPending(); assert.equal(JSON.stringify(action.domain[0]), '["id","in",[73]]');
console.log('OK: devoluciones pendientes agrupadas visualmente en su asignación original.');

// La ubicación física y el nombre del ambiente son buscables, sin alterar KPI.
dash.resetFilters(); dash.setMode('individual');
dash.state.rows = [{...base, key:'room', warehouse_id:1, state:'assigned', assigned_qty:1,
    location:'Sede A/Existencias/PISO 3', environment:'Salón 302', custodian:'Ana', assignment_type:'individual'}];
dash.state.revision++;
filter('search','Salón 302'); assert.equal(dash.filteredRows.length,1);
filter('search','PISO 3'); assert.equal(dash.filteredRows.length,1);
filter('search',''); filter('custodian','Salón 302'); assert.equal(dash.filteredRows.length,1);
assert.match(template, /Ubicación compartida/);
assert.match(template, /Destino previsto/);
console.log('OK: búsqueda por ubicación física y ambiente individual, sin confundir destino previsto con stock real.');
