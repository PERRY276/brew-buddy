const CART_KEY = "daily_brew_bag_v1";
let activeOfferObj = null;
let catalogItems = [];

function getTodayISO(params) {
  const override = params.get("date");
  if (override && /^\d{4}-\d{2}-\d{2}$/.test(override)) {
    return override;
  }
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function isOfferActive(offer, todayISO) {
  if (!offer || !offer.start_date || !offer.end_date) return false;
  return offer.start_date <= todayISO && todayISO <= offer.end_date;
}

function renderStars(rating) {
  const full = Math.round(rating);
  return "★".repeat(full) + "☆".repeat(Math.max(0, 5 - full));
}

function loadBag() {
  try {
    const raw = localStorage.getItem(CART_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveBag(items) {
  try {
    localStorage.setItem(CART_KEY, JSON.stringify(items));
  } catch {
    // Ignore storage quota errors
  }
  updateBagBadge(items);
}

function updateBagBadge(items = loadBag()) {
  const count = items.reduce((acc, item) => acc + item.qty, 0);
  const el = document.getElementById("bag-count");
  if (el) el.textContent = String(count);
}

function addToBag(product, slug, qty) {
  const bag = loadBag();
  const existing = bag.find((item) => item.slug === slug);
  if (existing) {
    existing.qty += qty;
  } else {
    bag.push({
      slug,
      title: product.hero_visual?.bottle_label || product.title,
      fullTitle: product.title,
      price_inr: product.price_inr,
      qty,
    });
  }
  saveBag(bag);
  renderBagDrawer();
}

function renderBagDrawer() {
  const itemsEl = document.getElementById("bag-items");
  const footerEl = document.getElementById("bag-footer");
  const bag = loadBag();

  itemsEl.innerHTML = "";
  footerEl.innerHTML = "";

  if (!bag.length) {
    const empty = document.createElement("p");
    empty.className = "body-copy";
    empty.textContent = "Your bag is empty. Add a cold brew pack from the store!";
    itemsEl.appendChild(empty);
    return;
  }

  let subtotal = 0;
  bag.forEach((item, idx) => {
    subtotal += item.price_inr * item.qty;
    const row = document.createElement("div");
    row.className = "bag-item";

    const info = document.createElement("div");
    const t = document.createElement("div");
    t.className = "bag-item-title";
    t.textContent = item.fullTitle;
    const sub = document.createElement("div");
    sub.className = "bag-item-sub";
    sub.textContent = `₹${item.price_inr} each · Line: ₹${item.price_inr * item.qty}`;
    info.append(t, sub);

    const qtyRow = document.createElement("div");
    qtyRow.className = "bag-qty-row";

    const dec = document.createElement("button");
    dec.type = "button";
    dec.className = "bag-qty-btn";
    dec.textContent = "−";
    dec.onclick = () => {
      if (item.qty > 1) item.qty -= 1;
      else bag.splice(idx, 1);
      saveBag(bag);
      renderBagDrawer();
    };

    const qVal = document.createElement("span");
    qVal.textContent = String(item.qty);

    const inc = document.createElement("button");
    inc.type = "button";
    inc.className = "bag-qty-btn";
    inc.textContent = "+";
    inc.onclick = () => {
      item.qty += 1;
      saveBag(bag);
      renderBagDrawer();
    };

    qtyRow.append(dec, qVal, inc);
    row.append(info, qtyRow);
    itemsEl.appendChild(row);
  });

  const discount =
    activeOfferObj && subtotal >= 499 ? Math.round(subtotal * 0.15) : 0;
  const shipping = subtotal >= 499 ? 0 : 49;
  const total = subtotal - discount + shipping;

  const lines = [
    ["Subtotal", `₹${subtotal}`],
    [
      discount > 0 ? `Promo (${activeOfferObj.code} 15% off)` : "Promo (₹499+ for BREW15)",
      discount > 0 ? `-₹${discount}` : "₹0",
    ],
    ["Chilled Shipping", shipping === 0 ? "FREE" : `₹${shipping}`],
  ];
  lines.forEach(([label, val]) => {
    const line = document.createElement("div");
    line.className = "bag-line";
    const s1 = document.createElement("span");
    s1.textContent = label;
    const s2 = document.createElement("span");
    s2.textContent = val;
    line.append(s1, s2);
    footerEl.appendChild(line);
  });

  const totalLine = document.createElement("div");
  totalLine.className = "bag-line bag-total";
  const tl = document.createElement("span");
  tl.textContent = "Total";
  const tv = document.createElement("span");
  tv.textContent = `₹${total}`;
  totalLine.append(tl, tv);
  footerEl.appendChild(totalLine);

  const checkoutBtn = document.createElement("button");
  checkoutBtn.type = "button";
  checkoutBtn.className = "cta-btn";
  checkoutBtn.textContent = `Checkout · ₹${total}`;
  checkoutBtn.onclick = () => {
    footerEl.innerHTML = "";
    const msg = document.createElement("p");
    msg.className = "cart-feedback";
    msg.textContent = "Demo order placed! Track shipments anytime in Support Ops.";
    saveBag([]);
    itemsEl.innerHTML = "";
    footerEl.appendChild(msg);
  };
  footerEl.appendChild(checkoutBtn);
}

function openBagDrawer() {
  renderBagDrawer();
  document.getElementById("bag-backdrop").hidden = false;
  document.getElementById("bag-drawer").hidden = false;
}

function closeBagDrawer() {
  document.getElementById("bag-backdrop").hidden = true;
  document.getElementById("bag-drawer").hidden = true;
}

function renderOfferBanner(offerConfig, todayISO) {
  const banner = document.getElementById("offer-banner");
  const offer = offerConfig?.active_offer;
  if (!isOfferActive(offer, todayISO)) {
    activeOfferObj = null;
    banner.hidden = true;
    return;
  }
  activeOfferObj = offer;

  banner.style.backgroundColor = offer.bg_color || "#1c130d";
  banner.style.color = offer.text_color || "#fdf8f2";
  document.getElementById("offer-headline").textContent = offer.headline;
  document.getElementById("offer-code").textContent = `Code: ${offer.code}`;
  document.getElementById("offer-subtext").textContent = offer.subtext || "";

  const codeBtn = document.getElementById("offer-code-btn");
  codeBtn.style.color = offer.accent_color || "#f59e0b";
  codeBtn.addEventListener("click", () => {
    if (navigator.clipboard) {
      navigator.clipboard.writeText(offer.code).catch(() => {});
    }
    document.getElementById("offer-code").textContent = `Copied ${offer.code}!`;
    setTimeout(() => {
      document.getElementById("offer-code").textContent = `Code: ${offer.code}`;
    }, 1800);
  });

  banner.hidden = false;
}

function renderCatalogGrid(category = "all", dateParam = "") {
  const grid = document.getElementById("catalog-grid");
  grid.innerHTML = "";

  const filtered =
    category === "all"
      ? catalogItems
      : catalogItems.filter((item) => item.category === category);

  filtered.forEach(({ slug, product }) => {
    const detailUrl = dateParam
      ? `?product=${encodeURIComponent(slug)}&date=${encodeURIComponent(dateParam)}`
      : `?product=${encodeURIComponent(slug)}`;

    const card = document.createElement("article");
    card.className = "catalog-card";

    // Clickable product visual & title leading strictly to that product's page
    const linkTop = document.createElement("a");
    linkTop.className = "catalog-card-link";
    linkTop.href = detailUrl;

    const visual = document.createElement("div");
    visual.className = "catalog-visual";

    const tag = document.createElement("span");
    tag.className = "visual-tag";
    tag.textContent = product.hero_visual.tag;

    const bottle = document.createElement("div");
    bottle.className = "bottle-card-sm";
    bottle.style.background = `linear-gradient(180deg, ${product.accent_color || "#6f4e37"} 0%, #2a1a12 100%)`;

    const bBrand = document.createElement("div");
    bBrand.className = "bottle-brand";
    bBrand.textContent = "DAILY BREW";
    const bName = document.createElement("div");
    bName.className = "bottle-name";
    bName.textContent = product.hero_visual.bottle_label;
    const bVol = document.createElement("div");
    bVol.className = "bottle-vol";
    bVol.textContent = product.hero_visual.volume;
    bottle.append(bBrand, bName, bVol);

    const notes = document.createElement("div");
    notes.className = "notes-row";
    product.hero_visual.tasting_notes.forEach((n) => {
      const chip = document.createElement("span");
      chip.className = "note-chip";
      chip.textContent = n;
      notes.appendChild(chip);
    });

    visual.append(tag, bottle, notes);
    linkTop.appendChild(visual);

    const body = document.createElement("div");
    body.className = "catalog-body";

    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = product.badge;

    const titleLink = document.createElement("a");
    titleLink.className = "catalog-card-link";
    titleLink.href = detailUrl;
    const h3 = document.createElement("h3");
    h3.className = "catalog-title";
    h3.textContent = product.title;
    titleLink.appendChild(h3);

    const sub = document.createElement("p");
    sub.className = "product-subtitle";
    sub.textContent = product.subtitle;

    const rating = document.createElement("div");
    rating.className = "rating-inline";
    const stars = document.createElement("span");
    stars.className = "stars";
    stars.textContent = renderStars(product.reviews.average_rating);
    const rSum = document.createElement("span");
    rSum.className = "rating-summary";
    rSum.textContent = `${product.reviews.average_rating} (${product.reviews.total_count})`;
    rating.append(stars, rSum);

    const priceRow = document.createElement("div");
    priceRow.className = "price-row";
    const pCurr = document.createElement("span");
    pCurr.className = "price-current";
    pCurr.textContent = `₹${product.price_inr}`;
    const pMrp = document.createElement("span");
    pMrp.className = "price-mrp";
    pMrp.textContent = `₹${product.mrp_inr}`;
    const pct = Math.round(((product.mrp_inr - product.price_inr) / product.mrp_inr) * 100);
    const pSav = document.createElement("span");
    pSav.className = "price-savings";
    pSav.textContent = `Save ${pct}%`;
    priceRow.append(pCurr, pMrp, pSav);

    const actions = document.createElement("div");
    actions.className = "catalog-actions";

    const viewBtn = document.createElement("a");
    viewBtn.className = "view-link-btn";
    viewBtn.href = detailUrl;
    viewBtn.textContent = "View Product →";

    const addBtn = document.createElement("button");
    addBtn.type = "button";
    addBtn.className = "cta-btn";
    addBtn.textContent = "Add to Bag";
    addBtn.onclick = () => {
      addToBag(product, slug, 1);
      openBagDrawer();
    };

    actions.append(viewBtn, addBtn);
    body.append(badge, titleLink, sub, rating, priceRow, actions);
    card.append(linkTop, body);
    grid.appendChild(card);
  });
}

function renderProduct(product, slug, dateParam = "") {
  document.title = `${product.title} · Daily Brew Store`;
  if (product.accent_color) {
    document.documentElement.style.setProperty("--accent", product.accent_color);
  }

  const backUrl = dateParam ? `/store/?date=${encodeURIComponent(dateParam)}` : "/store/";
  document.getElementById("back-to-store-link").href = backUrl;
  document.getElementById("product-crumb").textContent = product.hero_visual.bottle_label;

  document.getElementById("visual-tag").textContent = product.hero_visual.tag;
  document.getElementById("visual-label").textContent = product.hero_visual.bottle_label;
  document.getElementById("visual-volume").textContent = product.hero_visual.volume;

  const notesEl = document.getElementById("tasting-notes");
  notesEl.innerHTML = "";
  product.hero_visual.tasting_notes.forEach((note) => {
    const chip = document.createElement("span");
    chip.className = "note-chip";
    chip.textContent = note;
    notesEl.appendChild(chip);
  });

  document.getElementById("product-badge").textContent = product.badge;
  document.getElementById("product-title").textContent = product.title;
  document.getElementById("product-subtitle").textContent = product.subtitle;

  document.getElementById("rating-stars").textContent = renderStars(product.reviews.average_rating);
  document.getElementById("rating-summary").textContent =
    `${product.reviews.average_rating} (${product.reviews.total_count} reviews)`;

  document.getElementById("price-current").textContent = `₹${product.price_inr}`;
  document.getElementById("price-mrp").textContent = `₹${product.mrp_inr}`;
  const discountPct = Math.round(((product.mrp_inr - product.price_inr) / product.mrp_inr) * 100);
  document.getElementById("price-savings").textContent = `Save ${discountPct}%`;
  document.getElementById("pack-info").textContent = product.pack_info;

  const benefitsEl = document.getElementById("benefits-list");
  benefitsEl.innerHTML = "";
  product.benefits.forEach((b) => {
    const card = document.createElement("div");
    card.className = "benefit-item";

    const icon = document.createElement("span");
    icon.className = "benefit-icon";
    icon.textContent = b.icon;

    const textWrap = document.createElement("div");
    const h3 = document.createElement("h3");
    h3.textContent = b.title;
    const p = document.createElement("p");
    p.textContent = b.description;
    textWrap.append(h3, p);

    card.append(icon, textWrap);
    benefitsEl.appendChild(card);
  });

  document.getElementById("ingredients-text").textContent = product.ingredients;
  const serveEl = document.getElementById("serve-steps");
  serveEl.innerHTML = "";
  product.how_to_serve.forEach((step) => {
    const li = document.createElement("li");
    li.textContent = step;
    serveEl.appendChild(li);
  });

  const faqEl = document.getElementById("faq-list");
  faqEl.innerHTML = "";
  product.faqs.forEach((item, idx) => {
    const wrap = document.createElement("div");
    wrap.className = "faq-item";

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "faq-trigger";
    btn.setAttribute("aria-expanded", idx === 0 ? "true" : "false");

    const qSpan = document.createElement("span");
    qSpan.textContent = item.q;
    const toggle = document.createElement("span");
    toggle.textContent = idx === 0 ? "−" : "+";
    btn.append(qSpan, toggle);

    const ans = document.createElement("p");
    ans.className = "faq-answer";
    ans.textContent = item.a;
    ans.hidden = idx !== 0;

    btn.addEventListener("click", () => {
      const opening = ans.hidden;
      ans.hidden = !opening;
      btn.setAttribute("aria-expanded", String(opening));
      toggle.textContent = opening ? "−" : "+";
    });

    wrap.append(btn, ans);
    faqEl.appendChild(wrap);
  });

  document.getElementById("reviews-pill").textContent =
    `${product.reviews.average_rating} ★ · ${product.reviews.total_count} verified`;
  const reviewsEl = document.getElementById("reviews-list");
  reviewsEl.innerHTML = "";
  product.reviews.items.forEach((rev) => {
    const card = document.createElement("article");
    card.className = "review-card";

    const meta = document.createElement("div");
    meta.className = "review-meta";
    const who = document.createElement("span");
    who.textContent = `${rev.author} · ${rev.city}`;
    const stars = document.createElement("span");
    stars.className = "stars";
    stars.textContent = renderStars(rev.rating);
    meta.append(who, stars);

    const text = document.createElement("p");
    text.className = "review-text";
    text.textContent = rev.text;

    card.append(meta, text);
    reviewsEl.appendChild(card);
  });

  let qty = 1;
  const qtyVal = document.getElementById("qty-val");
  const feedback = document.getElementById("cart-feedback");
  document.getElementById("qty-dec").onclick = () => {
    if (qty > 1) qty -= 1;
    qtyVal.textContent = String(qty);
  };
  document.getElementById("qty-inc").onclick = () => {
    qty += 1;
    qtyVal.textContent = String(qty);
  };
  document.getElementById("add-to-cart-btn").onclick = () => {
    addToBag(product, slug, qty);
    feedback.textContent = `Added ${qty} × ${product.hero_visual.bottle_label} pack (₹${qty * product.price_inr}) to bag.`;
    openBagDrawer();
  };
}

async function init() {
  updateBagBadge();
  const params = new URLSearchParams(window.location.search);
  const productSlug = params.get("product");
  const dateParam = params.get("date") || "";
  const todayISO = getTodayISO(params);

  try {
    const [offerRes, catalogRes] = await Promise.all([
      fetch("config/offers.json"),
      fetch("data/catalog.json"),
    ]);
    if (!offerRes.ok || !catalogRes.ok) {
      throw new Error("Could not load JSON data. Serve via `python start.py`.");
    }
    const [offerConfig, catalog] = await Promise.all([
      offerRes.json(),
      catalogRes.json(),
    ]);

    renderOfferBanner(offerConfig, todayISO);

    const matchedEntry = productSlug
      ? catalog.products.find((p) => p.slug === productSlug)
      : null;

    if (matchedEntry) {
      // Dedicated single-product page view
      document.getElementById("store-catalog-view").hidden = true;
      document.getElementById("product-detail-view").hidden = false;
      const pRes = await fetch(matchedEntry.file);
      if (!pRes.ok) throw new Error(`Could not load ${matchedEntry.file}`);
      const productData = await pRes.json();
      renderProduct(productData, matchedEntry.slug, dateParam);
    } else {
      // Shopping-friendly Store Catalog view
      document.getElementById("product-detail-view").hidden = true;
      document.getElementById("store-catalog-view").hidden = false;
      document.getElementById("store-headline").textContent = catalog.store_headline;
      document.getElementById("store-subtext").textContent = catalog.store_subtext;

      catalogItems = await Promise.all(
        catalog.products.map(async (entry) => {
          const r = await fetch(entry.file);
          return { slug: entry.slug, category: entry.category, product: await r.json() };
        })
      );
      renderCatalogGrid("all", dateParam);

      document.querySelectorAll(".filter-pill").forEach((pill) => {
        pill.addEventListener("click", () => {
          document.querySelectorAll(".filter-pill").forEach((p) => p.classList.remove("active"));
          pill.classList.add("active");
          renderCatalogGrid(pill.dataset.cat || "all", dateParam);
        });
      });
    }
  } catch (err) {
    const errBox = document.getElementById("error-box");
    errBox.textContent = err.message;
    errBox.hidden = false;
  }
}

document.getElementById("bag-open-btn").addEventListener("click", openBagDrawer);
document.getElementById("bag-close-btn").addEventListener("click", closeBagDrawer);
document.getElementById("bag-backdrop").addEventListener("click", closeBagDrawer);

init();

async function askStoreBuddy(question) {
  const clean = question.trim();
  if (!clean) return;
  const replyBox = document.getElementById("store-chat-reply");
  const sendBtn = document.getElementById("store-chat-send");
  replyBox.hidden = false;
  replyBox.textContent = "Brew Buddy is checking the knowledge base...";
  sendBtn.disabled = true;

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: clean }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Chat API unavailable.");
    replyBox.innerHTML = "";
    const p = document.createElement("div");
    p.textContent = data.answer;
    const meta = document.createElement("div");
    meta.className = "store-chat-meta";
    meta.textContent = `Route: ${data.route} · Model: ${data.model} · Tokens: ${data.input_tokens}/${data.output_tokens}`;
    replyBox.append(p, meta);
  } catch (err) {
    replyBox.textContent = err.message || "Run `python start.py` to connect Store directly to Brew Buddy AI.";
  } finally {
    sendBtn.disabled = false;
  }
}

document.getElementById("store-chat-form")?.addEventListener("submit", (e) => {
  e.preventDefault();
  askStoreBuddy(document.getElementById("store-chat-input").value);
});

document.querySelectorAll(".quick-chip").forEach((btn) => {
  btn.addEventListener("click", () => {
    const q = btn.dataset.q || "";
    document.getElementById("store-chat-input").value = q;
    askStoreBuddy(q);
  });
});
