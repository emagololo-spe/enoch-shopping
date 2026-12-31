
"use strict";

/* ============================================================
   ENOCK SHOPPING CENTER
   Global marketplace storefront
   Django REST Framework compatible
   ============================================================ */

const CONFIG = {
  csrfUrl: "/api/users/csrf/",
  productsUrl: "/api/catalog/products/",
  categoriesUrl: "/api/catalog/categories/",
  sellersUrl: "/api/sellers/",
  meUrl: "/api/users/me/",
  loginUrl: "/api/users/login/",
  registerUrl: "/api/users/register/",
  logoutUrl: "/api/users/logout/",
  checkoutUrl: "/api/orders/checkout/",
  ordersUrl: "/api/orders/",
  sellerDashboardUrl: "/api/sellers/dashboard/",

  // Set this to your actual public-advertising API endpoint
  // once it exists in your Django project.
  advertsUrl: null
};

const state = {
  products: [],
  categories: [],
  sellers: [],
  adverts: [],
  cart: readStorage("enock_cart", []),
  wishlist: readStorage("enock_wishlist", []),
  user: null,
  selectedCategory: null,
  search: "",
  loadingProducts: false
};

/* ============================================================
   BASIC HELPERS
   ============================================================ */

function $(id) {
  return document.getElementById(id);
}

function readStorage(key, fallback) {
  try {
    const value = JSON.parse(localStorage.getItem(key) || "null");
    return value == null ? fallback : value;
  } catch {
    return fallback;
  }
}

function csrf() {
  const match = document.cookie.match(
    /(?:^|;\s*)csrftoken=([^;]+)/
  );

  return match ? decodeURIComponent(match[1]) : "";
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;"
  })[char]);
}

function money(value, currency = "UGX") {
  const amount = Number(value);

  if (!Number.isFinite(amount)) {
    return `${currency} 0`;
  }

  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: currency || "UGX",
      maximumFractionDigits: 2
    }).format(amount);
  } catch {
    return `${currency || "UGX"} ${amount.toLocaleString()}`;
  }
}

function toast(message) {
  const el = $("toast");

  if (!el) {
    console.info(message);
    return;
  }

  el.textContent = message;
  el.classList.add("show");

  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => {
    el.classList.remove("show");
  }, 3000);
}

function save() {
  try {
    localStorage.setItem("enock_cart", JSON.stringify(state.cart));
    localStorage.setItem("enock_wishlist", JSON.stringify(state.wishlist));
  } catch {
    toast("Unable to save your cart in this browser.");
  }

  updateCounts();
}

/*
 * Keep browser-local shopping data isolated between marketplace accounts.
 * Guest data is not silently transferred into another customer's account.
 * The owner marker is local to this Enock Shopping origin.
 */
function syncShoppingOwner(user) {
  const identity = user && (user.id ?? user.email ?? user.username);
  const nextOwner = identity ? `user:${String(identity).toLowerCase()}` : "guest";
  let currentOwner = "";

  try {
    currentOwner = localStorage.getItem("enock_shopping_owner") || "";
  } catch {
    // Continue with a safe empty owner when browser storage is unavailable.
  }

  if (currentOwner === nextOwner) return;

  state.cart = [];
  state.wishlist = [];

  try {
    localStorage.setItem("enock_shopping_owner", nextOwner);
  } catch {
    // save() below reports storage failures without exposing another account's data.
  }

  save();
}

function updateCounts() {
  const cartCount = $("cartCount");
  const wishCount = $("wishCount");

  if (cartCount) {
    cartCount.textContent = state.cart.reduce(
      (total, item) => total + Number(item.quantity || 0),
      0
    );
  }

  if (wishCount) {
    wishCount.textContent = state.wishlist.length;
  }
}

function showModal(html) {
  const modal = $("modal");
  const content = $("modalContent");

  if (!modal || !content) {
    console.error("Modal elements are missing.");
    return;
  }

  content.innerHTML = html;
  modal.classList.add("show");
  modal.setAttribute("aria-hidden", "false");
}

function hideModal() {
  const modal = $("modal");

  if (!modal) return;

  modal.classList.remove("show");
  modal.setAttribute("aria-hidden", "true");
}

function closeModal(event) {
  if (event.target.id === "modal") {
    hideModal();
  }
}

function go(id) {
  const target = $(id);

  if (target) {
    target.scrollIntoView({ behavior: "smooth" });
    history.replaceState(null, "", `#${id}`);
  }
}

function loadNav(id) {
  history.replaceState(null, "", `#${id}`);
}

function toggleNav() {
  const nav = $("mainNav");
  if (!nav) return;

  nav.style.display =
    nav.style.display === "flex" ? "none" : "flex";
}

/* ============================================================
   API CLIENT
   ============================================================ */

async function api(url, options = {}) {
  const headers = {
    Accept: "application/json",
    ...(options.body instanceof FormData
      ? {}
      : { "Content-Type": "application/json" }),
    ...(options.headers || {})
  };

  const response = await fetch(url, {
    credentials: "same-origin",
    ...options,
    headers
  });

  if (response.status === 204) {
    if (!response.ok) throw new Error("Request failed.");
    return {};
  }

  const contentType = response.headers.get("content-type") || "";

  let data;

  if (contentType.includes("application/json")) {
    data = await response.json().catch(() => ({}));
  } else {
    data = await response.text().catch(() => "");
  }

  if (!response.ok) {
    let message = "Request failed. Please try again.";

    if (data && typeof data === "object") {
      message =
        data.detail ||
        data.message ||
        data.error ||
        firstValidationError(data) ||
        message;
    } else if (typeof data === "string" && data.trim()) {
      message = data.slice(0, 250);
    }

    throw new Error(message);
  }

  return data;
}

function firstValidationError(data) {
  if (!data || typeof data !== "object") return "";

  for (const [field, value] of Object.entries(data)) {
    if (Array.isArray(value) && value.length) {
      return `${field}: ${value[0]}`;
    }

    if (typeof value === "string") {
      return `${field}: ${value}`;
    }
  }

  return "";
}

function listFromResponse(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.results)) return data.results;
  return [];
}

async function getCsrf() {
  try {
    await api(CONFIG.csrfUrl);
  } catch (error) {
    console.warn("CSRF initialization failed:", error.message);
  }
}

/* ============================================================
   INITIALIZATION
   ============================================================ */

