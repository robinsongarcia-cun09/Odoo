/** @odoo-module **/

// CUN Portal: breadcrumb único, retorno al listado y visor PDF sin salir del portal.
// No altera controladores ni estados nativos de Compras, Ventas o Contabilidad.

function cunV83PageContext() {
    const path = window.location.pathname.replace(/\/+$/, "") || "/";
    const query = new URLSearchParams(window.location.search);
    const profileTabs = {profile: "Datos básicos", categories: "Categorías",
        tax: "Información tributaria", bank: "Información bancaria",
        documents: "Documentos", acts: "Actas", changes: "Solicitudes de cambio"};
    if (path.startsWith("/my/cotizaciones")) {
        return {list: "/my/cotizaciones", label: "Cotizaciones CUN",
            detail: path !== "/my/cotizaciones"};
    }
    if (path.startsWith("/my/purchase")) {
        return {list: "/my/purchase", label: "Órdenes de compra",
            detail: path !== "/my/purchase" && !/^\/my\/purchase\/page\/\d+$/.test(path)};
    }
    if (path.startsWith("/my/orders")) {
        return {list: "/my/orders", label: "Órdenes de venta",
            detail: path !== "/my/orders" && !/^\/my\/orders\/page\/\d+$/.test(path)};
    }
    if (path.startsWith("/my/invoices")) {
        let lastInvoiceRoute = "";
        try {
            lastInvoiceRoute = window.localStorage.getItem("cunProviderPortalActiveRouteV171") || "";
        } catch { /* El portal también funciona sin almacenamiento del navegador. */ }
        const bills = query.get("filterby") === "bills" ||
            (!query.has("filterby") && lastInvoiceRoute === "nuestras_facturas");
        const list = bills ? "/my/invoices?filterby=bills" : "/my/invoices?filterby=invoices";
        const label = bills ? "Facturas de proveedor" : "Facturas";
        return {list, label, detail: path !== "/my/invoices" && !/^\/my\/invoices\/page\/\d+$/.test(path)};
    }
    if (path.startsWith("/my/rfq")) {
        return {list: "/my/rfq", label: "Solicitudes de cotización", detail: path !== "/my/rfq"};
    }
    if (path.startsWith("/my/proveedor")) {
        const tab = query.get("tab") || "profile";
        const label = profileTabs[tab] || "Mi cuenta";
        return {list: `/my/proveedor?tab=${encodeURIComponent(tab)}`, label,
            detail: path !== "/my/proveedor"};
    }
    return null;
}

function cunV83RenderPortalPath(host) {
    if (!host || host.querySelector(":scope > .cun-v83-breadcrumbbar")) return;
    const info = cunV83PageContext();
    if (!info) return;
    const bar = document.createElement("nav");
    bar.className = "cun-v83-breadcrumbbar";
    bar.setAttribute("aria-label", "Ruta de navegación");
    const list = document.createElement("ol");
    list.className = "cun-v83-breadcrumbs";
    const home = document.createElement("li");
    const homeLink = document.createElement("a");
    homeLink.href = "/my/home";
    homeLink.textContent = "Inicio";
    home.appendChild(homeLink);
    list.appendChild(home);
    const current = document.createElement("li");
    if (info.detail) {
        const link = document.createElement("a");
        link.href = info.list;
        link.textContent = info.label;
        current.appendChild(link);
    } else {
        current.textContent = info.label;
        current.setAttribute("aria-current", "page");
    }
    list.appendChild(current);
    if (info.detail) {
        const last = document.createElement("li");
        // Usar el identificador visible si existe; nunca interpretar HTML del proveedor.
        const oldTrail = host.querySelector(".o_portal_submenu .breadcrumb-item:last-child");
        const heading = host.querySelector("h1, h2");
        const visible = (oldTrail?.textContent || heading?.textContent || "Detalle").trim();
        last.textContent = visible.length > 70 ? `${visible.slice(0, 67)}…` : visible;
        last.setAttribute("aria-current", "page");
        list.appendChild(last);
    }
    bar.appendChild(list);
    if (info.detail) {
        const back = document.createElement("a");
        back.className = "cun-v83-back";
        back.href = info.list;
        const icon = document.createElement("i");
        icon.className = "fa fa-arrow-left";
        icon.setAttribute("aria-hidden", "true");
        back.append(icon, document.createTextNode(" Volver al listado"));
        bar.appendChild(back);
    }
    // Odoo 19 sitúa el breadcrumb nativo ANTES de .o_portal_wrap,
    // fuera del host donde se monta el menú lateral CUN.
    // Conservar su paginador (si existe), pero no mostrar dos rutas.
    for (const nativeHeader of document.querySelectorAll(".o_portal.container")) {
        if (!nativeHeader.querySelector("ol.o_portal_submenu")) continue;
        if (nativeHeader.closest(".o_portal_wrap")) continue;
        // Solo se ejecuta tras validar /my/cun/navigation/context.
        const pager = nativeHeader.querySelector(".record_pager");
        if (pager) {
            pager.classList.add("cun-v84-record-pager");
            bar.appendChild(pager);
        }
        nativeHeader.classList.add("cun-v84-native-breadcrumb-hidden");
    }
    // Compatibilidad con temas que ubican la ruta dentro del host.
    for (const trail of host.querySelectorAll(".o_portal_submenu")) {
        if (!trail.closest(".cun-v83-breadcrumbbar")) {
            const parent = trail.closest("nav");
            if (parent && host.contains(parent)) parent.classList.add("cun-v83-native-breadcrumb-hidden");
            else trail.classList.add("cun-v83-native-breadcrumb-hidden");
        }
    }
    host.prepend(bar);
}

function cunV83RenderProviderProfilePath() {
    // No duplicar la navegación del formulario; solo ubicación homogénea.
    const page = document.querySelector(".cun-provider-profile-v168");
    if (page) cunV83RenderPortalPath(page);
}

function cunV83PdfIsView(link) {
    if (!link || link.hasAttribute("download")) return false;
    if (link.closest(".o_cun_structured_proposal")) return false; // visor propio
    let url;
    try { url = new URL(link.href, window.location.href); } catch { return false; }
    if (url.origin !== window.location.origin) return false;
    const path = url.pathname;
    if (url.searchParams.get("download") === "1" ||
        url.searchParams.get("download") === "true" ||
        url.searchParams.get("download") === "True") return false;
    if (url.searchParams.get("report_type") === "pdf") return true;
    if (/\.pdf$/i.test(path) || /\/(?:pdf|pdf-proveedor)$/.test(path)) return true;
    if (/^\/my\/proveedor\/documento\/\d+$/.test(path)) return true;
    if (/\/my\/proveedor\/cambios\/\d+\/documento\/\d+\/ver$/.test(path)) return true;
    return link.dataset.cunPortalPdf === "1";
}

