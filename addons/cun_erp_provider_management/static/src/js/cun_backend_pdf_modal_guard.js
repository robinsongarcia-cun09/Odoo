/** @odoo-module **/

// Odoo permits target="new" actions to stack dialogs. For the CUN PDF viewer
// this is visually confusing when it is opened from the Comparator/Analyzer.
// Keep the previous dialog alive (so its state is not lost) but suspend it
// visually while the PDF dialog is open. Closing the PDF reveals exactly the
// same previous modal.
function syncCunPdfModalStack() {
    const visibleModals = [...document.querySelectorAll(".modal.show")];
    let pdfModal = null;
    for (let index = visibleModals.length - 1; index >= 0; index -= 1) {
        if (visibleModals[index].querySelector(".o_cun_pdf_viewer_form")) {
            pdfModal = visibleModals[index];
            break;
        }
    }

    document
        .querySelectorAll(".modal.o_cun_modal_suspended_by_pdf")
        .forEach((modal) => modal.classList.remove("o_cun_modal_suspended_by_pdf"));
    document
        .querySelectorAll(".modal-backdrop.o_cun_backdrop_suspended_by_pdf")
        .forEach((backdrop) => backdrop.classList.remove("o_cun_backdrop_suspended_by_pdf"));

    if (!pdfModal) {
        return;
    }

    for (const modal of visibleModals) {
        if (modal !== pdfModal) {
            modal.classList.add("o_cun_modal_suspended_by_pdf");
        }
    }

    const backdrops = [...document.querySelectorAll(".modal-backdrop.show")];
    for (let index = 0; index < Math.max(0, backdrops.length - 1); index += 1) {
        backdrops[index].classList.add("o_cun_backdrop_suspended_by_pdf");
    }
}

const cunPdfModalObserver = new MutationObserver(syncCunPdfModalStack);
cunPdfModalObserver.observe(document.documentElement, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["class"],
});

syncCunPdfModalStack();
