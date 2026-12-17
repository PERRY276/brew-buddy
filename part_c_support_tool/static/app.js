let workspaceData = null;
let ticketsPageData = null;
let activeTab = "tickets";
let filterTimer = null;

const ticketState = {
  page: 1,
  pageSize: 8,
  status: "open",
  channel: "all",
  orderStatus: "all",
  flag: "all",
  q: "",
};

function statusPill(status) {
  const span = document.createElement("span");
  span.className = `pill pill-status-${status}`;
  span.textContent = status.toUpperCase();
  return span;
}

function renderOrdersTable(container, orders, multiTicketPhones = []) {
  container.innerHTML = "";
  if (!orders.length) {
    const empty = document.createElement("p");
    empty.className = "muted";
    empty.textContent = "No matching orders found.";
    container.appendChild(empty);
    return;
  }

  const table = document.createElement("table");
  const thead = document.createElement("thead");
  thead.innerHTML = `
    <tr>
      <th>Order ID</th>
      <th>Created</th>
      <th>Customer</th>
      <th>Phone</th>
      <th>Items</th>
      <th>Total</th>
      <th>Status</th>
      <th>Courier / AWB</th>
      <th>Flags</th>
    </tr>`;
  table.appendChild(thead);

  const tbody = document.createElement("tbody");
  orders.forEach((o) => {
    const tr = document.createElement("tr");
    if (o.is_delayed_7d) tr.className = "row-delayed";

    const cells = [
      o.order_id,
      o.created_at.replace("T", " "),
      o.customer_name,
      o.customer_phone,
      o.items,
      `₹${o.total}`,
    ];
    cells.forEach((val) => {
      const td = document.createElement("td");
      td.textContent = val;
      tr.appendChild(td);
    });

    const statusTd = document.createElement("td");
    statusTd.appendChild(statusPill(o.status));
    tr.appendChild(statusTd);

    const courierTd = document.createElement("td");
    courierTd.textContent = o.courier ? `${o.courier} (${o.awb})` : "—";
    tr.appendChild(courierTd);

    const flagTd = document.createElement("td");
    if (o.is_delayed_7d) {
      const f = document.createElement("span");
      f.className = "pill pill-warn";
      f.textContent = "Shipped >7d";
      flagTd.appendChild(f);
    }
    if (multiTicketPhones.includes(o.customer_phone)) {
      const f2 = document.createElement("span");
      f2.className = "pill pill-alert";
      f2.textContent = ">1 Open Ticket";
      flagTd.appendChild(f2);
    }
    tr.appendChild(flagTd);

    tbody.appendChild(tr);
  });

  table.appendChild(tbody);
  container.appendChild(createTableSlider(table));
}

function buildPageList(current, total) {
  if (total <= 7) {
    return Array.from({ length: total }, (_, i) => i + 1);
  }
  const pages = new Set([1, total, current - 1, current, current + 1]);
  const sorted = [...pages].filter((p) => p >= 1 && p <= total).sort((a, b) => a - b);
  const out = [];
  for (let i = 0; i < sorted.length; i += 1) {
    if (i > 0 && sorted[i] - sorted[i - 1] > 1) {
      out.push("...");
    }
    out.push(sorted[i]);
  }
  return out;
}

