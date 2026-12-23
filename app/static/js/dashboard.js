// Dashboard edit mode: drag widgets to reorder them. The order is saved on drop.
// The move buttons in each toolbar do the same without dragging (and without JavaScript).
(() => {
  const gridSelector = "#dashboard-widgets[data-edit='1'] [data-widget-grid]";
  let dragged = null;

  const widgetFrom = (target) => target.closest?.(`${gridSelector} > [data-widget]`);

  async function saveOrder(grid) {
    const order = [...grid.querySelectorAll(":scope > [data-widget]")].map((w) => w.dataset.widget);
    try {
      const resp = await fetch("/dashboard/layout/order", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ order }),
      });
      if (!resp.ok) throw new Error(String(resp.status));
    } catch (err) {
      window.location.reload(); // show the order the server actually has
    }
  }

  document.addEventListener("dragstart", (e) => {
    const w = widgetFrom(e.target);
    if (!w) return;
    dragged = w;
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", w.dataset.widget);
    requestAnimationFrame(() => w.classList.add("opacity-40"));
  });

  document.addEventListener("dragover", (e) => {
    if (!dragged) return;
    const over = widgetFrom(e.target);
    if (!over) return;
    e.preventDefault();
    if (over === dragged) return;
    const box = over.getBoundingClientRect();
    // Past the middle of the target (down or to the right): drop after it.
    const after = e.clientY > box.top + box.height / 2 ||
      (Math.abs(e.clientY - (box.top + box.height / 2)) < box.height / 4 && e.clientX > box.left + box.width / 2);
    over.parentNode.insertBefore(dragged, after ? over.nextSibling : over);
  });

  document.addEventListener("drop", (e) => {
    if (dragged) e.preventDefault();
  });

  document.addEventListener("dragend", () => {
    if (!dragged) return;
    const grid = dragged.parentNode;
    dragged.classList.remove("opacity-40");
    dragged = null;
    saveOrder(grid);
  });
})();