async function init() {
  await getCsrf();

  const jobs = [
    loadCategories(),
    loadProducts(),
    loadSellers(),
    loadMe(),
    loadAdverts()
  ];

  const results = await Promise.allSettled(jobs);

  results.forEach((result, index) => {
    if (result.status === "rejected") {
      console.error(
        `Storefront initialization task ${index + 1} failed:`,
        result.reason
      );
    }
  });

  updateCounts();
}

document.addEventListener("DOMContentLoaded", () => {
  init().catch(error => {
    console.error("Storefront initialization failed:", error);
    toast("Some marketplace content could not load.");
  });
});

/* ============================================================
   CATEGORIES
   ============================================================ */

async function loadCategories() {
  const container = $("categories");
  if (!container) return;

  const data = await api(CONFIG.categoriesUrl);
  state.categories = listFromResponse(data);

  const icons = [
    "🛍️", "📱", "💻", "👕", "🏠", "🎮",
    "🚗", "💄", "⚽", "📚", "🔧", "🎁"
  ];

  container.innerHTML = state.categories
    .slice(0, 12)
    .map((category, index) => `
      <button
        type="button"
        class="category-card"
        onclick="filterCategory(${Number(category.id)})"
      >
        <span class="emoji">${icons[index % icons.length]}</span>
        <h4>${esc(category.name)}</h4>
      </button>
    `)
    .join("");

  if (!state.categories.length) {
    container.innerHTML =
      '<p class="loading">Categories will appear here.</p>';
  }
}

/* ============================================================
   PRODUCTS, SEARCH, FILTERING AND SORTING
   ============================================================ */

async function loadProducts(search = state.search) {
  if (state.loadingProducts) return;

  state.loadingProducts = true;
  state.search = search || "";

  const sort = $("sortSelect")?.value || "-created_at";
  const params = new URLSearchParams();

  params.set("ordering", sort);

  if (state.search.trim()) {
    params.set("search", state.search.trim());
  }

  if (state.selectedCategory !== null) {
    params.set("category", String(state.selectedCategory));
  }

  const grid = $("productGrid");

  if (grid) {
    grid.setAttribute("aria-busy", "true");
    grid.innerHTML = '<p class="loading" role="status">Loading products…</p>';
  }

  try {
    const data = await api(CONFIG.productsUrl + "?" + params.toString());
    state.products = listFromResponse(data);
    renderProducts();
    const resultText = $("resultText");
    if (resultText) {
      resultText.textContent = state.search.trim()
        ? state.products.length + ' results for "' + state.search.trim() + '"'
        : "Fresh listings from Enock sellers.";
    }
    if (grid) grid.setAttribute("aria-busy", "false");
  } catch (error) {
    if (grid) {
      grid.setAttribute("aria-busy", "false");
      grid.innerHTML = '<div class="loading" role="alert"><p>Products could not be loaded. Check your connection and try again.</p><button type="button" class="primary" onclick="loadProducts()">Try again</button></div>';
    }
    const resultText = $("resultText");
    if (resultText) resultText.textContent = "Catalogue temporarily unavailable.";
  } finally {
    state.loadingProducts = false;
  }
}

function renderProducts() {
  const grid = $("productGrid");
  if (!grid) return;

  if (!state.products.length) {
    grid.innerHTML = '<div class="loading" role="status">No products found. Try another search or clear the category filter.</div>';
    return;
  }

  grid.innerHTML = state.products.map(product => {
    const id = Number(product.id);
    const liked = state.wishlist.includes(id);
    const stock = Number(product.stock_quantity || 0);
    const imageUrl = product.primary_image_url || product.image || "";
    const sellerLabel = product.seller_name || "Enock Shopping";
    const categoryLabel = product.category_name || "Marketplace";
    return `
      <article class="product-card">
        <div class="product-image">
          <button type="button" class="product-image-trigger" aria-label="View ${esc(product.name)} details" onclick="openProduct(${id})" style="width:100%;height:100%;padding:0;border:0;background:transparent;cursor:pointer;">
            ${imageUrl ? `<img src="${esc(imageUrl)}" alt="${esc(product.name)}" loading="lazy" decoding="async">` : '<span class="product-image-placeholder" aria-hidden="true">🛍️</span>'}
          </button>
        </div>
        <div class="product-info">
          <span class="product-category">${esc(categoryLabel)}</span>
          <h3 class="product-name">${esc(product.name)}</h3>
          <div class="seller-line">${esc(sellerLabel)}${product.seller_verified ? '<span class="verified">✓ Verified seller</span>' : ""}</div>
          <div class="product-price">${money(product.price, product.currency || "UGX")}</div>
          <div class="product-rating">${Number(product.review_count || 0) > 0 ? "★ " + Number(product.average_rating).toFixed(1) + " / 5 · " + Number(product.review_count) + " verified reviews" : "No verified reviews yet"}</div>
          <p class="modal-note">${stock > 0 ? stock + " available" : "Currently out of stock"}</p>
          <div class="product-actions">
            <button type="button" onclick="openProduct(${id})">View details</button>
            <button type="button" onclick="addCart(${id})" ${stock < 1 ? "disabled" : ""}>Add to cart</button>
          </div>
          <button type="button" class="heart" aria-label="${liked ? "Remove from wishlist" : "Add to wishlist"}" aria-pressed="${liked}" onclick="toggleWish(${id})">${liked ? "♥" : "♡"}</button>
        </div>
      </article>
    `;
  }).join("");
}
async function filterCategory(id) {
  state.selectedCategory = Number(id);
  go("market");
  await loadProducts();
}

async function clearCategoryFilter() {
  state.selectedCategory = null;
  await loadProducts();
}

async function searchProducts(query) {
  state.search = String(query || "").trim();
  go("market");
  await loadProducts();
}

function handleSearchSubmit(event) {
  event.preventDefault();

  const field =
    $("searchInput") ||
    $("search") ||
    document.querySelector('[name="search"]');

  searchProducts(field?.value || "");
}

const sortSelect = $("sortSelect");

if (sortSelect) {
  sortSelect.addEventListener("change", () => {
    loadProducts().catch(error => toast(error.message));
  });
}

/* ============================================================
   PRODUCT DETAILS
   ============================================================ */