function renderPagination(pagination) {
  const bar = document.getElementById("tickets-pagination");
  const summary = document.getElementById("pagination-summary");
  const controls = document.getElementById("pagination-controls");

  if (!pagination || pagination.total_items === 0) {
    bar.hidden = true;
    return;
  }

  bar.hidden = false;
  const start = (pagination.page - 1) * pagination.page_size + 1;
  const end = Math.min(pagination.total_items, start + pagination.page_size - 1);
  summary.textContent = `Showing ${start}–${end} of ${pagination.total_items} tickets`;

  controls.innerHTML = "";

  const prevBtn = document.createElement("button");
  prevBtn.type = "button";
  prevBtn.className = "page-btn";
  prevBtn.textContent = "← Prev";
  prevBtn.disabled = !pagination.has_prev;
  prevBtn.onclick = () => {
    ticketState.page = pagination.page - 1;
    loadTickets();
  };
  controls.appendChild(prevBtn);

  buildPageList(pagination.page, pagination.total_pages).forEach((item) => {
    if (item === "...") {
      const dots = document.createElement("span");
      dots.className = "muted";
      dots.textContent = "…";
      controls.appendChild(dots);
      return;
    }
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "page-btn" + (item === pagination.page ? " active" : "");
    btn.textContent = String(item);
    btn.disabled = item === pagination.page;
    btn.onclick = () => {
      ticketState.page = item;
      loadTickets();
    };
    controls.appendChild(btn);
  });

  const nextBtn = document.createElement("button");
  nextBtn.type = "button";
  nextBtn.className = "page-btn";
  nextBtn.textContent = "Next →";
  nextBtn.disabled = !pagination.has_next;
  nextBtn.onclick = () => {
    ticketState.page = pagination.page + 1;
    loadTickets();
  };
  controls.appendChild(nextBtn);
}

