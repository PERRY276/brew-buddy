const CHAT_STORAGE_KEY = "daily_brew_chat_history_v1";
let chatHistory = [];

function formatTime(isoOrDate) {
  const dt = isoOrDate ? new Date(isoOrDate) : new Date();
  return dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function loadChatHistory() {
  try {
    const raw = localStorage.getItem(CHAT_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveChatHistory() {
  try {
    localStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify(chatHistory.slice(-40)));
  } catch {
    // Ignore storage errors
  }
}

/**
 * Safely render basic markdown (**bold**, bullet lists, line breaks) into DOM nodes without innerHTML XSS.
 */
function appendFormattedText(container, text) {
  const lines = String(text || "").split(/\r?\n/);
  let currentList = null;

  const appendInlineBold = (parent, lineText) => {
    const parts = lineText.split(/(\*\*[^*]+\*\*)/g);
    parts.forEach((part) => {
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        const strong = document.createElement("strong");
        strong.textContent = part.slice(2, -2);
        parent.appendChild(strong);
      } else if (part) {
        parent.appendChild(document.createTextNode(part));
      }
    });
  };

  lines.forEach((rawLine) => {
    const trimmed = rawLine.trim();
    const bulletMatch = trimmed.match(/^[-*]\s+(.+)$/);
    if (bulletMatch) {
      if (!currentList) {
        currentList = document.createElement("ul");
        container.appendChild(currentList);
      }
      const li = document.createElement("li");
      appendInlineBold(li, bulletMatch[1]);
      currentList.appendChild(li);
      return;
    }

    currentList = null;
    if (!trimmed) return;
    const p = document.createElement("p");
    appendInlineBold(p, trimmed);
    container.appendChild(p);
  });
}

function renderChatMessages() {
  const box = document.getElementById("chat-messages");
  box.innerHTML = "";

  if (!chatHistory.length) {
    const welcome = document.createElement("div");
    welcome.className = "chat-welcome";
    const h3 = document.createElement("h3");
    h3.textContent = "Ask Brew Buddy anything about Daily Brew";
    const p = document.createElement("p");
    p.textContent =
      "Try a home brewing recipe, Hinglish shelf-life question, ingredient/allergy check, or order lookup.";
    welcome.append(h3, p);
    box.appendChild(welcome);
    return;
  }

  chatHistory.forEach((item) => {
    const row = document.createElement("div");
    row.className = `msg-row ${item.role}`;

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";

    if (item.pending) {
      const dots = document.createElement("div");
      dots.className = "typing-dots";
      dots.innerHTML = "<span></span><span></span><span></span>";
      bubble.appendChild(dots);
    } else if (item.role === "assistant") {
      appendFormattedText(bubble, item.text);
      if (item.meta) {
        const tel = document.createElement("div");
        tel.className = "telemetry-row";
        const pills = [
          `Route: ${item.meta.route}`,
          `Model: ${item.meta.model}`,
          `${item.meta.input_tokens}/${item.meta.output_tokens} tok`,
          `₹${Number(item.meta.cost_inr || 0).toFixed(4)}`,
          `${item.meta.latency_s}s`,
        ];
        if (item.meta.retrieved_ids && item.meta.retrieved_ids.length) {
          pills.push(`KB: ${item.meta.retrieved_ids.join(", ")}`);
        }
        pills.forEach((label, idx) => {
          const span = document.createElement("span");
          span.className =
            "tel-pill" + (idx === 0 && item.meta.input_tokens === 0 ? " tel-zero" : "");
          span.textContent = label;
          tel.appendChild(span);
        });
        if (item.handoffHref) {
          const link = document.createElement("a");
          link.className = "handoff-link";
          link.href = item.handoffHref;
          link.textContent = "Open in Support Ops →";
          tel.appendChild(link);
        }
        bubble.appendChild(tel);
      }
    } else {
      bubble.textContent = item.text;
    }

    row.appendChild(bubble);

    if (!item.pending) {
      const metaBar = document.createElement("div");
      metaBar.className = "msg-meta-bar";
      const timeSpan = document.createElement("span");
      timeSpan.textContent = formatTime(item.ts);
      metaBar.appendChild(timeSpan);

      if (item.role === "assistant") {
        const copyBtn = document.createElement("button");
        copyBtn.type = "button";
        copyBtn.className = "msg-action-btn";
        copyBtn.textContent = "Copy";
        copyBtn.onclick = () => {
          navigator.clipboard?.writeText(item.text).catch(() => {});
          copyBtn.textContent = "Copied!";
          setTimeout(() => {
            copyBtn.textContent = "Copy";
          }, 1400);
        };
        metaBar.appendChild(copyBtn);

        if (item.promptText) {
          const retryBtn = document.createElement("button");
          retryBtn.type = "button";
          retryBtn.className = "msg-action-btn";
          retryBtn.textContent = "Regenerate";
          retryBtn.onclick = () => sendQuestion(item.promptText, false);
          metaBar.appendChild(retryBtn);
        }
      }
      row.appendChild(metaBar);
    }

    box.appendChild(row);
  });

  box.scrollTop = box.scrollHeight;
}

async function sendQuestion(question, allowCacheOverride = null) {
  const clean = question.trim();
  if (!clean) return;
  const input = document.getElementById("chat-input");
  const btn = document.getElementById("chat-send-btn");
  const useCache =
    allowCacheOverride !== null
      ? allowCacheOverride
      : document.getElementById("use-cache-toggle").checked;

  input.value = "";
  input.style.height = "auto";
  input.style.overflowY = "hidden";
  document.getElementById("char-count").textContent = "0/500";
  btn.disabled = true;

  const recentHistory = chatHistory
    .filter((item) => !item.pending && item.text)
    .slice(-2)
    .map((item) => ({ role: item.role, text: item.text }));

  chatHistory.push({ role: "user", text: clean, ts: new Date().toISOString() });
  const pendingIdx =
    chatHistory.push({ role: "assistant", pending: true, ts: new Date().toISOString() }) - 1;
  renderChatMessages();

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: clean,
        use_cache: useCache,
        history: recentHistory,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      chatHistory[pendingIdx] = {
        role: "assistant",
        text: data.error || "Failed to get response.",
        ts: new Date().toISOString(),
        promptText: clean,
      };
    } else {
      const orderMatch = clean.match(/\bDB\d{4,}\b/i) || clean.match(/\b\d{10}\b/);
      const handoffHref =
        data.route === "skip_llm_order_status" || orderMatch
          ? orderMatch
            ? `/support/?q=${encodeURIComponent(orderMatch[0].toUpperCase())}`
            : "/support/"
          : null;

      chatHistory[pendingIdx] = {
        role: "assistant",
        text: data.answer,
        ts: new Date().toISOString(),
        promptText: clean,
        handoffHref,
        meta: {
          route: data.route,
          model: data.model,
          input_tokens: data.input_tokens,
          output_tokens: data.output_tokens,
          cost_inr: data.cost_inr,
          latency_s: data.latency_s,
          retrieved_ids: data.retrieved_ids || [],
        },
      };
    }
  } catch (err) {
    chatHistory[pendingIdx] = {
      role: "assistant",
      text: "Network error reaching /api/chat.",
      ts: new Date().toISOString(),
      promptText: clean,
    };
  } finally {
    btn.disabled = false;
    saveChatHistory();
    renderChatMessages();
    input.focus();
  }
}

