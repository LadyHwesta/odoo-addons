/** @odoo-module **/
// The client's timeline: the box opens a list of times, and takes typed ones.
const boxOf = (el) => el?.closest?.(".o_gig_time");

function toggle(box, open) {
    box.querySelector(".dropdown-menu").classList.toggle("show", open);
    box.querySelector("input").setAttribute("aria-expanded", open);
}

document.addEventListener("focusin", (ev) => {
    const box = boxOf(ev.target);
    if (box) {
        toggle(box, true);
    }
});
document.addEventListener("focusout", (ev) => {
    const box = boxOf(ev.target);
    if (box && !box.contains(ev.relatedTarget)) {
        toggle(box, false);
    }
});
// Pressing on the list (or its scrollbar) doesn't take the cursor out of the box.
document.addEventListener("mousedown", (ev) => {
    if (boxOf(ev.target) && ev.target.closest(".dropdown-menu")) {
        ev.preventDefault();
    }
});
document.addEventListener("click", (ev) => {
    const box = boxOf(ev.target);
    if (!box) {
        return;
    }
    const choice = ev.target.closest(".o_gig_time_choice");
    if (choice) {
        box.querySelector("input").value = choice.textContent.trim();
        box.closest("form").querySelector("[name='moment']").focus();
        toggle(box, false);
    } else {
        toggle(box, true);
    }
});
document.addEventListener("keydown", (ev) => {
    const box = boxOf(ev.target);
    if (!box) {
        return;
    }
    if (ev.key === "Escape") {
        toggle(box, false);
    } else if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        toggle(box, true);
        const stops = [box.querySelector("input"), ...box.querySelectorAll(".o_gig_time_choice")];
        stops[stops.indexOf(ev.target) + (ev.key === "ArrowDown" ? 1 : -1)]?.focus();
    }
});
// Someone quicker than the page's scripts is already in the box.
if (boxOf(document.activeElement)) {
    toggle(boxOf(document.activeElement), true);
}