function renderTicketsView() {
  const ticketsEl = document.getElementById("tickets-list");
  const delayedEl = document.getElementById("delayed-list");
  const filtersBar = document.getElementById("ticket-filters-bar");
  const paginationBar = document.getElementById("tickets-pagination");
  const countBadge = document.getElementById("tickets-count-badge");

  if (activeTab === "delayed") {
    ticketsEl.hidden = true;
    filtersBar.hidden = true;
    paginationBar.hidden = true;
    delayedEl.hidden = false;
    countBadge.textContent = workspaceData
      ? `${workspaceData.delayed_orders.length} shown (${workspaceData.stats.delayed_shipments_7d} total >7d)`
      : "";
    renderOrdersTable(delayedEl, workspaceData ? workspaceData.delayed_orders : []);
    return;
  }

  delayedEl.hidden = true;
  ticketsEl.hidden = false;
  filtersBar.hidden = false;
  ticketsEl.innerHTML = "";

  if (!ticketsPageData) return;

  const { items, pagination } = ticketsPageData;
  countBadge.textContent = `${pagination.total_items} matching ticket(s)`;

  if (!items.length) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = "No tickets match the selected filters.";
    ticketsEl.appendChild(p);
    renderPagination(pagination);
    return;
  }

  items.forEach((t) => {
    const card = document.createElement("article");
    card.className =
      "ticket-card" + (t.flag_delayed_7d || t.flag_multi_open_tickets ? " flagged" : "");

    const top = document.createElement("div");
    top.className = "ticket-top";

    const leftPills = document.createElement("div");
    leftPills.className = "pill-row";

    const idPill = document.createElement("span");
    idPill.className = "pill";
    idPill.textContent = `${t.ticket_id} · ${t.channel.toUpperCase()}`;
    leftPills.appendChild(idPill);

    if (t.status === "resolved") {
      const resPill = document.createElement("span");
      resPill.className = "pill resolved-badge";
      resPill.textContent = "RESOLVED";
      leftPills.appendChild(resPill);
    }

    const who = document.createElement("strong");
    who.textContent = `${t.customer_name} (${t.customer_phone})`;
    leftPills.appendChild(who);

    const rightPills = document.createElement("div");
    rightPills.className = "pill-row";
    if (t.latest_order) {
      rightPills.appendChild(statusPill(t.latest_order.status));
    }
    if (t.flag_delayed_7d) {
      const f1 = document.createElement("span");
      f1.className = "pill pill-warn";
      f1.textContent = "Flag: Shipped >7d";
      rightPills.appendChild(f1);
    }
    if (t.flag_multi_open_tickets) {
      const f2 = document.createElement("span");
      f2.className = "pill pill-alert";
      f2.textContent = `Flag: ${t.open_ticket_count} Open Tickets`;
      rightPills.appendChild(f2);
    }

    top.append(leftPills, rightPills);

    const msg = document.createElement("div");
    msg.className = "ticket-msg";
    msg.textContent = `“${t.message}”`;

    const orderInfo = document.createElement("div");
    orderInfo.className = "order-mini";
    if (t.latest_order) {
      const o = t.latest_order;
      orderInfo.textContent =
        `Latest Order: ${o.order_id} · ${o.items} (₹${o.total}) · Placed ${o.created_at.replace("T", " ")}` +
        (o.courier ? ` · ${o.courier} (${o.awb})` : " · Awaiting dispatch");
    } else {
      orderInfo.textContent = "Latest Order: None found for this phone number.";
    }

    const textarea = document.createElement("textarea");
    textarea.className = "reply-box";
    textarea.value = t.status === "resolved" && t.sent_reply ? t.sent_reply : t.suggested_reply;
    textarea.disabled = t.status === "resolved";
    textarea.setAttribute("aria-label", `Suggested reply for ${t.ticket_id}`);

    const policyBox = document.createElement("div");
    policyBox.className = "policy-hint";
    policyBox.hidden = true;

    const actions = document.createElement("div");
    actions.className = "ticket-actions";

    const lookupBtn = document.createElement("button");
    lookupBtn.type = "button";
    lookupBtn.className = "db-btn db-btn-secondary";
    lookupBtn.textContent = "View Customer Orders";
    lookupBtn.onclick = () => runSearch(t.customer_phone);

    const policyBtn = document.createElement("button");
    policyBtn.type = "button";
    policyBtn.className = "db-btn db-btn-secondary";
    policyBtn.textContent = "Check KB Policy";
    policyBtn.onclick = async () => {
      policyBtn.disabled = true;
      policyBox.hidden = false;
      policyBox.textContent = "Asking Brew Buddy KB...";
      try {
        const res = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question: t.message }),
        });
        const data = await res.json();
        policyBox.textContent = `Brew Buddy (${data.route}): ${data.answer}`;
      } catch (err) {
        policyBox.textContent = "Start the unified app (`python start.py`) to query Brew Buddy KB.";
      } finally {
        policyBtn.disabled = false;
      }
    };

    actions.append(lookupBtn, policyBtn);

    if (t.status === "open") {
      const sendBtn = document.createElement("button");
      sendBtn.type = "button";
      sendBtn.className = "db-btn";
      sendBtn.textContent = "Send & Mark Resolved";
      sendBtn.onclick = async () => {
        sendBtn.disabled = true;
        const res = await fetch("/api/tickets/resolve", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ticket_id: t.ticket_id, reply: textarea.value }),
        });
        if (res.ok) {
          await refreshAll();
        } else {
          sendBtn.disabled = false;
        }
      };
      actions.appendChild(sendBtn);
    } else {
      const resolvedNote = document.createElement("span");
      resolvedNote.className = "muted";
      resolvedNote.textContent = t.resolved_at
        ? `Resolved ${t.resolved_at.replace("T", " ")}`
        : "Resolved";
      actions.appendChild(resolvedNote);
    }

    card.append(top, msg, orderInfo, textarea, policyBox, actions);
    ticketsEl.appendChild(card);
  });

  renderPagination(pagination);
}

