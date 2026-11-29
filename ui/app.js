/* HDFC Mutual Fund FAQ Assistant - plain JS, no build step.
 * All user/server text is inserted with textContent (never innerHTML).
 * Chat history lives in memory only: nothing is written to localStorage or cookies. */
(() => {
  "use strict";

  const MAX_CHARS = 500;
  const COUNTER_FROM = 400;
  const REQUEST_TIMEOUT_MS = 45000;

  const chat = document.getElementById("chat");
  const messages = document.getElementById("messages");
  const welcome = document.getElementById("welcome");
  const form = document.getElementById("composer");
  const input = document.getElementById("input");
  const sendBtn = document.getElementById("send");
  const counter = document.getElementById("counter");
  const hint = document.getElementById("hint");

  const SCHEMES = [
    ["Large Cap", "HDFC Large Cap Fund"],
    ["Flexi Cap", "HDFC Flexi Cap Fund"],
    ["ELSS Tax Saver", "HDFC ELSS Tax Saver Fund"],
    ["Mid Cap", "HDFC Mid Cap Fund"],
  ];

  const TAGS = {
    refusal: "Facts-only reply",
    not_found: "Not in my sources",
    pii_blocked: "Privacy",
    clarify: "Quick question",
    error: "Something went wrong",
  };

  let busy = false;
  let lastQuestion = "";

  /* ---------- tiny DOM helper ---------- */
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function svgIcon(path, size = 14) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", size);
    svg.setAttribute("height", size);
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "2.2");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    const p = document.createElementNS(ns, "path");
    p.setAttribute("d", path);
    svg.appendChild(p);
    return svg;
  }

  function scrollToEnd() {
    chat.scrollTo({ top: chat.scrollHeight });
  }

  /* ---------- client-side PII hint (advisory; the server is authoritative) ---------- */
  const PII_RULES = [
    ["PAN", /\b[A-Z]{5}\d{4}[A-Z]\b/i],
    ["email address", /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/],
    ["OTP", /\b(?:otp|one[\s-]?time[\s-]?(?:password|pin|code))\b[^\d]{0,25}\d{4,8}(?!\d)|(?<!\d)\d{4,8}(?!\d)\W+(?:\w+\W+){0,3}otp\b/i],
    ["phone number", /(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)/],
    ["Aadhaar number", /(?<!\d)\d{4}[\s-]\d{4}[\s-]\d{4}(?!\d)|(?<!\d)\d{12}(?!\d)/],
    ["account number", /(?<!\d)\d{9,18}(?!\d)/],
  ];

  function findPii(text) {
    for (const [label, rx] of PII_RULES) if (rx.test(text)) return label;
    return null;
  }

  /* ---------- rendering ---------- */
  function sourceLabel(url) {
    try {
      const last = new URL(url).pathname.split("/").filter(Boolean).pop() || "";
      const words = last.split("-").map((w) =>
        ["hdfc", "elss", "amc"].includes(w) ? w.toUpperCase() : w.charAt(0).toUpperCase() + w.slice(1)
      );
      return "Groww · " + words.join(" ");
    } catch {
      return "Source";
    }
  }

  function formatDate(iso) {
    const d = new Date(iso + "T00:00:00");
    return isNaN(d) ? iso : d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  }

  function addUser(text) {
    const row = el("div", "row user");
    row.appendChild(el("div", "bubble-user", text));
    messages.appendChild(row);
    scrollToEnd();
  }

  function assistantRow() {
    const row = el("div", "row assistant");
    const avatar = el("span", "avatar");
    avatar.appendChild(svgIcon("M4 17l5-5 4 4 7-8M15 8h5v5", 16));
    row.appendChild(avatar);
    return row;
  }

  function showTyping() {
    const row = assistantRow();
    row.id = "typing";
    const card = el("div", "card");
    card.setAttribute("aria-label", "Assistant is typing");
    const dots = el("span", "typing");
    dots.append(el("i"), el("i"), el("i"));
    card.appendChild(dots);
    row.appendChild(card);
    messages.appendChild(row);
    scrollToEnd();
  }

  function hideTyping() {
    const t = document.getElementById("typing");
    if (t) t.remove();
  }

  function addAssistant(resp) {
    const type = resp.type || "answer";
    const row = assistantRow();
    const card = el("div", "card " + (type === "answer" ? "" : type));

    if (TAGS[type]) card.appendChild(el("span", "tag", TAGS[type]));
    card.appendChild(el("p", "text", resp.answer));

    if (type === "clarify") {
      const quick = el("div", "quick");
      for (const [label, name] of SCHEMES) {
        const b = el("button", null, label);
        b.type = "button";
        b.addEventListener("click", () => {
          if (!busy && lastQuestion) submit(`${lastQuestion.replace(/\?+$/, "")} of ${name}?`);
        });
        quick.appendChild(b);
      }
      card.appendChild(quick);
    }

    const meta = el("div", "meta");
    if (resp.source_url) {
      const a = el("a", "source");
      a.href = resp.source_url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.appendChild(svgIcon("M10 14L21 3M21 3h-6M21 3v6M18 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5", 13));
      a.appendChild(el("span", null, (type === "answer" ? "Source: " : "") + sourceLabel(resp.source_url)));
      meta.appendChild(a);
    }
    if (resp.last_updated) {
      meta.appendChild(el("span", "updated", "Last updated from sources: " + formatDate(resp.last_updated)));
    }
    if (meta.childNodes.length) card.appendChild(meta);

    row.appendChild(card);
    messages.appendChild(row);
    scrollToEnd();
  }

  function addError(text) {
    addAssistant({ type: "error", answer: text });
  }

  /* ---------- sending ---------- */
  function setBusy(state) {
    busy = state;
    input.disabled = state;
    refreshSendState();
    if (!state) input.focus();
  }

  async function submit(text) {
    text = text.trim();
    if (!text || busy) return;

    const piiKind = findPii(text);
    if (piiKind) {
      showHint(`That looks like a ${piiKind}. Please remove personal information before sending.`);
      return;
    }
    showHint("");

    if (welcome) welcome.remove();
    lastQuestion = text;
    addUser(text);
    input.value = "";
    autoGrow();
    setBusy(true);
    showTyping();

    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), REQUEST_TIMEOUT_MS);
    try {
      const res = await fetch("/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
        signal: ctrl.signal,
      });
      hideTyping();
      if (res.status === 429) {
        addError("You're sending questions too quickly. Please wait a moment and try again.");
      } else if (!res.ok) {
        addError("I couldn't process that. Please try again in a moment.");
      } else {
        addAssistant(await res.json());
      }
    } catch (err) {
      hideTyping();
      addError(err.name === "AbortError"
        ? "That took too long. Please try again."
        : "I couldn't reach the server. Check your connection and try again.");
    } finally {
      clearTimeout(timer);
      setBusy(false);
    }
  }

  /* ---------- composer behaviour ---------- */
  function showHint(msg) {
    hint.textContent = msg;
    hint.hidden = !msg;
  }

  function refreshSendState() {
    sendBtn.disabled = busy || input.value.trim().length === 0;
  }

  function autoGrow() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 132) + "px";
  }

  function updateCounter() {
    const n = input.value.length;
    counter.hidden = n < COUNTER_FROM;
    counter.textContent = `${n}/${MAX_CHARS}`;
    counter.classList.toggle("warn", n >= MAX_CHARS - 20);
  }

  input.addEventListener("input", () => {
    autoGrow();
    updateCounter();
    refreshSendState();
    const kind = findPii(input.value);
    showHint(kind ? `That looks like a ${kind}. Please remove personal information before sending.` : "");
  });

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      form.requestSubmit();
    }
  });

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    submit(input.value);
  });

  document.querySelectorAll(".example").forEach((btn) =>
    btn.addEventListener("click", () => submit(btn.textContent))
  );

  input.focus();
})();