function cunV83InitPortalPdfModal() {
    if (document.documentElement.dataset.cunV83PdfBound === "1") return;
    document.documentElement.dataset.cunV83PdfBound = "1";
    let dialog = null;
    let frame = null;
    let heading = null;
    let downloadLink = null;
    const dismiss = () => {
        if (dialog?.open) dialog.close();
        if (frame) frame.src = "about:blank";
    };
    function ensure() {
        if (dialog) return;
        dialog = document.createElement("dialog");
        dialog.className = "cun-v83-pdf-dialog";
        dialog.setAttribute("aria-label", "Visor de documentos PDF CUN");
        const panel = document.createElement("section");
        panel.className = "cun-v83-pdf-panel";
        const header = document.createElement("header");
        header.className = "cun-v83-pdf-head";
        heading = document.createElement("h2");
        heading.textContent = "Documento PDF";
        const actions = document.createElement("div");
        downloadLink = document.createElement("a");
        downloadLink.className = "cun-v83-pdf-download";
        downloadLink.textContent = "Descargar";
        downloadLink.setAttribute("target", "_self");
        const close = document.createElement("button");
        close.type = "button";
        close.className = "cun-v83-pdf-close";
        close.setAttribute("aria-label", "Cerrar visor");
        close.textContent = "×";
        close.addEventListener("click", dismiss);
        actions.append(downloadLink, close);
        header.append(heading, actions);
        frame = document.createElement("iframe");
        frame.className = "cun-v83-pdf-frame";
        frame.title = "Documento PDF";
        panel.append(header, frame);
        dialog.appendChild(panel);
        document.body.appendChild(dialog);
        dialog.addEventListener("close", () => { frame.src = "about:blank"; });
        dialog.addEventListener("click", (event) => {
            if (event.target === dialog) dismiss();
        });
    }
    document.addEventListener("click", (event) => {
        if (event.defaultPrevented || event.button !== 0 || event.ctrlKey ||
            event.metaKey || event.shiftKey || event.altKey) return;
        const link = event.target.closest?.("a[href]");
        if (!cunV83PdfIsView(link)) return;
        // Solo se interceptan PDFs dentro de una sesión de proveedor CUN.
        if (!document.querySelector(".cun-v168-sidebar, .cun-provider-profile-v158, .cun-provider-change-single")) return;
        event.preventDefault();
        ensure();
        const url = new URL(link.href, window.location.href);
        heading.textContent = link.dataset.pdfTitle ||
            link.textContent.trim() || "Documento PDF";
        frame.src = url.href;
        const download = new URL(url.href);
        // La ruta nativa de Odoo utiliza report_type=pdf y download=true.
        download.searchParams.set("download", "1");
        downloadLink.href = download.href;
        if (typeof dialog.showModal === "function") dialog.showModal();
        else dialog.setAttribute("open", "open");
    }, true);
}


function initProviderCityFilter() {
    const stateSelect = document.querySelector("[data-cun-state-select='1']");
    const citySelect = document.querySelector("[data-cun-city-select='1']");
    if (!stateSelect || !citySelect) {
        return;
    }

    const options = Array.from(citySelect.options);
    const emptyOption = options[0];

    function filterCities() {
        const stateId = stateSelect.value;
        const selectedCity = citySelect.value;
        for (const option of options.slice(1)) {
            const belongsToState = stateId && option.dataset.stateId === stateId;
            option.hidden = !belongsToState;
            option.disabled = !belongsToState;
        }
        const currentOption = citySelect.selectedOptions[0];
        if (currentOption && currentOption !== emptyOption && currentOption.disabled) {
            citySelect.value = "";
        } else if (selectedCity) {
            citySelect.value = selectedCity;
        }
    }

    stateSelect.addEventListener("change", filterCities);
    filterCities();
}

function initProviderFinalization() {
    const terms = document.querySelector("[data-cun-final-terms='1']");
    const submit = document.querySelector("[data-cun-final-submit='1']");
    if (!terms || !submit) {
        return;
    }

    const update = () => {
        submit.disabled = !terms.checked;
    };
    terms.addEventListener("change", update);
    update();
}

function initProviderModalClose() {
    for (const button of document.querySelectorAll("[data-cun-modal-close='1']")) {
        button.addEventListener("click", () => {
            const backdrop = button.closest("[data-cun-modal]");
            if (backdrop) {
                backdrop.hidden = true;
            }
        });
    }
}


function initProviderInstantUploads() {
    const bankDate = document.querySelector("[data-cun-bank-date='1']");
    const bankHiddenDate = document.querySelector("[data-cun-bank-date-hidden='1']");
    const bankFile = document.querySelector("[data-cun-bank-file='1']");

    const syncBankDate = () => {
        if (bankDate && bankHiddenDate) {
            bankHiddenDate.value = bankDate.value || "";
        }
    };

    if (bankDate) {
        bankDate.addEventListener("change", () => {
            syncBankDate();
            if (bankFile && bankFile.files && bankFile.files.length) {
                bankFile.form.requestSubmit();
            }
        });
    }

    for (const input of document.querySelectorAll("[data-cun-auto-upload='1']")) {
        input.addEventListener("change", () => {
            if (!input.files || !input.files.length) {
                return;
            }

            if (input.dataset.cunBankFile === "1") {
                syncBankDate();
                if (!bankDate || !bankDate.value) {
                    if (bankDate) {
                        bankDate.focus();
                        bankDate.reportValidity();
                    }
                    return;
                }
            }

            input.form.requestSubmit();
        });
    }
}