function openProduct(id) {
  const product = state.products.find(
    item => Number(item.id) === Number(id)
  );

  if (!product) {
    toast("Product details are not available.");
    return;
  }

  showModal(`
    <div class="product-detail">
      <div class="product-img"
           style="height:260px;border-radius:15px">
        ${(product.primary_image_url || product.image)
          ? `<img src="${esc(product.primary_image_url || product.image)}"
                  alt="${esc(product.name)}" loading="lazy" decoding="async">`
          : "🛍️"}
      </div>

      <h2>${esc(product.name)}</h2>
      <p class="product-rating">${Number(product.review_count || 0) > 0 ? "★ " + Number(product.average_rating).toFixed(1) + " / 5 · " + Number(product.review_count) + " verified reviews" : "No verified reviews yet"}</p>

      <div class="seller-line">
        ${esc(product.seller_name || "Enock Shopping")}
        ${product.seller_verified
          ? '<span class="verified">✓ Verified seller</span>'
          : ""}
      </div>

      <div class="price">
        ${money(product.price, product.currency || "UGX")}
      </div>

      <p>${esc(product.description || "No description provided.")}</p>

      <p class="modal-note">
        SKU: ${esc(product.sku || "Not specified")}
        · ${Number(product.stock_quantity || 0)} available
        · Category: ${esc(product.category_name || "General")}
      </p>

      <button
        type="button"
        class="primary"
        onclick="addCart(${Number(product.id)});hideModal()"
      >
        Add to cart
      </button>
    </div>
  `);
}

/* ============================================================
   WISHLIST
   ============================================================ */

function toggleWish(id) {
  id = Number(id);

  const index = state.wishlist.indexOf(id);

  if (index >= 0) {
    state.wishlist.splice(index, 1);
    toast("Removed from wishlist.");
  } else {
    state.wishlist.push(id);
    toast("Added to wishlist.");
  }

  save();
  renderProducts();
}

function openWishlist() {
  const products = state.products.filter(product =>
    state.wishlist.includes(Number(product.id))
  );

  showModal(`
    <h2>Your wishlist</h2>

    ${products.length
      ? products.map(product => `
        <div class="cart-item">
          <div style="font-size:30px">♡</div>
          <div>
            <b>${esc(product.name)}</b>
            <p class="modal-note">
              ${money(product.price, product.currency || "UGX")}
            </p>
          </div>
          <button
            type="button"
            class="primary"
            onclick="addCart(${Number(product.id)})"
          >Add</button>
        </div>
      `).join("")
      : '<p class="modal-note">Your wishlist is empty, or its products have not loaded yet.</p>'}
  `);
}

/*
 * Page-level wishlist adapters used by wishlist.html.
 * Wishlist membership is kept in this browser; product details are
 * refreshed from the public catalogue before rendering.
 */
async function loadWishlist() {
  if (!state.products.length) {
    await loadProducts();
  }

  return state.products.filter(product =>
    state.wishlist.includes(Number(product.id))
  );
}

async function removeFromWishlist(productId) {
  const id = Number(productId);
  const before = state.wishlist.length;
  state.wishlist = state.wishlist.filter(savedId => Number(savedId) !== id);

  if (state.wishlist.length === before) {
    return { ok: false, message: "This product was not in your saved list." };
  }

  save();
  renderProducts();
  return { ok: true };
}

async function clearWishlist() {
  state.wishlist = [];
  save();
  renderProducts();
  return { ok: true };
}

async function addToCart(product) {
  const productId = Number(
    product && typeof product === "object" ? product.id ?? product.product_id : product
  );
  const existing = state.cart.find(item => Number(item.product_id) === productId);
  const previousQuantity = existing ? Number(existing.quantity) : 0;

  addCart(productId);

  const updated = state.cart.find(item => Number(item.product_id) === productId);
  return {
    ok: Boolean(updated && Number(updated.quantity) > previousQuantity)
  };
}

/* ============================================================
   CART
   ============================================================ */

function addCart(id) {
  id = Number(id);

  const product = state.products.find(
    item => Number(item.id) === id
  );

  if (!product) {
    toast("Product not found. Reload the marketplace.");
    return;
  }

  const stock = Number(product.stock_quantity || 0);

  if (stock < 1) {
    toast("This product is out of stock.");
    return;
  }

  const item = state.cart.find(
    cartItem => Number(cartItem.product_id) === id
  );

  if (item) {
    if (Number(item.quantity) >= stock) {
      toast("You have reached the available stock limit.");
      return;
    }

    item.quantity = Number(item.quantity) + 1;
  } else {
    state.cart.push({
      product_id: id,
      quantity: 1,
      name: product.name,
      price: product.price,
      currency: product.currency || "UGX",
      image: product.image || "",
      seller_id: product.seller || null
    });
  }

  save();
  toast("Added to your cart.");
}

function changeQty(id, delta) {
  id = Number(id);

  const index = state.cart.findIndex(
    item => Number(item.product_id) === id
  );

  if (index < 0) return;

  const item = state.cart[index];
  const product = state.products.find(
    p => Number(p.id) === id
  );

  if (!product) {
    toast("Product details are unavailable. Reload the marketplace.");
    return;
  }

  const next = Number(item.quantity) + Number(delta);
  const stock = Number(product.stock_quantity || 0);

  if (next > stock) {
    toast("Not enough stock available.");
    return;
  }

  if (next < 1) {
    state.cart.splice(index, 1);
  } else {
    item.quantity = next;
  }

  save();
  openCart();
}

function removeFromCart(id) {
  state.cart = state.cart.filter(
    item => Number(item.product_id) !== Number(id)
  );

  save();
  openCart();
}

function cartTotal() {
  return state.cart.reduce(
    (total, item) =>
      total + Number(item.price || 0) * Number(item.quantity || 0),
    0
  );
}