async function runSearch(query) {
  const clean = query.trim();
  if (!clean) return;
  document.getElementById("search-input").value = clean;
  const res = await fetch(`/api/search?q=${encodeURIComponent(clean)}`);
  const data = await res.json();

  const sec = document.getElementById("search-section");
  const clearBtn = document.getElementById("clear-search-btn");
  sec.hidden = false;
  clearBtn.hidden = false;

  document.getElementById("search-heading").textContent = `Customer Orders for “${data.query}”`;
  document.getElementById("search-meta").textContent =
    `${data.orders.length} order(s) shown newest first`;

  renderOrdersTable(
    document.getElementById("search-results"),
    data.orders,
    data.multi_open_ticket_phones
  );
  sec.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function loadWorkspaceStats() {
  const res = await fetch("/api/workspace");
  workspaceData = await res.json();
  document.getElementById("kpi-orders").textContent = workspaceData.stats.total_orders;
  document.getElementById("kpi-tickets").textContent = workspaceData.stats.open_tickets;
  document.getElementById("kpi-delayed").textContent = workspaceData.stats.delayed_shipments_7d;
  document.getElementById("kpi-multi").textContent = workspaceData.stats.multi_ticket_customers;
}

async function loadTickets() {
  const params = new URLSearchParams({
    page: String(ticketState.page),
    page_size: String(ticketState.pageSize),
    status: ticketState.status,
    channel: ticketState.channel,
    order_status: ticketState.orderStatus,
    flag: ticketState.flag,
    q: ticketState.q,
  });
  const res = await fetch(`/api/tickets?${params.toString()}`);
  ticketsPageData = await res.json();
  ticketState.page = ticketsPageData.pagination.page;
  renderTicketsView();
}

async function refreshAll() {
  await Promise.all([loadWorkspaceStats(), loadTickets()]);
}

function syncFilterControls() {
  document.getElementById("filter-status").value = ticketState.status;
  document.getElementById("filter-channel").value = ticketState.channel;
  document.getElementById("filter-order-status").value = ticketState.orderStatus;
  document.getElementById("filter-flag").value = ticketState.flag;
  document.getElementById("filter-q").value = ticketState.q;
  document.getElementById("page-size-select").value = String(ticketState.pageSize);
}

document.getElementById("search-form").addEventListener("submit", (e) => {
  e.preventDefault();
  runSearch(document.getElementById("search-input").value);
});

document.getElementById("clear-search-btn").addEventListener("click", () => {
  document.getElementById("search-section").hidden = true;
  document.getElementById("clear-search-btn").hidden = true;
  document.getElementById("search-input").value = "";
});

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    activeTab = btn.dataset.tab;
    if (activeTab === "flagged") {
      ticketState.flag = "any";
      ticketState.page = 1;
      syncFilterControls();
      loadTickets();
    } else if (activeTab === "tickets") {
      if (ticketState.flag === "any") {
        ticketState.flag = "all";
        syncFilterControls();
      }
      ticketState.page = 1;
      loadTickets();
    } else {
      renderTicketsView();
    }
  });
});

document.getElementById("filter-status").addEventListener("change", (e) => {
  ticketState.status = e.target.value;
  ticketState.page = 1;
  loadTickets();
});

document.getElementById("filter-channel").addEventListener("change", (e) => {
  ticketState.channel = e.target.value;
  ticketState.page = 1;
  loadTickets();
});

document.getElementById("filter-order-status").addEventListener("change", (e) => {
  ticketState.orderStatus = e.target.value;
  ticketState.page = 1;
  loadTickets();
});

document.getElementById("filter-flag").addEventListener("change", (e) => {
  ticketState.flag = e.target.value;
  ticketState.page = 1;
  loadTickets();
});

document.getElementById("filter-q").addEventListener("input", (e) => {
  clearTimeout(filterTimer);
  filterTimer = setTimeout(() => {
    ticketState.q = e.target.value;
    ticketState.page = 1;
    loadTickets();
  }, 180);
});

document.getElementById("page-size-select").addEventListener("change", (e) => {
  ticketState.pageSize = Number(e.target.value) || 8;
  ticketState.page = 1;
  loadTickets();
});

document.getElementById("reset-filters-btn").addEventListener("click", () => {
  ticketState.page = 1;
  ticketState.status = "open";
  ticketState.channel = "all";
  ticketState.orderStatus = "all";
  ticketState.flag = activeTab === "flagged" ? "any" : "all";
  ticketState.q = "";
  syncFilterControls();
  loadTickets();
});

refreshAll();

const initialQuery = new URLSearchParams(window.location.search).get("q");
if (initialQuery) {
  runSearch(initialQuery);
}
