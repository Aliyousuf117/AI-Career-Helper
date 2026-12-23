// Coach chat: POST the message, read the Server-Sent Events reply from the response body.
(() => {
  const form = document.getElementById("chat-form");
  const log = document.getElementById("chat-log");
  if (!form || !log) return;
  const input = document.getElementById("chat-input");
  const button = form.querySelector("button[type=submit]");

  const escapeHtml = (s) =>
    s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  // Interface text in the page language (base.html sets window.APP_TEXT); English is the fallback.
  const T = (text) => (window.APP_TEXT && window.APP_TEXT[text]) || text;

  // Mirrors the server-side `md_lite` filter: escape, then **bold**, "- " bullets, line breaks.
  function mdLite(text) {
    const out = [];
    let inList = false;
    for (let line of escapeHtml(text).split("\n")) {
      line = line.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
      const bullet = line.match(/^\s*[-*•]\s+(.*)$/);
      if (bullet) {
        if (!inList) { out.push('<ul class="list-disc space-y-1 ps-5">'); inList = true; }
        out.push(`<li>${bullet[1]}</li>`);
        continue;
      }
      if (inList) { out.push("</ul>"); inList = false; }
      out.push(line.trim() ? `${line}<br>` : "<br>");
    }
    if (inList) out.push("</ul>");
    return out.join("").replace(/(<br>)+$/, "");
  }

  const scrollDown = () => { log.scrollTop = log.scrollHeight; };

  function userBubble(text) {
    const row = document.createElement("div");
    row.className = "flex justify-end";
    row.innerHTML = `<div class="max-w-[85%] rounded-2xl rounded-se-sm bg-indigo-600 px-4 py-3 text-sm leading-relaxed text-white">${mdLite(text)}</div>`;
    log.appendChild(row);
  }

  function assistantBubble() {
    const row = document.createElement("div");
    row.className = "flex gap-3";
    row.innerHTML =
      '<span class="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-xs font-bold text-white">AI</span>' +
      '<div class="max-w-[85%] space-y-2"><div data-chips class="flex flex-wrap gap-1.5"></div>' +
      '<div data-text class="rounded-2xl rounded-ss-sm bg-slate-100 px-4 py-3 text-sm leading-relaxed text-slate-800"><span class="animate-pulse text-slate-400">' + escapeHtml(T("Thinking…")) + '</span></div></div>';
    log.appendChild(row);
    return { text: row.querySelector("[data-text]"), chips: row.querySelector("[data-chips]") };
  }

  function setBusy(busy) {
    button.disabled = busy;
    input.disabled = busy;
    button.textContent = busy ? "…" : T("Send");
  }

  function refreshProgress() {
    if (window.htmx && document.getElementById("chat-progress")) {
      htmx.ajax("GET", "/chat/progress", { target: "#chat-progress", swap: "outerHTML" });
    }
  }

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      form.requestSubmit();
    }
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const message = input.value.trim();
    if (!message || button.disabled) return;
    input.value = "";
    document.getElementById("chat-empty")?.remove();
    userBubble(message);
    const out = assistantBubble();
    scrollDown();
    setBusy(true);

    let text = "";
    let errored = false;
    const showError = (msg) => {
      errored = true;
      const note = document.createElement("p");
      note.className = "mt-2 text-sm text-rose-700";
      note.textContent = msg;
      if (!text) out.text.innerHTML = "";
      out.text.appendChild(note);
    };
    const handle = (ev) => {
      if (ev.type === "text") {
        text += ev.text;
        out.text.innerHTML = mdLite(text);
      } else if (ev.type === "tool") {
        if (text && !text.endsWith("\n\n")) text += "\n\n";
        const chip = document.createElement("span");
        chip.className = "badge bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200";
        chip.textContent = `✓ ${ev.label}`;
        out.chips.appendChild(chip);
      } else if (ev.type === "error") {
        showError(ev.message);
      }
      scrollDown();
    };

    try {
      const resp = await fetch("/api/v1/chat/messages", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message }),
      });
      if (resp.status === 401) { window.location.href = "/login?next=/dashboard"; return; }
      if (!resp.ok) {
        const data = await resp.json().catch(() => ({}));
        const detail = typeof data.detail === "string" ? data.detail : T("Please write a message of up to 4000 characters.");
        showError(resp.status === 429 ? T("You're sending messages quickly. Wait a moment and try again.") : detail);
        return;
      }
      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let idx;
        while ((idx = buffer.indexOf("\n\n")) >= 0) {
          const chunk = buffer.slice(0, idx);
          buffer = buffer.slice(idx + 2);
          for (const line of chunk.split("\n")) {
            if (line.startsWith("data: ")) handle(JSON.parse(line.slice(6)));
          }
        }
      }
    } catch (err) {
      showError(T("The connection was lost. Please try again."));
    } finally {
      if (!text && !errored) out.text.textContent = T("Done.");
      setBusy(false);
      refreshProgress();
      input.focus();
      scrollDown();
    }
  });

  scrollDown();
})();