function openCart() {
  const currencies = [
    ...new Set(state.cart.map(item => item.currency || "UGX"))
  ];

  const mixedCurrencies = currencies.length > 1;

  showModal(`
    <h2>Your cart</h2>

    ${state.cart.length
      ? state.cart.map(item => `
        <div class="cart-item">
          <div>
            ${item.image
              ? `<img src="${esc(item.image)}"
                      alt=""
                      style="width:55px;height:55px;object-fit:cover;border-radius:9px">`
              : "🛍️"}
          </div>

          <div>
            <b>${esc(item.name)}</b>
            <p class="modal-note">
              ${money(item.price, item.currency || "UGX")}
            </p>

            <div class="cart-qty">
              <button type="button"
                      onclick="changeQty(${Number(item.product_id)},-1)">−</button>
              <span>${Number(item.quantity)}</span>
              <button type="button"
                      onclick="changeQty(${Number(item.product_id)},1)">+</button>
            </div>

            <button type="button"
                    onclick="removeFromCart(${Number(item.product_id)})">
              Remove
            </button>
          </div>

          <b>
            ${money(
              Number(item.price) * Number(item.quantity),
              item.currency || "UGX"
            )}
          </b>
        </div>
      `).join("") : '<p class="modal-note">Your cart is empty.</p>'}

    ${state.cart.length ? `
      <div class="total-row">
        <span>Total</span>
        <span>
          ${mixedCurrencies
            ? "See item totals above; currencies differ"
            : money(cartTotal(), currencies[0] || "UGX")}
        </span>
      </div>

      <button
        type="button"
        class="primary"
        style="width:100%"
        onclick="openCheckout()"
        ${mixedCurrencies ? "disabled" : ""}
      >
        Checkout
      </button>

      ${mixedCurrencies
        ? '<p class="modal-note">Remove items in other currencies before checkout.</p>'
        : ""}
    ` : ""}
  `);
}

/* ============================================================
   CHECKOUT AND ORDER SUBMISSION
   ============================================================ */

function checkoutSellerIds() {
  return [...new Set(state.cart.map(item => {
    const current = state.products.find(product => Number(product.id) === Number(item.product_id));
    return Number(item.seller_id ?? current?.seller ?? 0);
  }).filter(id => Number.isInteger(id) && id > 0))];
}

function checkoutItems() {
  return state.cart.map(item => ({
    product_id: Number(item.product_id),
    quantity: Number(item.quantity)
  }));
}

function openCheckout() {
  // Every checkout session starts with fresh delivery evidence.
  window.checkoutDeliveryQuoteReferences = [];
  window.checkoutManualAssessmentIds = [];
  window.checkoutManualAssessmentRequestIds = [];
  if (!state.cart.length) {
    toast("Your cart is empty.");
    return;
  }
  if (!state.user) {
    openAccount("login");
    toast("Please sign in before checkout.");
    return;
  }
  const currencies = [...new Set(state.cart.map(item => item.currency || "UGX"))];
  if (currencies.length > 1) {
    toast("Your cart contains different currencies.");
    return;
  }
  const sellerCount = checkoutSellerIds().length;
  showModal(`
    <h2>Secure checkout</h2>
    <p class="modal-note">Ordering as <b>${esc(state.user.email || state.user.username || "")}</b>.</p>
    <div class="cart-item"><div><b>${state.cart.length} cart line(s)</b><p class="modal-note">Items subtotal (server recalculates): ${money(cartTotal(), currencies[0] || "UGX")}</p></div></div>
    <form class="form" onsubmit="submitCheckout(event)">
      <label for="shipAddress">Full delivery address</label>
      <textarea id="shipAddress" required maxlength="500" onchange="invalidateCheckoutDelivery()" placeholder="House, road, area and delivery instructions"></textarea>
      <label for="shipCountry">Country</label>
      <input id="shipCountry" required maxlength="100" value="${esc(state.user.country || "Uganda")}">
      <label for="shipTown">Town / City</label>
      <input id="shipTown" required maxlength="120" onchange="invalidateCheckoutDelivery()" placeholder="e.g. Kampala">
      <label for="shipDistrict">District</label>
      <input id="shipDistrict" required maxlength="120" onchange="invalidateCheckoutDelivery()" placeholder="e.g. Kampala">
      ${sellerCount ? `
        <section class="checkout-delivery-quotes">
          <h3>Seller delivery prices</h3>
          <p class="modal-note">This order contains ${sellerCount} marketplace seller(s). Give permission to use your current GPS pin to request a road-route quote for each seller. Your pin is saved only with your explicit action.</p>
          <button type="button" class="secondary" id="quoteDeliveryButton" onclick="requestCheckoutQuotes()">Use my GPS pin and calculate delivery</button>
          <button type="button" class="secondary" id="manualAssessmentButton" onclick="requestManualCheckoutAssessments()">Request manual-address delivery assessment</button>
          <button type="button" class="secondary" id="refreshManualAssessmentButton" onclick="refreshManualCheckoutAssessments()">Check manual assessment status</button>
          <div id="deliveryQuoteStatus" class="modal-note" role="status" aria-live="polite">Choose GPS quotes or request a Logistics assessment for each seller. Orders cannot proceed until every seller's fee is accepted.</div>
          <div id="manualAssessmentStatus" aria-live="polite"></div>
        </section>` : `
        <p class="modal-note">This cart contains only Enock Shopping-owned products; no seller delivery quote is required.</p>`}
      <label for="paymentMethod">Payment method</label>
      <select id="paymentMethod" required><option value="cash_on_delivery">Cash on delivery (unpaid until collected and reconciled)</option></select>
      <button class="primary" id="submitCheckoutButton" type="submit" ${sellerCount ? "disabled" : ""}>Place COD order</button>
      <p class="modal-note">Mobile money and card remain unavailable until provider confirmation is implemented. Delivery charges are calculated by the server, never entered by the browser.</p>
    </form>
  `);
}

async function requestCheckoutQuotes() {
  const button = $("quoteDeliveryButton");
  const statusNode = $("deliveryQuoteStatus");
  const address = $("shipAddress")?.value.trim();
  const town = $("shipTown")?.value.trim();
  const district = $("shipDistrict")?.value.trim();
  if (!address || !town || !district) {
    toast("Enter your full delivery address, town and district first.");
    $("shipAddress")?.focus();
    return;
  }
  if (!navigator.geolocation) {
    toast("This browser does not provide GPS location. Seller delivery needs a verified manual assessment.");
    return;
  }
  window.checkoutDeliveryQuoteReferences = [];
  window.checkoutManualAssessmentIds = [];
  window.checkoutManualAssessmentRequestIds = [];
  const submitButton = $("submitCheckoutButton");
  if (submitButton) submitButton.disabled = true;
  if (button) button.disabled = true;
  if (statusNode) statusNode.textContent = "Requesting your GPS permission…";
  try {
    const position = await new Promise((resolve, reject) => navigator.geolocation.getCurrentPosition(resolve, reject, {
      enableHighAccuracy: true, timeout: 15000, maximumAge: 0
    }));
    const location = await api("/api/shipping/delivery-locations/", {
      method: "POST",
      headers: { "X-CSRFToken": csrf() },
      body: JSON.stringify({
        label: "Checkout delivery",
        address: address + ", " + town + ", " + district,
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
        gps_consent: true
      })
    });
    const references = [];
    const sellerIds = checkoutSellerIds();
    for (const sellerId of sellerIds) {
      const quote = await api("/api/shipping/delivery-quotes/", {
        method: "POST",
        headers: { "X-CSRFToken": csrf() },
        body: JSON.stringify({ seller_id: sellerId, delivery_location_id: location.id })
      });
      references.push(quote.quote_reference);
    }
    window.checkoutDeliveryQuoteReferences = references;
    window.checkoutManualAssessmentIds = [];
    window.checkoutManualAssessmentRequestIds = [];
    if (statusNode) statusNode.textContent = "Delivery price(s) calculated for all " + sellerIds.length + " seller(s). Total delivery fees will be recalculated and validated by the server at order placement.";
    const submit = $("submitCheckoutButton");
    if (submit) submit.disabled = false;
  } catch (error) {
    window.checkoutDeliveryQuoteReferences = [];
    window.checkoutManualAssessmentIds = [];
    window.checkoutManualAssessmentRequestIds = [];
    if (statusNode) statusNode.textContent = error.message || "Delivery quote could not be calculated. No order was placed.";
    toast(error.message || "Unable to calculate delivery.");
  } finally {
    if (button) button.disabled = false;
  }
}