async function loadEvalReport() {
  const wrap = document.getElementById("report-table-wrap");
  const meta = document.getElementById("report-meta");
  try {
    const res = await fetch("/api/eval-report");
    const data = await res.json();
    if (!data.rows || !data.rows.length) {
      meta.textContent = "No report yet";
      wrap.textContent =
        "Run `python evaluate.py --judge` inside part_b_brew_buddy to generate token_cost_report.csv.";
      return;
    }

    if (data.summary) {
      document.getElementById("kpi-tok-sav").textContent = `${data.summary.token_savings_pct}%`;
      document.getElementById("kpi-cost-1k").textContent =
        `₹${data.summary.mine_cost_1k} vs ₹${data.summary.baseline_cost_1k}`;
      document.getElementById("kpi-quality").textContent = data.summary.quality || "15/15";
      meta.textContent = `-${data.summary.cost_savings_pct}% cost`;
    }

    const table = document.createElement("table");
    const thead = document.createElement("thead");
    thead.innerHTML = `
      <tr>
        <th>ID</th>
        <th>Question</th>
        <th>Route</th>
        <th>Mine Model</th>
        <th>Baseline (in/out)</th>
        <th>Mine (in/out)</th>
        <th>Cost (₹)</th>
        <th>Savings</th>
        <th>Pass</th>
      </tr>`;
    table.appendChild(thead);

    const tbody = document.createElement("tbody");
    data.rows.forEach((r) => {
      const tr = document.createElement("tr");
      if (["TOTAL_15Q", "AVG_PER_Q", "EST_1000Q"].includes(r.question_id)) {
        tr.className = "summary-row";
      }
      const qShort =
        r.question.length > 48 ? `${r.question.slice(0, 48)}…` : r.question;
      const cells = [
        r.question_id,
        qShort,
        r.route,
        r.mine_model,
        `${r.baseline_input_tokens} / ${r.baseline_output_tokens}`,
        `${r.mine_input_tokens} / ${r.mine_output_tokens}`,
        `₹${r.baseline_cost_inr} → ₹${r.mine_cost_inr}`,
        `${r.cost_savings_pct}%`,
        String(r.mine_judge_pass),
      ];
      cells.forEach((val) => {
        const td = document.createElement("td");
        td.textContent = val;
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);

    wrap.innerHTML = "";
    wrap.appendChild(createTableSlider(table));
  } catch (err) {
    meta.textContent = "Error";
  }
}

const chatInput = document.getElementById("chat-input");
chatInput.addEventListener("input", () => {
  chatInput.style.height = "auto";
  chatInput.style.height = `${Math.min(chatInput.scrollHeight, 120)}px`;
  chatInput.style.overflowY = chatInput.scrollHeight > 120 ? "auto" : "hidden";
  document.getElementById("char-count").textContent = `${chatInput.value.length}/500`;
});

chatInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendQuestion(chatInput.value);
  }
});

document.getElementById("chat-form").addEventListener("submit", (e) => {
  e.preventDefault();
  sendQuestion(chatInput.value);
});

document.querySelectorAll(".chip-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    sendQuestion(btn.dataset.q || "");
  });
});

document.getElementById("clear-chat-btn").addEventListener("click", () => {
  chatHistory = [];
  saveChatHistory();
  renderChatMessages();
  chatInput.focus();
});

document.getElementById("show-metrics-toggle").addEventListener("change", (e) => {
  document.querySelector(".chat-shell").classList.toggle("hide-metrics", !e.target.checked);
});

chatHistory = loadChatHistory();
renderChatMessages();
loadEvalReport();
