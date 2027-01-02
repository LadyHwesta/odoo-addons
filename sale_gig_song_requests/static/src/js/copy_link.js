/** @odoo-module **/
// "Copy link" on the client's music page.
document.addEventListener("click", async (ev) => {
    const button = ev.target.closest?.(".o_gig_copy_link");
    if (!button) {
        return;
    }
    const input = document.getElementById(button.dataset.copy);
    input.select();
    try {
        await navigator.clipboard.writeText(input.value);
    } catch {
        document.execCommand("copy");
    }
    button.textContent = button.dataset.done;
});