function invalidateCheckoutDelivery() {
  window.checkoutDeliveryQuoteReferences = [];
  window.checkoutManualAssessmentIds = [];
  window.checkoutManualAssessmentRequestIds = [];
  const submit = $("submitCheckoutButton");
  if (submit && checkoutSellerIds().length) submit.disabled = true;
  const statusNode = $("deliveryQuoteStatus");
  if (statusNode && checkoutSellerIds().length) statusNode.textContent = "Delivery address changed. Request fresh quotes or assessments for every seller.";
  const manualNode = $("manualAssessmentStatus");
  if (manualNode) manualNode.innerHTML = "";
}

async function requestManualCheckoutAssessments() {
  const button = $("manualAssessmentButton");
  const statusNode = $("deliveryQuoteStatus");
  const address = $("shipAddress")?.value.trim();
  const town = $("shipTown")?.value.trim();
  const district = $("shipDistrict")?.value.trim();
  if (!address || !town || !district) {
    toast("Enter your full delivery address, town and district first.");
    return;
  }
  window.checkoutDeliveryQuoteReferences = [];
  window.checkoutManualAssessmentIds = [];
  window.checkoutManualAssessmentRequestIds = [];
  const submitButton = $("submitCheckoutButton");
  if (submitButton) submitButton.disabled = true;
  if (button) button.disabled = true;
  if (statusNode) statusNode.textContent = "Submitting a manual delivery assessment request for each seller…";
  try {
    const location = await api("/api/shipping/delivery-locations/", {
      method: "POST",
      headers: { "X-CSRFToken": csrf() },
      body: JSON.stringify({
        label: "Checkout manual delivery",
        address: address + ", " + town + ", " + district,
        gps_consent: false
      })
    });
    const ids = checkoutSellerIds();
    const requests = [];
    window.checkoutManualAssessmentRequestIds = [];
    for (const sellerId of ids) {
      const result = await api("/api/shipping/manual-delivery-assessments/", {
        method: "POST",
        headers: { "X-CSRFToken": csrf() },
        body: JSON.stringify({ seller_id: sellerId, delivery_location_id: location.id })
      });
      requests.push(result.assessment_id);
      window.checkoutManualAssessmentRequestIds = [...requests];
    }
    window.checkoutManualAssessmentRequestIds = requests;
    window.checkoutManualAssessmentIds = [];
    window.checkoutDeliveryQuoteReferences = [];
    if (statusNode) statusNode.textContent = "Requests submitted. Logistics must review each seller's delivery fee. No distance or price is assumed.";
    await refreshManualCheckoutAssessments();
  } catch (error) {
    window.checkoutManualAssessmentIds = [];
    window.checkoutManualAssessmentRequestIds = [];
    if (statusNode) statusNode.textContent = error.message || "Manual assessment request failed.";
    toast(error.message || "Unable to request manual delivery assessment.");
  } finally {
    if (button) button.disabled = false;
  }
}

async function refreshManualCheckoutAssessments() {
  const statusNode = $("manualAssessmentStatus");
  if (!statusNode) return;
  try {
    const records = await api("/api/shipping/manual-delivery-assessments/");
    const selected = new Set(window.checkoutManualAssessmentRequestIds || []);
    const mine = (Array.isArray(records) ? records : []).filter(item => selected.has(Number(item.assessment_id)));
    if (!mine.length) {
      statusNode.textContent = "No manual assessment requests have been submitted in this checkout session.";
      return;
    }
    statusNode.innerHTML = mine.map(item => {
      const fee = item.delivery_fee && item.currency ? money(Number(item.delivery_fee), item.currency) : "Fee pending";
      const accepted = Boolean(item.accepted);
      const expired = item.expires_at ? new Date(item.expires_at).getTime() <= Date.now() : false;
      const canAccept = item.status === "approved" && !accepted && !expired;
      return `<div class="cart-item"><div><b>${esc(item.seller_name || ("Seller " + item.seller_id))}</b><p>${esc(item.status)} · ${esc(fee)}</p><p class="modal-note">${esc(item.decision_note || "Awaiting Logistics review.")}</p>${canAccept ? `<button type="button" class="secondary" onclick="acceptManualCheckoutAssessment(${Number(item.assessment_id)})">Accept this delivery fee</button>` : accepted ? '<span>Fee accepted</span>' : expired ? '<span>Assessment expired; request a new one.</span>' : ""}</div></div>`;
    }).join("");
    const allAccepted = mine.length === checkoutSellerIds().length && mine.every(item => item.status === "approved" && item.accepted && item.expires_at && new Date(item.expires_at).getTime() > Date.now());
    const submit = $("submitCheckoutButton");
    if (submit) submit.disabled = !allAccepted;
    window.checkoutManualAssessmentIds = allAccepted ? mine.map(item => Number(item.assessment_id)) : [];
    if (allAccepted) {
      if ($("deliveryQuoteStatus")) $("deliveryQuoteStatus").textContent = "Every seller's manual delivery fee has been accepted. The server will revalidate the assessments at checkout.";
    }
  } catch (error) {
    statusNode.textContent = error.message || "Could not refresh assessment status.";
  }
}