function initCunPortalAccountCityFilter() {
    const stateSelect = document.querySelector("[data-cun-portal-state-select='1']");
    const citySelect = document.querySelector("[data-cun-portal-city-select='1']");
    const standardCityInput = document.querySelector(
        ".cun-provider-account-form input[name='city']"
    );
    if (!stateSelect || !citySelect) {
        return;
    }

    const options = Array.from(citySelect.options);
    const emptyOption = options[0];

    function syncStandardCityInput() {
        if (!standardCityInput) {
            return;
        }
        const selected = citySelect.selectedOptions[0];
        standardCityInput.value =
            selected && selected !== emptyOption && !selected.disabled
                ? selected.textContent.trim()
                : "";
        standardCityInput.dispatchEvent(new Event("input", { bubbles: true }));
        standardCityInput.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function filterCities() {
        const stateId = stateSelect.value;

        for (const option of options.slice(1)) {
            const visible = Boolean(stateId) && option.dataset.stateId === stateId;
            option.hidden = !visible;
            option.disabled = !visible;
        }

        const selected = citySelect.selectedOptions[0];
        if (selected && selected !== emptyOption && selected.disabled) {
            citySelect.value = "";
        }
        syncStandardCityInput();
    }

    stateSelect.addEventListener("change", filterCities);
    citySelect.addEventListener("change", syncStandardCityInput);

    const saveButton = document.querySelector(
        ".cun-provider-account-form #save_address"
    );
    if (saveButton) {
        // Ensure Odoo's standard required city field is populated immediately
        // before portal.customer_address runs reportValidity().
        saveButton.addEventListener("click", syncStandardCityInput, {
            capture: true,
        });
    }

    filterCities();
}


function initCunProviderChangeDocumentUploads() {
    const bankDate = document.querySelector("[data-cun-change-bank-date='1']");

    for (const input of document.querySelectorAll("[data-cun-change-auto-upload='1']")) {
        input.addEventListener("change", () => {
            if (!input.files || !input.files.length) {
                return;
            }

            if (input.dataset.cunChangeBankFile === "1") {
                if (!bankDate || !bankDate.value) {
                    if (bankDate) {
                        bankDate.focus();
                        bankDate.reportValidity();
                    }
                    input.value = "";
                    return;
                }
            }

            input.form.requestSubmit();
        });
    }
}


function initCunProviderChangeBlockDetection() {
    const form = document.querySelector(".cun-provider-change-form");
    if (!form) {
        return;
    }

    const map = [
        {
            toggle: "change_categories",
            fields: ["input[name='category_ids']"],
        },
        {
            toggle: "change_tax",
            fields: [
                "select[name='proposed_major_contributor']",
                "select[name='proposed_self_retainer']",
                "select[name='proposed_tax_company_type']",
                "select[name='proposed_vat_regime']",
            ],
        },
        {
            toggle: "change_bank",
            fields: [
                "select[name='proposed_bank_id']",
                "input[name='proposed_bank_account_number']",
                "select[name='proposed_bank_account_type']",
                "input[name='proposed_bank_account_name']",
            ],
        },
    ];

    for (const item of map) {
        const toggle = form.querySelector(`input[name='${item.toggle}']`);
        if (!toggle) {
            continue;
        }
        for (const selector of item.fields) {
            for (const field of form.querySelectorAll(selector)) {
                field.addEventListener("change", () => {
                    toggle.checked = true;
                });
                field.addEventListener("input", () => {
                    toggle.checked = true;
                });
            }
        }
    }
}


function normalizeCunSearchText(value) {
    return (value || "")
        .toLocaleLowerCase("es")
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .replace(/\s+/g, " ")
        .trim();
}

function initCunProviderSidebarSearch() {
    const input = document.querySelector("[data-cun-provider-section-search='1']");
    const nav = document.querySelector("[data-cun-provider-section-nav='1']");
    if (!input || !nav) {
        return;
    }

    document.documentElement.classList.add(
        "cun-provider-portal-compact-header"
    );

    const items = Array.from(
        nav.querySelectorAll("[data-cun-provider-section-item='1']")
    );
    const empty = nav.querySelector("[data-cun-provider-section-empty='1']");

    const refresh = () => {
        const query = normalizeCunSearchText(input.value);
        let visibleSecondary = 0;

        for (const item of items) {
            const always = item.dataset.cunProviderSectionAlways === "1";
            const haystack = normalizeCunSearchText(item.textContent);
            const visible = always || !query || haystack.includes(query);
            item.hidden = !visible;
            if (visible && !always) {
                visibleSecondary += 1;
            }
        }

        if (empty) {
            empty.hidden = !query || visibleSecondary > 0;
        }
    };

    input.addEventListener("input", refresh);
    input.addEventListener("search", refresh);
    refresh();
}

function findCunPortalCard(anchor, root) {
    if (!anchor || !root) {
        return null;
    }

    const known = anchor.closest(
        ".o_portal_docs_entry, .col-12, .col-sm-6, .col-md-6, .col-lg-6, .col-xl-4"
    );
    if (known && root.contains(known)) {
        return known;
    }

    let node = anchor;
    while (node && node.parentElement && node.parentElement !== root) {
        if (
            node.parentElement.classList.contains("row") &&
            root.contains(node.parentElement)
        ) {
            return node;
        }
        node = node.parentElement;
    }
    return anchor;
}

function cunPortalCardGroup(text) {
    const value = normalizeCunSearchText(text);

    if (
        value.includes("perfil de proveedor") ||
        value.includes("cotizaciones cun") ||
        value.includes("actas cun") ||
        value.includes("nuestras ordenes")
    ) {
        return "operation";
    }

    if (
        value.includes("factura") ||
        value.includes("invoice") ||
        value.includes("bill")
    ) {
        return "billing";
    }

    if (
        value.includes("direccion") ||
        value.includes("conexion") ||
        value.includes("seguridad") ||
        value.includes("address") ||
        value.includes("security")
    ) {
        return "account";
    }

    return "other";
}

function cunPortalCardPriority(text) {
    const value = normalizeCunSearchText(text);
    const priorities = [
        ["perfil de proveedor", 10],
        ["cotizaciones cun", 20],
        ["actas cun", 30],
        ["nuestras ordenes", 40],
        ["sus facturas", 10],
        ["nuestras facturas", 20],
        ["direcciones", 10],
        ["conexion", 20],
        ["sus ordenes", 10],
    ];
    for (const [needle, priority] of priorities) {
        if (value.includes(needle)) {
            return priority;
        }
    }
    return 500;
}

function initCunProviderPortalMenuUX() {
    if (document.querySelector("[data-cun-provider-home-v168='1']")) {
        return;
    }
    const customRoot = document.querySelector("[data-cun-provider-home-menu='1']");
    if (!customRoot) {
        return;
    }

    document.documentElement.classList.add(
        "cun-provider-portal-compact-header"
    );

    const standardRoot = document.querySelector(".o_portal_docs");
    if (!standardRoot || customRoot.contains(standardRoot)) {
        return;
    }

    const groupBodies = {};
    for (const body of customRoot.querySelectorAll("[data-cun-home-group-body]")) {
        groupBodies[body.dataset.cunHomeGroupBody] = body;
    }

    const panels = {};
    for (const panel of customRoot.querySelectorAll("[data-cun-home-panel]")) {
        panels[panel.dataset.cunHomePanel] = panel;
    }

    const tabButtons = Array.from(
        customRoot.querySelectorAll("[data-cun-home-tab]")
    );
    const search = customRoot.querySelector("[data-cun-portal-menu-search='1']");
    const searchResults = customRoot.querySelector(
        "[data-cun-home-search-results='1']"
    );
    const emptyState = customRoot.querySelector(
        "[data-cun-portal-menu-empty='1']"
    );

    const cards = [];
    const seen = new Set();

    for (const anchor of standardRoot.querySelectorAll("a[href]")) {
        const card = findCunPortalCard(anchor, standardRoot);
        if (!card || seen.has(card)) {
            continue;
        }

        const text = (card.textContent || anchor.textContent || "").trim();
        if (!text) {
            continue;
        }

        if (!card.matches(".o_portal_docs_entry, [class*='col-']")) {
            continue;
        }

        seen.add(card);
        cards.push({
            card,
            text,
            href: anchor.getAttribute("href") || "",
            searchText: normalizeCunSearchText(text),
            group: cunPortalCardGroup(text),
            priority: cunPortalCardPriority(text),
        });
    }

    if (!cards.length) {
        return;
    }

    cards.sort((a, b) => {
        if (a.group === b.group) {
            return a.priority - b.priority;
        }
        return 0;
    });

    const menuSnapshot = cards
        .filter((item) => item.href)
        .map((item) => ({
            label: item.text.replace(/\s+/g, " ").trim(),
            href: item.href,
            group: item.group,
            priority: item.priority,
        }));

    try {
        window.localStorage.setItem(
            "cunProviderPortalMenuV159",
            JSON.stringify(menuSnapshot)
        );
        window.localStorage.setItem(
            "cunProviderPortalEnabledV159",
            "1"
        );
    } catch {
        // localStorage puede estar deshabilitado; el Portal continúa normal.
    }

    const placeInGroups = () => {
        for (const item of cards) {
            const target = groupBodies[item.group] || groupBodies.other;
            if (!target) {
                continue;
            }
            item.card.dataset.cunPortalMenuCard = "1";
            item.card.dataset.cunPortalSearch = item.searchText;
            item.card.dataset.cunPortalMenuGroup = item.group;
            item.card.hidden = false;

            for (const link of item.card.querySelectorAll("a[href]")) {
                if (link.dataset.cunPortalGroupBound === "1") {
                    continue;
                }
                link.dataset.cunPortalGroupBound = "1";
                link.addEventListener("click", () => {
                    try {
                        window.localStorage.setItem(
                            "cunProviderPortalActiveGroupV159",
                            item.group
                        );
                    } catch {
                        // No-op.
                    }
                });
            }

            target.appendChild(item.card);
        }
    };

    placeInGroups();

    const requestedGroup = new URLSearchParams(
        window.location.search
    ).get("cun_tab");
    let activeGroup = panels[requestedGroup]
        ? requestedGroup
        : "operation";

    const setActiveGroup = (group) => {
        activeGroup = panels[group] ? group : "operation";

        for (const [key, panel] of Object.entries(panels)) {
            panel.hidden = key !== activeGroup;
        }

        for (const button of tabButtons) {
            button.classList.toggle(
                "active",
                button.dataset.cunHomeTab === activeGroup
            );
        }

        if (emptyState) {
            emptyState.hidden = true;
        }
    };

    const clearSearchMode = () => {
        placeInGroups();
        setActiveGroup(activeGroup === "search" ? "operation" : activeGroup);
    };

    for (const button of tabButtons) {
        button.addEventListener("click", () => {
            if (search) {
                search.value = "";
            }
            placeInGroups();
            setActiveGroup(button.dataset.cunHomeTab);
        });
    }

    const refreshSearch = () => {
        const query = normalizeCunSearchText(search ? search.value : "");
        if (!query) {
            clearSearchMode();
            return;
        }

        if (!searchResults || !panels.search) {
            return;
        }

        let matches = 0;
        for (const item of cards) {
            const visible = item.searchText.includes(query);
            item.card.hidden = !visible;
            if (visible) {
                searchResults.appendChild(item.card);
                matches += 1;
            }
        }

        for (const panel of Object.values(panels)) {
            panel.hidden = panel !== panels.search;
        }
        for (const button of tabButtons) {
            button.classList.remove("active");
        }

        if (emptyState) {
            emptyState.hidden = matches !== 0;
        }
        panels.search.hidden = matches === 0;
    };

    if (search) {
        search.addEventListener("input", refreshSearch);
        search.addEventListener("search", refreshSearch);
    }

    // Hide category tabs that do not have any cards.
    for (const button of tabButtons) {
        const group = button.dataset.cunHomeTab;
        const body = groupBodies[group];
        if (!body || !body.children.length) {
            button.hidden = true;
        }
    }

    setActiveGroup(activeGroup);
    standardRoot.hidden = true;
    customRoot.hidden = false;
}


function cunProviderPortalStoredMenu() {
    const fallback = [
        {
            label: "Perfil de proveedor CUN",
            href: "/my/proveedor",
            group: "operation",
            priority: 10,
        },
        {
            label: "Cotizaciones CUN",
            href: "/my/cotizaciones",
            group: "operation",
            priority: 20,
        },
        {
            label: "Actas CUN",
            href: "/my/proveedor?tab=acts",
            group: "operation",
            priority: 30,
        },
    ];

    try {
        const raw = window.localStorage.getItem("cunProviderPortalMenuV159");
        const parsed = JSON.parse(raw || "[]");
        if (Array.isArray(parsed) && parsed.length) {
            const seen = new Set();
            return [...parsed, ...fallback].filter((item) => {
                const key = `${item.group}|${item.label}|${item.href}`;
                if (!item.href || seen.has(key)) {
                    return false;
                }
                seen.add(key);
                return true;
            });
        }
    } catch {
        // Fall back to the known CUN links.
    }
    return fallback;
}

function cunProviderPortalRouteGroup(pathname, menu) {
    const normalizedPath = (pathname || "").replace(/\/+$/, "") || "/";

    if (
        normalizedPath.startsWith("/my/invoices") ||
        normalizedPath.startsWith("/my/bills")
    ) {
        return "billing";
    }

    if (
        normalizedPath.startsWith("/my/purchase") ||
        normalizedPath.startsWith("/my/cotizaciones")
    ) {
        return "operation";
    }

    if (
        normalizedPath.startsWith("/my/account") ||
        normalizedPath.startsWith("/my/addresses") ||
        normalizedPath.startsWith("/my/security")
    ) {
        return "account";
    }

    if (normalizedPath.startsWith("/my/orders")) {
        return "other";
    }

    const matches = [];
    for (const item of menu) {
        try {
            const target = new URL(item.href, window.location.origin);
            const targetPath = target.pathname.replace(/\/+$/, "") || "/";
            if (
                targetPath !== "/my" &&
                normalizedPath.startsWith(targetPath)
            ) {
                matches.push({
                    group: item.group,
                    length: targetPath.length,
                });
            }
        } catch {
            // Ignore malformed links from third-party cards.
        }
    }

    if (matches.length) {
        matches.sort((a, b) => b.length - a.length);
        return matches[0].group || "operation";
    }

    try {
        return (
            window.localStorage.getItem(
                "cunProviderPortalActiveGroupV159"
            ) || "operation"
        );
    } catch {
        return "operation";
    }
}

function cunProviderPortalCurrentLink(href) {
    if (!href) {
        return false;
    }

    try {
        const target = new URL(href, window.location.origin);
        const currentPath = window.location.pathname.replace(/\/+$/, "") || "/";
        const targetPath = target.pathname.replace(/\/+$/, "") || "/";

        if (currentPath === targetPath) {
            return true;
        }

        if (
            targetPath !== "/my" &&
            currentPath.startsWith(`${targetPath}/`)
        ) {
            return true;
        }
    } catch {
        return false;
    }
    return false;
}

function cunV168CanonicalRoutes(menu) {
    const normalized = (menu || []).map((item) => ({
        ...item,
        normalizedLabel: normalizeCunSearchText(item.label || ""),
    }));

    const find = (...needles) => {
        for (const needle of needles) {
            const target = normalizeCunSearchText(needle);
            const hit = normalized.find((item) =>
                item.normalizedLabel.includes(target)
            );
            if (hit && hit.href) {
                return hit.href;
            }
        }
        return "";
    };

    const routes = {
        sus_ordenes: find("sus ordenes", "your orders") || "/my/orders",
        nuestras_ordenes:
            find("nuestras ordenes", "purchase orders", "our orders") ||
            "/my/purchase",
        sus_facturas:
            find("sus facturas", "your invoices") ||
            "/my/invoices?filterby=invoices",
        nuestras_facturas:
            find("nuestras facturas", "bills", "our invoices") ||
            "/my/invoices?filterby=bills",
    };
    routes.facturacion = routes.nuestras_facturas || routes.sus_facturas;
    return routes;
}

function cunV168BindRoutes(root, menu = cunProviderPortalStoredMenu()) {
    if (!root) {
        return;
    }
    const routes = cunV168CanonicalRoutes(menu);
    for (const link of root.querySelectorAll("[data-cun-v168-route-key]")) {
        const key = link.dataset.cunV168RouteKey;
        if (routes[key]) {
            link.setAttribute("href", routes[key]);
        }
    }
}

function cunV168MarkActiveLinks(root) {
    if (!root) {
        return;
    }

    const current = new URL(window.location.href);
    const currentPath = current.pathname.replace(/\/+$/, "") || "/";

    for (const link of root.querySelectorAll(
        "a.cun-v168-nav-link[href]"
    )) {
        let target;
        try {
            target = new URL(link.href, window.location.origin);
        } catch {
            continue;
        }

        const targetPath = target.pathname.replace(/\/+$/, "") || "/";
        const samePath = currentPath === targetPath;

        let queryMatches = true;
        for (const [key, value] of target.searchParams.entries()) {
            if (current.searchParams.get(key) !== value) {
                queryMatches = false;
                break;
            }
        }

        const targetHasQuery = [...target.searchParams.keys()].length > 0;
        const exact = samePath && (!targetHasQuery || queryMatches);

        let nested = false;
        if (targetPath !== "/my" && currentPath.startsWith(`${targetPath}/`)) {
            if (target.searchParams.has("filterby")) {
                try {
                    nested =
                        window.localStorage.getItem(
                            "cunProviderPortalActiveRouteV171"
                        ) === link.dataset.cunV168RouteKey;
                } catch {
                    nested = false;
                }
            } else {
                nested = true;
            }
        }

        if (exact || nested) {
            link.classList.add("active");
            const group = link.closest(".cun-v168-nav-group");
            if (group) {
                group.classList.add("active");
            }
        }

        if (
            link.dataset.cunV168RouteKey &&
            link.dataset.cunV171RouteBound !== "1"
        ) {
            link.dataset.cunV171RouteBound = "1";
            link.addEventListener("click", () => {
                try {
                    window.localStorage.setItem(
                        "cunProviderPortalActiveRouteV171",
                        link.dataset.cunV168RouteKey
                    );
                } catch {
                    // Sin impacto funcional si localStorage está deshabilitado.
                }
            });
        }
    }
}

function cunV168InitGroupToggles(root) {
    if (!root) {
        return;
    }
    for (const button of root.querySelectorAll("[data-cun-v168-group-toggle='1']")) {
        if (button.dataset.cunV168Bound === "1") {
            continue;
        }
        button.dataset.cunV168Bound = "1";
        button.addEventListener("click", () => {
            const group = button.closest(".cun-v168-nav-group");
            if (!group) {
                return;
            }
            group.classList.toggle("collapsed");
            button.setAttribute(
                "aria-expanded",
                group.classList.contains("collapsed") ? "false" : "true"
            );
        });
    }
}

function cunV168CollectPortalMenu(standardRoot) {
    const cards = [];
    const seen = new Set();
    if (!standardRoot) {
        return cards;
    }

    for (const anchor of standardRoot.querySelectorAll("a[href]")) {
        const card = findCunPortalCard(anchor, standardRoot);
        if (!card || seen.has(card)) {
            continue;
        }
        const text = (card.textContent || anchor.textContent || "")
            .replace(/\s+/g, " ")
            .trim();
        if (!text) {
            continue;
        }
        seen.add(card);
        cards.push({
            label: text,
            href: anchor.getAttribute("href") || "",
            group: cunPortalCardGroup(text),
            priority: cunPortalCardPriority(text),
        });
    }
    return cards;
}

function initCunProviderPortalV168() {
    const root = document.querySelector("[data-cun-provider-home-v168='1']");
    if (!root) {
        // Profile pages render their v168 sidebar directly.
        const profileRoot = document.querySelector(
            "[data-cun-provider-profile-v168='1']"
        );
        if (profileRoot) {
            document.documentElement.classList.add(
                "cun-provider-portal-compact-header",
                "cun-provider-v168-active"
            );
            cunV168BindRoutes(profileRoot);
            cunV168InitGroupToggles(profileRoot);
            cunV168MarkActiveLinks(profileRoot);
        }
        return;
    }

    document.documentElement.classList.add(
        "cun-provider-portal-compact-header",
        "cun-provider-v168-active"
    );

    const standardRoot = document.querySelector(".o_portal_docs");
    const menu = cunV168CollectPortalMenu(standardRoot);
    if (menu.length) {
        try {
            window.localStorage.setItem(
                "cunProviderPortalMenuV159",
                JSON.stringify(menu)
            );
            window.localStorage.setItem("cunProviderPortalEnabledV159", "1");
        } catch {
            // El Portal debe seguir funcionando aunque localStorage esté bloqueado.
        }
    }

    cunV168BindRoutes(root, menu.length ? menu : cunProviderPortalStoredMenu());
    cunV168InitGroupToggles(root);
    cunV168MarkActiveLinks(root);

    // Las vistas anteriores quedan en DOM solo para que Odoo conserve sus
    // rutas/permisos y podamos resolver las URLs estándar. Visualmente v168 es
    // la única experiencia mostrada.
    for (const old of document.querySelectorAll(
        ".cun-provider-home-summary, [data-cun-provider-home-menu='1']"
    )) {
        old.hidden = true;
    }
    if (standardRoot) {
        standardRoot.hidden = true;
    }
}

function cunProviderBuildPersistentSidebar(layout, menu, initialGroup) {
    const sidebar = document.createElement("aside");
    sidebar.className = "cun-v168-sidebar";
    sidebar.dataset.cunV168Sidebar = "1";
    sidebar.innerHTML = `
        <a href="/my/home" class="cun-v168-home-link">
            <i class="fa fa-home"></i><span>Inicio</span>
        </a>
        <section class="cun-v168-nav-group">
            <button type="button" class="cun-v168-nav-group-title"
                    data-cun-v168-group-toggle="1" aria-expanded="true">
                <span class="cun-v168-nav-group-label">
                    <i class="fa fa-user"></i><strong>Mi cuenta</strong>
                </span>
                <i class="fa fa-angle-up cun-v168-chevron"></i>
            </button>
            <nav class="cun-v168-nav-submenu">
                <a href="/my/proveedor?tab=profile" class="cun-v168-nav-link"><i class="fa fa-id-card-o"></i><span>Datos básicos</span></a>
                <a href="/my/proveedor?tab=categories" class="cun-v168-nav-link"><i class="fa fa-tags"></i><span>Categorías</span></a>
                <a href="/my/proveedor?tab=tax" class="cun-v168-nav-link"><i class="fa fa-file-text-o"></i><span>Información tributaria</span></a>
                <a href="/my/proveedor?tab=bank" class="cun-v168-nav-link"><i class="fa fa-bank"></i><span>Información bancaria</span></a>
                <a href="/my/proveedor?tab=documents" class="cun-v168-nav-link"><i class="fa fa-folder-o"></i><span>Documentos</span></a>
                <a href="/my/proveedor?tab=acts" class="cun-v168-nav-link"><i class="fa fa-file-text"></i><span>Actas</span></a>
                <a href="/my/proveedor?tab=changes" class="cun-v168-nav-link"><i class="fa fa-edit"></i><span>Solicitudes de cambio</span></a>
            </nav>
        </section>
        <section class="cun-v168-nav-group">
            <button type="button" class="cun-v168-nav-group-title"
                    data-cun-v168-group-toggle="1" aria-expanded="true">
                <span class="cun-v168-nav-group-label">
                    <i class="fa fa-list-alt"></i><strong>Cotizaciones</strong>
                </span>
                <i class="fa fa-angle-up cun-v168-chevron"></i>
            </button>
            <nav class="cun-v168-nav-submenu">
                <a href="/my/cotizaciones"
                   class="cun-v168-nav-link cun-v172-quotes-link"
                   data-cun-v168-route-key="cotizaciones_cun">
                    <i class="fa fa-file-text-o"></i>
                    <span>Cotizaciones CUN</span>
                </a>
            </nav>
        </section>
        <section class="cun-v168-nav-group">
            <button type="button" class="cun-v168-nav-group-title"
                    data-cun-v168-group-toggle="1" aria-expanded="true">
                <span class="cun-v168-nav-group-label">
                    <i class="fa fa-file-text-o"></i><strong>Facturación</strong>
                </span>
                <i class="fa fa-angle-up cun-v168-chevron"></i>
            </button>
            <nav class="cun-v168-nav-submenu">
                <a href="/my/orders" class="cun-v168-nav-link" data-cun-v168-route-key="sus_ordenes"><i class="fa fa-file-text-o"></i><span>Sus órdenes</span></a>
                <a href="/my/purchase" class="cun-v168-nav-link" data-cun-v168-route-key="nuestras_ordenes"><i class="fa fa-qrcode"></i><span>Nuestras órdenes</span></a>
                <a href="/my/invoices?filterby=invoices" class="cun-v168-nav-link" data-cun-v168-route-key="sus_facturas"><i class="fa fa-file-text-o"></i><span>Sus facturas</span></a>
                <a href="/my/invoices?filterby=bills" class="cun-v168-nav-link" data-cun-v168-route-key="nuestras_facturas"><i class="fa fa-file-o"></i><span>Nuestras facturas</span></a>
            </nav>
        </section>
    `;
    layout.prepend(sidebar);
    layout.classList.add("cun-v168-internal-layout");

    cunV168BindRoutes(sidebar, menu);
    cunV168InitGroupToggles(sidebar);
    cunV168MarkActiveLinks(sidebar);
}

async function initCunProviderPersistentPortalShell() {
    const pathname = window.location.pathname.replace(/\/+$/, "") || "/";

    if (!pathname.startsWith("/my")) {
        return;
    }

    // Home already has its own tabs. Provider profile has its own dedicated
    // sidebar and must never be wrapped by the global shell.
    if (
        pathname === "/my" ||
        pathname === "/my/home" ||
        pathname.startsWith("/my/proveedor")
    ) {
        return;
    }

    let enabled = false;
    try {
        const response = await window.fetch(
            "/my/cun/navigation/context",
            {
                method: "GET",
                credentials: "same-origin",
                headers: {
                    "X-Requested-With": "XMLHttpRequest",
                },
            }
        );
        if (response.ok) {
            const payload = await response.json();
            enabled = Boolean(payload && payload.enabled);
        }
    } catch {
        return;
    }

    if (!enabled) {
        return;
    }

    document.documentElement.classList.add(
        "cun-provider-portal-compact-header"
    );

    const portalWrap = document.querySelector(".o_portal_wrap");
    if (!portalWrap) {
        return;
    }

    let host = null;
    for (const child of portalWrap.children) {
        if (
            child.classList &&
            child.classList.contains("container")
        ) {
            host = child;
            break;
        }
    }
    host = host || portalWrap;

    if (
        host.querySelector(
            ":scope > .cun-provider-global-layout"
        )
    ) {
        return;
    }

    const existingNodes = Array.from(host.childNodes);
    if (!existingNodes.length) {
        return;
    }

    const layout = document.createElement("div");
    layout.className = "cun-provider-global-layout";

    const content = document.createElement("main");
    content.className = "cun-provider-global-content";

    for (const node of existingNodes) {
        content.appendChild(node);
    }

    layout.appendChild(content);
    host.appendChild(layout);

    const menu = cunProviderPortalStoredMenu();
    const group = cunProviderPortalRouteGroup(pathname, menu);
    cunProviderBuildPersistentSidebar(layout, menu, group);

    document.documentElement.classList.add(
        "cun-provider-global-shell-active",
        "cun-provider-v168-active"
    );
    cunV83RenderPortalPath(content);
}



function initCunProviderInvoiceListV171() {
    const pathname = window.location.pathname.replace(/\/+$/, "") || "/";
    if (pathname !== "/my/invoices") {
        return;
    }

    // v186: la estructura de columnas la define QWeb.
    // JavaScript no inserta, mueve ni renombra celdas.
    const head = document.querySelector(".cun-v186-invoice-head");
    const table = head?.closest("table");
    if (table) {
        table.classList.add("cun-v186-invoice-table");
    }
}



function initCunProviderFieldFeedback(form) {
    // Se comparte con los campos bancarios; únicamente los de texto marcados
    // data-cun-validate-field usan las reglas ampliadas del Portal CUN.
    const fields = [...form.querySelectorAll("input[data-cun-validate-field='1']")];
    const limits = {provider_name:160,email:254,phone:20,street:160,street2:100,zip:10,
        bank_account_number:30,bank_account_name:160};
    function errorFor(input) {
        const val = input.value.trim();
        const name = input.name;
        const max = limits[name];
        if (max && input.value.length > max)
            return `Has escrito ${input.value.length} caracteres. El máximo permitido es ${max}; elimina ${input.value.length - max}.`;
        if (input.required && !val) return "Este campo es obligatorio.";
        if (!val) return "";
        if (name === "provider_name" && val.length < 2)
            return "Nombre / razón social: mínimo 2 caracteres.";
        if (["provider_name", "bank_account_name"].includes(name) &&
            !/^[\p{L}\p{N} .,&'()\/#°+\-]+$/u.test(val))
            return "Verifica el nombre: usa letras, tildes y puntuación comercial.";
        if (name === "provider_name") {
            if (!/\p{L}/u.test(val))
                return "Nombre / razón social: incluye al menos una letra.";
            if (/(.)\1{5,}/iu.test(val) || /([.,&'()\/#°+\-])\1{2,}/u.test(val))
                return "Nombre / razón social: contiene caracteres repetidos de forma inusual.";
        }
        if (name === "email") {
            const parts = val.split("@");
            if (parts.length !== 2)
                return "Correo no válido. Usa el formato usuario@empresa.com.";
            const [local, domain] = parts;
            if (local.length < 1 || local.length > 64 ||
                !/^[A-Za-z0-9._%+\-]+$/.test(local) ||
                local.startsWith(".") || local.endsWith(".") || local.includes(".."))
                return "Correo no válido. Revisa el usuario antes de @ (máximo 64 caracteres).";
            if (domain.length < 4 || domain.length > 253 ||
                domain.startsWith(".") || domain.endsWith(".") || domain.includes(".."))
                return "Correo no válido. Revisa el dominio después de @.";
            const labels = domain.split(".");
            if (labels.length < 2 || labels.some(label =>
                label.length < 1 || label.length > 63 ||
                !/^[A-Za-z0-9-]+$/.test(label) ||
                label.startsWith("-") || label.endsWith("-")))
                return "Correo no válido. Revisa el dominio (ej.: empresa.com).";
            const tld = labels[labels.length - 1];
            if (!/^[A-Za-z]{2,24}$/.test(tld) && !/^xn--[A-Za-z0-9-]{2,59}$/.test(tld))
                return "Correo no válido. Revisa la terminación del dominio (.com, .co, .edu.co).";
            if (/([A-Za-z])\1{4,}/i.test(domain))
                return "El dominio del correo contiene letras repetidas de forma inusual. Revísalo.";
        }
        if (name === "phone" && (!/^\+?[0-9 ()\-]+$/.test(val) ||
            val.replace(/\D/g, "").length < 7 || val.replace(/\D/g, "").length > 15))
            return "Teléfono: entre 7 y 15 dígitos; solo + inicial, espacios, paréntesis y guiones.";
        if (["street", "street2"].includes(name)) {
            if (name === "street" && val.length < 8)
                return "Dirección demasiado corta: mínimo 8 caracteres.";
            if (name === "street2" && val.length < 3)
                return "Complemento demasiado corto: mínimo 3 caracteres, o déjalo vacío.";
            if (!/^[\p{L}\p{N} .,#/\-º°ª'’()–]+$/u.test(val))
                return "Usa letras, números y signos habituales de dirección (#, -, /, coma o punto).";
            if (/(.)\1{5,}/iu.test(val) || /([#.,/\-º°ª'’()–])\1{2,}/u.test(val))
                return "La dirección contiene caracteres repetidos de forma inusual.";
            if (name === "street" && (
                [...val].filter(char => /\p{L}/u.test(char)).length < 2 ||
                (val.match(/[\p{L}\p{N}]+/gu) || []).length < 2
            )) return "Incluye una referencia de vía, barrio, vereda, finca o ubicación y su detalle.";
            if (name === "street2" &&
                [...val].filter(char => /[\p{L}\p{N}]/u.test(char)).length < 2)
                return "Indica un complemento reconocible (apto, interior, torre o local).";
        }
        if (name === "zip" && !/^[0-9]{3,10}$/.test(val))
            return "Código postal: solo números (3 a 10 dígitos).";
        if (name === "bank_account_number" && !/^[0-9]{4,30}$/.test(val))
            return "Cuenta: solo números (4 a 30 dígitos).";
        return "";
    }
    function validate(input, show) {
        const msg = errorFor(input);
        const area = form.querySelector(`[data-cun-error-for="${input.name}"]`);
        if (area) area.textContent = show ? msg : "";
        const count = form.querySelector(`[data-cun-count-for="${input.name}"]`);
        if (count) {
            const max = limits[input.name];
            const length = input.value.length;
            count.textContent = `${length} / ${max} caracteres` +
                (length > max ? ` — Excede en ${length - max}; elimina caracteres.` :
                    length === max ? " — Límite alcanzado." : "");
            count.classList.toggle("cun-provider-char-counter-exceeded", length > max);
            count.classList.toggle("cun-provider-char-counter-full", length === max);
        }
        input.setCustomValidity(msg);
        input.setAttribute("aria-invalid", msg && show ? "true" : "false");
        return msg;
    }
    for (const input of fields) {
        input.addEventListener("input", () => validate(input, true));
        input.addEventListener("blur", () => validate(input, true));
        validate(input, Boolean(input.value));
    }
    return { fields, validate, errorFor };
}

function initProviderRequiredStepForms() {
    for (const form of document.querySelectorAll("form[data-cun-required-step-form='1']")) {
        const next = form.querySelector("[data-cun-step-next='1']");
        if (!next) continue;

        const feedback = initCunProviderFieldFeedback(form);
        const checkboxName = form.dataset.cunRequiredCheckboxName || "";
        // El siguiente paso no se habilita hasta que TODO el formulario sea válido.
        // Las ayudas y errores individuales funcionan aunque el botón esté bloqueado.
        // La comprobación final del servidor continúa siendo obligatoria.
        form.noValidate = true;
        next.disabled = true;
        next.setAttribute("aria-disabled", "true");

        let summary = form.querySelector("[data-cun-validation-summary='1']");
        if (!summary) {
            summary = document.createElement("div");
            summary.className = "cun-provider-validation-summary";
            summary.dataset.cunValidationSummary = "1";
            summary.setAttribute("role", "alert");
            summary.setAttribute("aria-live", "assertive");
            summary.hidden = true;
            const anchor = form.querySelector(".cun-provider-form-grid, .cun-provider-validation-grid, .cun-provider-category-groups");
            if (anchor) form.insertBefore(summary, anchor);
            else form.insertBefore(summary, form.firstChild);
        }

        function fieldLabel(field) {
            const text = field.closest(".cun-provider-field")?.querySelector("label")?.textContent ||
                field.closest(".cun-provider-validation-grid")?.querySelector("label")?.textContent || "";
            return text.replace(/\*/g, "").replace(/\s+/g, " ").trim() ||
                ({economic_sector_id: "Sector económico", state_id: "Departamento", city_id: "Ciudad"})[field.name] ||
                field.name.replaceAll("_", " ");
        }

        function validateNative(field, show, passive = false) {
            const value = (field.value || "").trim();
            let msg = "";
            if (field.required && !value) {
                msg = field.tagName === "SELECT" ? "Selecciona una opción para continuar." : "Este campo es obligatorio.";
            } else if (value && field.type === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) {
                msg = "Escribe un correo válido (ej.: compras@empresa.com).";
            } else if (value && field.hasAttribute("pattern")) {
                try {
                    if (!new RegExp(`^(?:${field.getAttribute("pattern")})$`, "u").test(value))
                        msg = "El valor no cumple el formato indicado.";
                } catch { /* El servidor seguirá validando el formato. */ }
            }
            // La consulta pasiva no altera errores visibles, foco ni validación HTML.
            if (passive) return msg;
            field.setCustomValidity(msg);
            field.setAttribute("aria-invalid", msg && show ? "true" : "false");
            let area = form.querySelector(`[data-cun-error-for="${field.name}"]`);
            if (!area && msg && show) {
                area = document.createElement("small");
                area.className = "cun-provider-field-error";
                area.dataset.cunErrorFor = field.name;
                area.setAttribute("role", "alert");
                field.closest(".cun-provider-field")?.appendChild(area);
            }
            if (area) area.textContent = show ? msg : "";
            return msg;
        }

        function listErrors(show, passive = false) {
            const errors = [];
            for (const field of form.querySelectorAll("input, select, textarea")) {
                if (field.disabled || field.type === "hidden" || field.type === "submit" || field.type === "button") continue;
                if (field.type === "checkbox" || field.type === "radio") continue;
                if (!field.required && !field.matches("[data-cun-validate-field='1']")) continue;
                const msg = field.matches("[data-cun-validate-field='1']")
                    ? (passive ? feedback.errorFor(field) : feedback.validate(field, show))
                    : validateNative(field, show, passive);
                if (msg) errors.push({field, label: fieldLabel(field), msg});
            }
            // El conjunto de subcategorías es obligatorio, aunque ningún checkbox individual lo sea.
            if (checkboxName && !form.querySelector(`input[name="${checkboxName}"]:checked`)) {
                errors.push({
                    field: form.querySelector(`input[name="${checkboxName}"]`),
                    label: "Subcategorías",
                    msg: "Selecciona al menos una subcategoría para continuar.",
                });
            }
            // En los radio-grupos requeridos basta con una opción seleccionada.
            for (const radio of form.querySelectorAll('input[type="radio"][required]')) {
                if (!form.querySelector(`input[name="${radio.name}"]:checked`)) {
                    errors.push({field: radio, label: fieldLabel(radio), msg: "Selecciona una opción."});
                }
            }
            return errors;
        }

        function showSummary(errors) {
            summary.replaceChildren();
            summary.hidden = !errors.length;
            if (!errors.length) return;
            const title = document.createElement("strong");
            title.textContent = `Corrige ${errors.length} campo${errors.length === 1 ? "" : "s"} para continuar:`;
            summary.appendChild(title);
            const list = document.createElement("ul");
            for (const {label, msg} of errors) {
                const item = document.createElement("li");
                item.textContent = `${label}: ${msg}`;
                list.appendChild(item);
            }
            summary.appendChild(list);
        }

        function refreshNextState() {
            // Nunca borrar un mensaje visible al consultar si el paso está listo.
            // También verifica los grupos de subcategorías y radios requeridos.
            const ready = listErrors(false, true).length === 0;
            next.disabled = !ready;
            next.setAttribute("aria-disabled", String(!ready));
            if (ready && !summary.hidden) showSummary([]);
        }

        form.addEventListener("submit", (event) => {
            const errors = listErrors(true);
            showSummary(errors);
            if (errors.length) {
                event.preventDefault();
                const first = errors[0].field;
                if (first) first.focus();
                refreshNextState();
            }
        });
        for (const eventName of ["input", "change"]) {
            form.addEventListener(eventName, (event) => {
                const field = event.target;
                if (field?.matches?.("input[required]:not([data-cun-validate-field='1']), select[required], textarea[required]")) {
                    validateNative(field, true);
                }
                if (!summary.hidden) showSummary(listErrors(true));
                refreshNextState();
            });
        }
        // Los requeridos que no tienen validación personalizada también avisan
        // cuando se abandonan vacíos, aunque Siguiente esté deshabilitado.
        form.addEventListener("focusout", (event) => {
            const field = event.target;
            if (field?.matches?.("input[required]:not([data-cun-validate-field='1']), select[required], textarea[required]")) {
                validateNative(field, true);
            }
        });
        refreshNextState();
    }
}

function initProviderSectorActivities() {
    const select = document.querySelector("[data-cun-economic-sector-select='1']");
    if (!select) {
        return;
    }

    // El selector muestra únicamente el nombre del sector. La descripción de
    // actividades se conserva como tooltip para no recargar visualmente el campo.
    const refresh = () => {
        const option = select.selectedOptions[0];
        const activities = option?.dataset?.activities || "";
        select.title = activities;
        select.setAttribute("aria-description", activities);
    };
    select.addEventListener("change", refresh);
    refresh();
}

function initProviderRegistration() {
    // Bind the document viewer before optional portal enhancements.
    // A failure in an unrelated widget must not disable PDF previews.
    cunV83InitPortalPdfModal();
    initProviderCityFilter();
    initProviderRequiredStepForms();
    initProviderSectorActivities();
    initProviderFinalization();
    initProviderModalClose();
    initProviderInstantUploads();
    initCunPortalAccountCityFilter();
    initCunProviderChangeDocumentUploads();
    initCunProviderChangeBlockDetection();
    initCunProviderSidebarSearch();
    initCunProviderPortalV168();
    initCunProviderPortalMenuUX();
    initCunProviderInvoiceListV171();
    initCunProviderPersistentPortalShell();
    cunV83RenderProviderProfilePath();
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initProviderRegistration, { once: true });
} else {
    initProviderRegistration();
}
