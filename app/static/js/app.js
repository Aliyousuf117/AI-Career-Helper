// Small client-side helpers. HTMX does the heavy lifting.

// ---------------------------------------------------------------- navigation menus
// Disclosure menus: click to open, Escape or a click elsewhere closes, one open at a time.
function closeMenus(except) {
  document.querySelectorAll("[data-menu]").forEach((menu) => {
    if (menu === except) return;
    const button = menu.querySelector("[data-menu-button]");
    const panel = menu.querySelector("[data-menu-panel]");
    if (!button || !panel || panel.hidden) return;
    panel.hidden = true;
    button.setAttribute("aria-expanded", "false");
    button.querySelector("[data-chevron]")?.classList.remove("rotate-180");
  });
}

function closeMobileMenu() {
  const menu = document.getElementById("mobile-menu");
  const toggle = document.querySelector("[data-nav-toggle]");
  if (!menu || menu.hidden) return false;
  menu.hidden = true;
  toggle?.setAttribute("aria-expanded", "false");
  return true;
}

document.addEventListener("click", (e) => {
  const menuButton = e.target.closest("[data-menu-button]");
  if (menuButton) {
    const menu = menuButton.closest("[data-menu]");
    const panel = menu.querySelector("[data-menu-panel]");
    const open = panel.hidden;
    closeMenus(menu);
    panel.hidden = !open;
    menuButton.setAttribute("aria-expanded", String(open));
    menuButton.querySelector("[data-chevron]")?.classList.toggle("rotate-180", open);
    return;
  }
  if (!e.target.closest("[data-menu-panel]")) closeMenus();

  const toggle = e.target.closest("[data-nav-toggle]");
  if (toggle) {
    const menu = document.getElementById("mobile-menu");
    if (!menu) return;
    menu.hidden = !menu.hidden;
    toggle.setAttribute("aria-expanded", String(!menu.hidden));
  }
});

document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  const open = document.querySelector("[data-menu] [data-menu-panel]:not([hidden])");
  if (open) {
    const button = open.closest("[data-menu]").querySelector("[data-menu-button]");
    closeMenus();
    button?.focus();
  } else if (closeMobileMenu()) {
    document.querySelector("[data-nav-toggle]")?.focus();
  }
});

// Close a desktop menu when keyboard focus leaves it.
document.addEventListener("focusin", (e) => {
  const inside = e.target.closest("[data-menu]");
  closeMenus(inside || undefined);
});

// The mobile drawer isn't needed once the desktop menu is visible.
window.matchMedia("(min-width: 768px)").addEventListener("change", (e) => { if (e.matches) closeMobileMenu(); });

// ---------------------------------------------------------------- theme
// The head script in base.html applies the theme; this keeps every picker on the page in sync.
function syncThemePickers() {
  const pref = window.appTheme ? window.appTheme.get() : "system";
  document.querySelectorAll("[data-theme-choice]").forEach((input) => { input.checked = input.value === pref; });
}
document.addEventListener("change", (e) => {
  const input = e.target.closest("[data-theme-choice]");
  if (input && window.appTheme) window.appTheme.set(input.value);
});
document.addEventListener("themechange", syncThemePickers);
syncThemePickers();

// ---------------------------------------------------------------- back to top
const backToTop = document.querySelector("[data-back-to-top]");
if (backToTop) {
  const update = () => { backToTop.hidden = window.scrollY < 600; };
  window.addEventListener("scroll", update, { passive: true });
  update();
  backToTop.addEventListener("click", () => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" });
    document.getElementById("main")?.focus({ preventScroll: true });
  });
}

// ---------------------------------------------------------------- scroll reveal
// Elements with data-reveal rise in once when they enter the viewport. data-reveal-delay
// (ms) staggers siblings. One shared observer; each element is unobserved after it shows.
window.revealReady = true;
if (document.documentElement.classList.contains("reveal-on")) {
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add("is-revealed");
      observer.unobserve(entry.target);
    });
  }, { rootMargin: "0px 0px -8% 0px", threshold: 0.12 });
  document.querySelectorAll("[data-reveal]").forEach((el) => {
    const delay = el.getAttribute("data-reveal-delay");
    if (delay) el.style.setProperty("--reveal-delay", `${parseInt(delay, 10) || 0}ms`);
    observer.observe(el);
  });
}

// ---------------------------------------------------------------- HTMX helpers
// Confirmation dialogs for destructive HTMX actions (hx-confirm already covers most;
// this is a fallback for elements using data-confirm).
document.body.addEventListener("htmx:confirm", (evt) => {
  const msg = evt.detail.elt.getAttribute("data-confirm");
  if (!msg) return;
  evt.preventDefault();
  if (window.confirm(msg)) evt.detail.issueRequest();
});

// A rejected form comes back as HTML with its message (status 422): show it. HTMX drops 4xx replies
// by default, which left a wrong password without any answer.
document.body.addEventListener("htmx:beforeSwap", (evt) => {
  const xhr = evt.detail.xhr;
  if (xhr.status === 422 && (xhr.getResponseHeader("Content-Type") || "").startsWith("text/html")) {
    evt.detail.shouldSwap = true;
    evt.detail.isError = false;
  }
});

// Show a friendly message when the server is rate-limiting or the session expired.
document.body.addEventListener("htmx:responseError", (evt) => {
  const status = evt.detail.xhr.status;
  if (status === 429) {
    alert((window.APP_TEXT || {})["Too many requests. Please wait a moment and try again."] || "Too many requests. Please wait a moment and try again.");
  } else if (status === 401) {
    window.location.href = "/login";
  }
});