async function acceptManualCheckoutAssessment(assessmentId) {
  try {
    await api("/api/shipping/manual-delivery-assessments/" + encodeURIComponent(assessmentId) + "/accept/", {
      method: "POST",
      headers: { "X-CSRFToken": csrf() },
      body: JSON.stringify({})
    });
    await refreshManualCheckoutAssessments();
  } catch (error) {
    toast(error.message || "Could not accept this delivery fee.");
  }
}

async function submitCheckout(event) {
  event.preventDefault();
  const address = $("shipAddress")?.value.trim();
  const country = $("shipCountry")?.value.trim();
  const town = $("shipTown")?.value.trim();
  const district = $("shipDistrict")?.value.trim();
  const sellerIds = checkoutSellerIds();
  const references = window.checkoutDeliveryQuoteReferences || [];
  const manualIds = window.checkoutManualAssessmentIds || [];
  if (!address || !country || !town || !district) {
    toast("Complete your delivery address, town and district.");
    return;
  }
  if (sellerIds.length && references.length !== sellerIds.length && manualIds.length !== sellerIds.length) {
    toast("Obtain and accept a delivery quote or Logistics assessment for every marketplace seller first.");
    return;
  }
  const button = $("submitCheckoutButton");
  if (button) button.disabled = true;
  try {
    const order = await api(CONFIG.checkoutUrl, {
      method: "POST",
      headers: { "X-CSRFToken": csrf() },
      body: JSON.stringify({
        items: checkoutItems(),
        shipping_address: address + ", " + town + ", " + district,
        shipping_country: country,
        payment_method: "cash_on_delivery",
        delivery_quote_references: references,
        manual_delivery_assessment_ids: manualIds
      })
    });
    if (!order || !order.id) throw new Error("The server did not return a confirmed order number. Your cart has been kept.");
    state.cart = [];
    save();
    window.checkoutDeliveryQuoteReferences = [];
    window.checkoutManualAssessmentIds = [];
    window.checkoutManualAssessmentRequestIds = [];
    hideModal();
    toast("COD order placed. Payment is still due on delivery.");
    window.location.href = "/orders/" + encodeURIComponent(order.id) + "/";
  } catch (error) {
    toast(error.message || "Order could not be placed. Your cart has been kept.");
    if (button) button.disabled = false;
  }
}

/* ============================================================
   ACCOUNT, LOGIN, REGISTRATION AND LOGOUT
   ============================================================ */

async function loadMe() {
  try {
    const user = await api(CONFIG.meUrl);

    state.user = user && (user.id || user.email || user.username)
      ? user
      : null;
    syncShoppingOwner(state.user);
  } catch {
    state.user = null;
  }
}

function openAccount(mode = "login") {
  if (state.user) {
    showModal(`
      <h2>Your Enock account</h2>

      <p>
        <b>${esc(state.user.first_name || state.user.username || "Customer")}</b>
        <br>${esc(state.user.email || "")}
      </p>

      <p class="modal-note">
        Country: ${esc(state.user.country || "Not set")}
        · Currency: ${esc(state.user.currency || "UGX")}
      </p>

      <button type="button"
              class="primary"
              onclick="hideModal();openOrders()">
        View orders
      </button>

      <button type="button"
              onclick="openSellerDashboard()">
        Seller Center
      </button>

      <button type="button"
              onclick="doLogout()">
        Sign out
      </button>
    `);

    return;
  }

  const registering = mode === "register";

  showModal(`
    <h2>${registering ? "Create your account" : "Welcome to Enock"}</h2>

    <form class="form" onsubmit="${
      registering ? "doRegister(event)" : "doLogin(event)"
    }">
      <label for="authEmail">Email address</label>
      <input id="authEmail"
             name="email"
             type="email"
             autocomplete="email"
             required>

      ${registering ? `
        <label for="authName">Full name</label>
        <input id="authName"
               name="name"
               autocomplete="name"
               maxlength="150"
               required>
      ` : ""}

      <label for="authPassword">Password</label>
      <input id="authPassword"
             name="password"
             type="password"
             autocomplete="${registering ? "new-password" : "current-password"}"
             required
             minlength="8">

      <button class="primary" type="submit">
        ${registering ? "Create account" : "Sign in"}
      </button>
    </form>

    <button type="button"
            onclick="openAccount('${registering ? "login" : "register"}')">
      ${registering
        ? "Already have an account? Sign in"
        : "New to Enock? Create an account"}
    </button>

    <p class="modal-note">
      By continuing, you agree to Enock marketplace terms and policies.
    </p>
  `);
}

async function doLogin(event) {
  if (event) event.preventDefault();

  try {
    const user = await api(CONFIG.loginUrl, {
      method: "POST",
      headers: { "X-CSRFToken": csrf() },
      body: JSON.stringify({
        identifier: $("authEmail").value.trim(),
        password: $("authPassword").value
      })
    });

    state.user = user;
    syncShoppingOwner(state.user);
    hideModal();
    updateCounts();
    toast("Welcome back.");
  } catch (error) {
    toast(error.message);
  }
}

async function doRegister(event) {
  if (event) event.preventDefault();

  try {
    const user = await api(CONFIG.registerUrl, {
      method: "POST",
      headers: { "X-CSRFToken": csrf() },
      body: JSON.stringify({
        email: $("authEmail").value.trim(),
        name: $("authName").value.trim(),
        password: $("authPassword").value
      })
    });

    state.user = user;
    syncShoppingOwner(state.user);
    hideModal();
    toast("Account created.");
  } catch (error) {
    toast(error.message);
  }
}

async function doLogout() {
  try {
    await api(CONFIG.logoutUrl, {
      method: "POST",
      headers: { "X-CSRFToken": csrf() },
      body: JSON.stringify({})
    });

    state.user = null;
    syncShoppingOwner(null);
    hideModal();
    toast("Signed out.");
  } catch (error) {
    toast(error.message);
  }
}

/* ============================================================
   CUSTOMER ORDERS
   ============================================================ */

