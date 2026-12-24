/* HAYA MART AI Shopping Assistant Frontend Logic */

document.addEventListener("DOMContentLoaded", () => {
  const launcher = document.getElementById("hmAiLauncher");
  const chatWindow = document.getElementById("hmAiWindow");
  const closeBtn = document.getElementById("hmAiCloseBtn");
  const clearBtn = document.getElementById("hmAiClearBtn");
  const smallBtn = document.getElementById("hmAiSmallBtn");
  const bigBtn = document.getElementById("hmAiBigBtn");
  const messagesEl = document.getElementById("hmAiMessages");
  const form = document.getElementById("hmAiForm");
  const input = document.getElementById("hmAiInput");
  const sendBtn = document.getElementById("hmAiSendBtn");
  const statusPill = document.getElementById("hmAiStatusLabel");

  if (!launcher || !chatWindow || !messagesEl || !form || !input) return;

  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute("content") || "";
  const STORAGE_KEY = "haya_mart_ai_history_v1";
  const SIZE_KEY = "haya_mart_ai_size_v1";
  const GREETING = "Hello! Welcome to HAYA MART. I'm your AI Shopping Assistant. How can I help you today?";
  let conversation = [];

  function applyChatSize(mode) {
    const isBig = mode === "big";
    chatWindow.classList.toggle("hm-ai-big", isBig);
    chatWindow.classList.toggle("hm-ai-small", !isBig);
    smallBtn?.classList.toggle("active", !isBig);
    bigBtn?.classList.toggle("active", isBig);
    smallBtn?.setAttribute("aria-pressed", String(!isBig));
    bigBtn?.setAttribute("aria-pressed", String(isBig));
    try {
      localStorage.setItem(SIZE_KEY, isBig ? "big" : "small");
    } catch (_e) {}
  }

  try {
    applyChatSize(localStorage.getItem(SIZE_KEY) === "big" ? "big" : "small");
  } catch (_e) {
    applyChatSize("small");
  }

  smallBtn?.addEventListener("click", () => applyChatSize("small"));
  bigBtn?.addEventListener("click", () => applyChatSize("big"));

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str ?? "";
    return div.innerHTML;
  }

  function renderSafeMarkdown(rawText) {
    const escaped = escapeHtml(rawText || "");
    const lines = escaped.split(/\r?\n/);
    const htmlLines = [];
    let inList = false;
    let tableRows = [];

    const flushTable = () => {
      if (tableRows.length === 0) return;
      const rows = tableRows.filter((r) => !/^\|[\s:|-]+\|$/.test(r.trim()));
      if (rows.length > 0) {
        htmlLines.push('<div class="table-responsive my-2"><table class="table table-sm table-bordered hm-ai-table mb-0">');
        rows.forEach((rowStr, idx) => {
          const cells = rowStr.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
          const tag = idx === 0 ? "th" : "td";
          const rowHtml = cells.map((c) => `<${tag}>${formatInlineMarkdown(c)}</${tag}>`).join("");
          if (idx === 0) htmlLines.push(`<thead><tr>${rowHtml}</tr></thead><tbody>`);
          else htmlLines.push(`<tr>${rowHtml}</tr>`);
        });
        htmlLines.push("</tbody></table></div>");
      }
      tableRows = [];
    };

    for (const line of lines) {
      const trimmed = line.trim();
      if (trimmed.startsWith("|") && trimmed.endsWith("|") && trimmed.includes("|")) {
        if (inList) {
          htmlLines.push("</ul>");
          inList = false;
        }
        tableRows.push(trimmed);
        continue;
      }
      flushTable();

      const bulletMatch = trimmed.match(/^(?:[-*]|\d+\.)\s+(.*)$/);
      if (bulletMatch) {
        if (!inList) {
          htmlLines.push("<ul>");
          inList = true;
        }
        htmlLines.push(`<li>${formatInlineMarkdown(bulletMatch[1])}</li>`);
      } else {
        if (inList) {
          htmlLines.push("</ul>");
          inList = false;
        }
        if (trimmed) {
          htmlLines.push(`<p class="mb-1">${formatInlineMarkdown(trimmed)}</p>`);
        }
      }
    }
    flushTable();
    if (inList) htmlLines.push("</ul>");
    return htmlLines.join("");
  }

  function formatInlineMarkdown(text) {
    return text
      .replace(/\[([^\]]+)\]\((\/(?:product\/\d+|products|my-orders|profile|checkout|login))\)/g, '<a href="$2" class="fw-semibold text-decoration-underline">$1</a>')
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/(^|[\s(])(\/(?:product\/\d+|products|my-orders|profile|checkout|login))/g, '$1<a href="$2" class="fw-semibold text-decoration-underline">$2</a>');
  }

  function buildProductCards(products) {
    if (!Array.isArray(products) || products.length === 0) return "";
    const cards = products.map((p) => {
      const imgSrc = String(p.image_url || "").startsWith("http")
        ? escapeHtml(p.image_url)
        : `/static/${escapeHtml(p.image_url || "")}`;
      const stockBadge = p.in_stock
        ? `<span class="badge bg-success-subtle text-success">In Stock (${Number(p.stock)})</span>`
        : `<span class="badge bg-danger-subtle text-danger">Out of Stock</span>`;
      const discBadge = Number(p.discount_percentage) > 0
        ? `<span class="badge bg-danger text-white ms-1">-${Math.round(Number(p.discount_percentage))}%</span>`
        : "";

      const addBtn = p.in_stock
        ? `<button type="button" class="hm-ai-add-btn js-ai-add-cart" data-product-id="${Number(p.id)}" title="Add to Cart"><i class="bi bi-bag-plus me-1"></i>Add</button>`
        : "";

      return `
        <div class="hm-ai-prod-card">
          <a href="${escapeHtml(p.url)}" class="hm-ai-prod-link">
            <img src="${imgSrc}" alt="${escapeHtml(p.name)}" loading="lazy">
            <div class="flex-grow-1 min-w-0">
              <div class="fw-bold small text-truncate">${escapeHtml(p.name)}</div>
              <div class="small">
                <span class="fw-bold text-primary">₹${Number(p.final_price).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
                ${discBadge}
              </div>
              <div class="mt-1">${stockBadge}</div>
            </div>
          </a>
          ${addBtn}
        </div>
      `;
    });
    return `<div class="hm-ai-products">${cards.join("")}</div>`;
  }

  function appendMessage(role, text, products = []) {
    const row = document.createElement("div");
    row.className = `hm-ai-row ${role}`;

    const bubble = document.createElement("div");
    bubble.className = "hm-ai-bubble";
    bubble.innerHTML = role === "user" ? escapeHtml(text) : renderSafeMarkdown(text);
    row.appendChild(bubble);

    if (role === "bot" && products && products.length > 0) {
      const prodWrap = document.createElement("div");
      prodWrap.innerHTML = buildProductCards(products);
      const cardsContainer = prodWrap.firstElementChild;
      cardsContainer.querySelectorAll(".js-ai-add-cart").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const pid = btn.dataset.productId;
          btn.disabled = true;
          const prev = btn.innerHTML;
          btn.innerHTML = "...";
          try {
            const res = await fetch(`/add-to-cart/${pid}`, {
              method: "POST",
              headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": csrfToken,
                "X-Requested-With": "XMLHttpRequest",
              },
              body: JSON.stringify({ quantity: 1 }),
            });
            if (res.status === 401) {
              const d = await res.json().catch(() => ({}));
              window.location.href = d.login_url || "/login";
              return;
            }
            const d = await res.json();
            if (d.success) {
              document.querySelectorAll(".js-cart-count").forEach((b) => {
                b.textContent = d.cart_count;
                b.classList.remove("d-none");
              });
              if (window.showHmToast) window.showHmToast(d.message || "Added to cart!", "success");
            } else if (window.showHmToast) {
              window.showHmToast(d.message || "Could not add item.", "warning");
            }
          } catch (_err) {
            if (window.showHmToast) window.showHmToast("Network error updating cart.", "danger");
          } finally {
            btn.disabled = false;
            btn.innerHTML = prev;
          }
        });
      });
      row.appendChild(cardsContainer);
    }

    messagesEl.appendChild(row);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function showTyping() {
    const row = document.createElement("div");
    row.id = "hmAiTypingRow";
    row.className = "hm-ai-row bot";
    row.innerHTML = '<div class="hm-ai-bubble"><div class="hm-ai-typing"><span></span><span></span><span></span></div></div>';
    messagesEl.appendChild(row);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function hideTyping() {
    document.getElementById("hmAiTypingRow")?.remove();
  }

  function saveHistory() {
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(conversation.slice(-12)));
    } catch (_e) {}
  }

  function renderInitial() {
    messagesEl.innerHTML = "";
    try {
      const saved = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || "[]");
      if (Array.isArray(saved) && saved.length > 0) {
        conversation = saved;
        saved.forEach((item) => appendMessage(item.role === "user" ? "user" : "bot", item.content, item.products || []));
        return;
      }
    } catch (_e) {}
    conversation = [{ role: "assistant", content: GREETING, products: [] }];
    appendMessage("bot", GREETING);
  }

  async function refreshHealthStatus() {
    try {
      const res = await fetch("/api/ai/health");
      const data = await res.json();
      if (statusPill && data.success) {
        if (data.gemini && data.gemini.configured) {
          statusPill.textContent = `Online • Gemini (${data.gemini.model}) + RAG`;
        } else if (data.ollama && data.ollama.connected) {
          statusPill.textContent = `Online • ${data.ollama.configured_model} + RAG`;
        } else {
          statusPill.textContent = "Online • Grounded RAG Mode";
        }
      }
    } catch (_e) {}
  }

  async function sendMessage(text) {
    const trimmed = (text || "").trim();
    if (!trimmed) return;

    appendMessage("user", trimmed);
    conversation.push({ role: "user", content: trimmed });
    saveHistory();

    input.value = "";
    input.disabled = true;
    sendBtn.disabled = true;
    showTyping();

    try {
      const res = await fetch("/api/ai/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
          "X-Requested-With": "XMLHttpRequest",
        },
        body: JSON.stringify({
          message: trimmed,
          history: conversation.slice(-6).map((m) => ({ role: m.role, content: m.content })),
        }),
      });
      const data = await res.json();
      hideTyping();

      const reply = data.reply || data.message || "Sorry, I couldn't process that right now.";
      const products = data.products || [];
      appendMessage("bot", reply, products);
      conversation.push({ role: "assistant", content: reply, products });
      saveHistory();
    } catch (_err) {
      hideTyping();
      appendMessage("bot", "Network error reaching the AI assistant. Please try again.");
    } finally {
      input.disabled = false;
      sendBtn.disabled = false;
      input.focus();
    }
  }

  launcher.addEventListener("click", () => {
    const isOpen = chatWindow.classList.toggle("open");
    launcher.setAttribute("aria-expanded", String(isOpen));
    if (isOpen) {
      refreshHealthStatus();
      setTimeout(() => input.focus(), 180);
    }
  });

  closeBtn?.addEventListener("click", () => {
    chatWindow.classList.remove("open");
    launcher.setAttribute("aria-expanded", "false");
  });

  clearBtn?.addEventListener("click", () => {
    sessionStorage.removeItem(STORAGE_KEY);
    conversation = [{ role: "assistant", content: GREETING, products: [] }];
    messagesEl.innerHTML = "";
    appendMessage("bot", GREETING);
  });

  document.querySelectorAll(".hm-ai-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      sendMessage(chip.dataset.prompt || chip.textContent);
    });
  });

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage(input.value);
  });

  renderInitial();
});