async function loadOrdersPage() {
  const container = $("pageContent");
  if (!container) return;
  container.setAttribute("aria-busy", "true");
  container.innerHTML = '<p class="loading" role="status">Loading your orders…</p>';

  try {
    const data = await api(CONFIG.ordersUrl);
    const orders = listFromResponse(data);
    if (!orders.length) {
      container.innerHTML = `
        <div class="empty-state">
          <h2>No orders yet</h2>
          <p>Your Enock Shopping purchases and delivery updates will appear here.</p>
          <a class="primary" href="/marketplace/">Explore the marketplace</a>
        </div>`;
      container.setAttribute("aria-busy", "false");
      return;
    }

    container.innerHTML = orders.map(order => {
      const id = encodeURIComponent(String(order.id));
      const created = order.created_at
        ? new Date(order.created_at).toLocaleString()
        : "Date unavailable";
      const shipment = order.shipment_summary || null;
      const shipmentLine = shipment
        ? `<p class="modal-note">Delivery: ${esc(shipment.status_display || shipment.status || "Pending")}
            ${shipment.tracking_number ? " · " + esc(shipment.tracking_number) : ""}</p>`
        : '<p class="modal-note">Shipment details will appear when fulfilment begins.</p>';
      return `
        <article class="order-list-card" style="padding:18px;margin:12px 0;border:1px solid #e7eaf2;border-radius:14px;background:#fff;">
          <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;">
            <strong>Order #${esc(order.id)}</strong>
            <span>${esc(order.status || "Processing")}</span>
          </div>
          <p class="modal-note">${esc(created)} · ${money(order.total, order.currency || "UGX")}</p>
          ${shipmentLine}
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;">
            <a class="primary" href="/orders/${id}/">View order details</a>
            ${shipment?.tracking_number ? '<a class="secondary" href="/tracking/?order=' + id + '">Track delivery</a>' : ""}
          </div>
        </article>`;
    }).join("");
    container.setAttribute("aria-busy", "false");
  } catch (error) {
    container.setAttribute("aria-busy", "false");
    container.innerHTML = `
      <div class="empty-state">
        <h2>We couldn't load your orders</h2>
        <p>${esc(error.message || "Please sign in and try again.")}</p>
        <div style="display:flex;gap:10px;flex-wrap:wrap;justify-content:center;">
          <button class="primary" type="button" onclick="loadOrdersPage()">Try again</button>
          <a href="/account/">Go to your account</a>
        </div>
      </div>`;
  }
}

async function loadOrderDetail(orderId) {
  // The API session is authoritative; do not depend on the asynchronous
  // storefront profile bootstrap having completed before this page loads.
  const id = encodeURIComponent(String(orderId || "").trim());
  if (!id || id === "undefined") {
    throw new Error("A valid order number is required.");
  }
  return api(`${CONFIG.ordersUrl}${id}/`);
}

async function loadTrackingOrder(orderNumber) {
  const raw = String(orderNumber || "").trim();
  if (!/^\\d{1,12}$/.test(raw)) {
    throw new Error("Enter the numeric order number shown in your Enock Shopping account.");
  }
  const order = await api(`${CONFIG.ordersUrl}${encodeURIComponent(raw)}/`);
  if (!order || !order.id) throw new Error("That order could not be found in your account.");
  const shipment = order.shipment_summary || null;
  const legs = Array.isArray(order.delivery_legs) ? order.delivery_legs : [];
  const methods = [...new Set(legs.map(leg =>
    leg.delivery_method === "manual_address_assessment" ? "Manual-address delivery" :
    leg.delivery_method === "gps_road_route" ? "GPS road-route delivery" : "Seller delivery"
  ))];
  return {
    ...order,
    status: shipment?.status || order.status || "pending",
    destination: order.shipping_country || "Not provided",
    delivery_address: order.shipping_address || "Address unavailable",
    estimated_delivery: shipment?.estimated_delivery || "",
    shipment_summary: shipment,
    delivery_method: methods.join(", ") || "Platform fulfilment",
  };
}

async function openOrders() {
  if (!state.user) {
    openAccount("login");
    return;
  }

  try {
    const data = await api(CONFIG.ordersUrl);
    const orders = listFromResponse(data);

    showModal(`
      <h2>Your orders</h2>

      ${orders.length
        ? orders.map(order => `
          <div class="cart-item">
            <div>📦</div>
            <div>
              <b>Order #${esc(order.id)}</b>
              <p class="modal-note">
                ${esc(order.created_at
                  ? new Date(order.created_at).toLocaleString()
                  : "Date unavailable")}
                · ${esc(order.status || "Processing")}
                · ${money(order.total, order.currency || "UGX")}
              </p>
            </div>
          </div>
        `).join("")
        : '<p class="modal-note">No orders yet.</p>'}
    `);
  } catch (error) {
    toast(error.message);
  }
}

/* ============================================================
   SELLER CENTER
   ============================================================ */

async function openSellerDashboard() {
  if (!state.user) {
    openAccount("login");
    return;
  }

  try {
    const data = await api(CONFIG.sellerDashboardUrl);
    const metrics = data.metrics || {};
    const seller = data.seller || {};
    const products = Array.isArray(data.products) ? data.products : [];

    showModal(`
      <h2>Seller Center</h2>

      <div class="stats">
        <div><b>${Number(metrics.products || 0)}</b><small>Products</small></div>
        <div><b>${Number(metrics.orders || 0)}</b><small>Orders</small></div>
        <div><b>${Number(metrics.stock_units || 0)}</b><small>Stock units</small></div>
      </div>

      <p class="modal-note">
        Store: ${esc(seller.store_name || "Seller profile")}
        · ${esc(seller.country || "")}
      </p>

      <h3>Your catalog</h3>

      ${products.length
        ? products.map(product => `
          <div class="cart-item">
            <div>
              <b>${esc(product.name)}</b>
              <p class="modal-note">
                ${money(product.price, product.currency || "UGX")}
              </p>
            </div>
            <span>${Number(product.stock_quantity || 0)} in stock</span>
          </div>
        `).join("")
        : '<p class="modal-note">No products are listed yet.</p>'}

      <p>
        <a href="/seller-center/">Open full Seller Center</a>
      </p>

      <p>
        <a href="/advertising/">Manage advertising campaigns</a>
      </p>
    `);
  } catch (error) {
    toast(error.message);
  }
}

function openSell() {
  if (!state.user) {
    openAccount("login");
    toast("Sign in to start selling.");
    return;
  }

  showModal(`
    <h2>Sell on Enock</h2>

    <p>
      Individuals and businesses can apply to become marketplace sellers.
    </p>

    <form class="form" onsubmit="submitSellerApplication(event)">
      <label for="storeName">Store or seller name</label>
      <input id="storeName" required maxlength="150">

      <label for="sellerType">Seller type</label>
      <select id="sellerType" required>
        <option value="individual">Individual — C2C</option>
        <option value="business">Business — B2C</option>
        <option value="brand">Brand</option>
        <option value="professional">Professional / services</option>
      </select>

      <label for="storeDescription">Store description</label>
      <textarea id="storeDescription"
                maxlength="2000"
                required></textarea>

      <button class="primary" type="submit">
        Submit application
      </button>
    </form>
  `);
}

async function submitSellerApplication(event) {
  event.preventDefault();

  // Connect this form to your actual seller onboarding endpoint.
  // Do not show success until Django confirms the application.
  toast(
    "Seller application API is not configured yet. " +
    "Connect the form to your Django onboarding endpoint."
  );
}

/* ============================================================
   ADVERTISING
   ============================================================ */

async function loadAdverts() {
  if (!CONFIG.advertsUrl) return;

  try {
    const data = await api(CONFIG.advertsUrl);
    state.adverts = listFromResponse(data);
    renderAdverts();
  } catch (error) {
    console.warn("Advertising could not be loaded:", error.message);
  }
}

function renderAdverts() {
  const containers = [
    $("advertisingBanner"),
    $("sponsoredProducts"),
    $("marketplaceAdverts")
  ].filter(Boolean);

  if (!containers.length) return;

  const adverts = state.adverts.filter(advert =>
    advert.status === "approved" &&
    advert.is_paid !== false
  );

  containers.forEach(container => {
    container.innerHTML = adverts.map(advert => `
      <article class="sponsored-ad">
        <span class="ad-label">Sponsored</span>

        ${advert.image
          ? `<img src="${esc(advert.image)}"
                  alt="${esc(advert.title || "Sponsored advert")}"
                  loading="lazy">`
          : ""}

        <h3>${esc(advert.title || "Sponsored advert")}</h3>
        <p>${esc(advert.description || "")}</p>

        ${advert.destination_url
          ? `<a href="${esc(advert.destination_url)}"
                target="_blank"
                rel="noopener noreferrer"
                onclick="recordAdClick(${Number(advert.id)})">
                Learn more
             </a>`
          : ""}
      </article>
    `).join("");
  });
}

async function recordAdClick(id) {
  // Optional: configure a real click-tracking endpoint in Django.
  // Never increment trusted billing metrics solely in the browser.
  console.info("Advert clicked:", id);
}

/* ============================================================
   MULTI-TEMPLATE STOREFRONT HELPERS
   ============================================================ */

function initPage(page) {
  const el = $("pageContent");

  if (page === "marketplace") {
    loadProducts().catch(error => toast(error.message));
    return;
  }

  if (page === "login" || page === "register" || page === "tracking") return;
  if (page === "orders") {
    loadOrdersPage();
    return;
  }
  if (!el) return;

  const content = {
    sellers: `
      <p>Discover verified C2C and B2C stores.</p>
      <a class="primary" href="/seller-center/">Open Seller Center</a>
    `,

    cart: `
      <p>Your cart is managed through the Enock checkout flow.</p>
      <button class="primary" onclick="openCart()">View cart</button>
    `,

    wishlist: `
      <p>Your saved products will appear here.</p>
      <button class="primary" onclick="openWishlist()">View wishlist</button>
    `,

    account: `
      <p>Manage your profile, country, currency and account settings.</p>
      <button class="primary" onclick="openAccount()">Open account</button>
    `,

    orders: `
      <p>Your orders and delivery status appear here after sign-in.</p>
      <button class="primary" onclick="openOrders()">View orders</button>
    `,

    checkout: `
      <h2>Secure checkout</h2>
      <p>Review your cart and continue to checkout.</p>
      <button class="primary" onclick="openCheckout()">Continue</button>
    `,

    payment: `
      <h2>Payment methods</h2>
      <div class="feature-grid">
        <article><h3>MTN MoMo</h3><p>Requires provider integration.</p></article>
        <article><h3>Airtel Money</h3><p>Requires provider integration.</p></article>
        <article><h3>International cards</h3><p>Requires a payment processor.</p></article>
      </div>
    `,

    tracking: `
      <h2>Shipment tracking</h2>
      <p>Connect your shipping provider to enable live tracking.</p>
    `,

    seller_dashboard: `
      <h2>Seller Center</h2>
      <p>Manage products, inventory, orders and revenue.</p>
      <a href="/seller-center/">Open Seller Center</a>
    `,

    seller_products: `
      <h2>Your products</h2>
      <p>Manage your marketplace listings in Seller Center.</p>
      <a href="/seller-center/">Open Seller Center</a>
    `,

    seller_orders: `
      <h2>Seller orders</h2>
      <p>Review and process customer orders.</p>
      <a href="/seller-center/">Open Seller Center</a>
    `,

    returns: `
      <h2>Returns and refunds</h2>
      <p>Return requests and refund processing must be handled by Django.</p>
    `
  };

  el.innerHTML = content[page] || "<p>Page ready.</p>";
}

/* ============================================================
   GLOBAL HANDLERS USED BY HTML onclick ATTRIBUTES
   ============================================================ */

Object.assign(window, {
  go,
  loadNav,
  toggleNav,
  closeModal,
  hideModal,
  showModal,
  openProduct,
  filterCategory,
  clearCategoryFilter,
  searchProducts,
  handleSearchSubmit,
  toggleWish,
  openWishlist,
  loadWishlist,
  removeFromWishlist,
  clearWishlist,
  addToCart,
  addCart,
  changeQty,
  removeFromCart,
  openCart,
  openCheckout,
  submitCheckout,
  openAccount,
  doLogin,
  doRegister,
  doLogout,
  openOrders,
  loadOrderDetail,
  loadTracking: loadTrackingOrder,
  loadOrdersPage,
  openSellerDashboard,
  openSell,
  submitSellerApplication,
  initPage,
  loadProducts
});

window.addEventListener("hashchange", () => {
  if (location.hash === "#orders") {
    openOrders();
  }
});

window.addEventListener("storage", event => {
  if (event.key === "enock_shopping_owner") {
    loadMe().catch(error => {
      console.warn("Unable to refresh marketplace account state:", error);
    });
    return;
  }

  if (event.key === "enock_cart" || event.key === "enock_wishlist") {
    state.cart = readStorage("enock_cart", []);
    state.wishlist = readStorage("enock_wishlist", []);
    updateCounts();
    renderProducts();
  }
});
