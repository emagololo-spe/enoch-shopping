(function () {
  "use strict";
  const root = document.querySelector("[data-enock-voice-order]");
  if (!root) return;
  const form = root.querySelector("[data-voice-search-form]");
  const queryInput = form.querySelector('input[name="query"]');
  const tokenInput = form.querySelector('input[name="csrfmiddlewaretoken"]');
  const listenButton = root.querySelector("[data-voice-listen]");
  const stopButton = root.querySelector("[data-voice-stop]");
  const language = root.querySelector("[data-voice-language]");
  const status = root.querySelector("[data-voice-status]");
  const results = root.querySelector("[data-voice-results]");
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognition = null;

  function sayStatus(message) { status.textContent = message; }
  function csrf() { return tokenInput ? tokenInput.value : ""; }
  async function post(url, payload) {
    const response = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: {"Content-Type": "application/json", "X-CSRFToken": csrf(), "Accept": "application/json"},
      body: JSON.stringify(payload)
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || data.detail || "Request failed. Please try again.");
    return data;
  }
  function speak(text) {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = language.value || "en-UG";
    window.speechSynthesis.speak(utterance);
  }
  function renderProducts(products) {
    results.replaceChildren();
    if (!products.length) {
      const empty = document.createElement("p");
      empty.textContent = "No matching products were found. Try another product name.";
      results.appendChild(empty);
      return;
    }
    products.forEach(product => {
      const card = document.createElement("article");
      card.className = "voice-product";
      const title = document.createElement("h3");
      title.textContent = product.name;
      const category = document.createElement("p");
      category.textContent = "Category: " + product.category;
      const seller = document.createElement("p");
      seller.textContent = "Seller: " + product.seller;
      const price = document.createElement("p");
      price.className = "voice-price";
      price.textContent = product.currency + " " + product.price;
      const stock = document.createElement("p");
      stock.textContent = product.in_stock ? "Available" : "Currently out of stock";
      card.append(title, category, seller, price, stock);
      if (product.in_stock) {
        const quantity = document.createElement("input");
        quantity.type = "number";
        quantity.min = "1";
        quantity.max = "99";
        quantity.value = "1";
        quantity.setAttribute("aria-label", "Quantity for " + product.name);
        quantity.style.cssText = "width:75px;padding:8px;border:1px solid #d7deea;border-radius:8px;margin:8px 8px 0 0";
        const add = document.createElement("button");
        add.type = "button";
        add.textContent = "Add to cart";
        add.addEventListener("click", async () => {
          const amount = Number(quantity.value);
          if (!Number.isInteger(amount) || amount < 1 || amount > 99) {
            sayStatus("Choose a quantity from 1 to 99.");
            return;
          }
          add.disabled = true;
          try {
            const data = await post(root.dataset.addUrl, {
              product_id: product.id,
              quantity: amount,
              confirm_add_to_cart: true
            });
            sayStatus(data.message || "Added to cart. Review your cart before checkout.");
            speak(product.name + " added to your cart. Please review your cart before checkout.");
          } catch (error) {
            sayStatus(error.message);
          } finally {
            add.disabled = false;
          }
        });
        card.append(quantity, add);
      }
      results.appendChild(card);
    });
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const query = queryInput.value.trim();
    if (query.length < 2) { sayStatus("Enter at least two characters."); return; }
    sayStatus("Searching the active product catalogue…");
    try {
      const data = await post(root.dataset.searchUrl, {query});
      renderProducts(data.results || []);
      sayStatus((data.results || []).length + " matching product(s) found. Review names and prices before adding anything.");
    } catch (error) {
      sayStatus(error.message);
    }
  });

  if (Recognition) {
    recognition = new Recognition();
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    recognition.onstart = () => { listenButton.disabled = true; sayStatus("Listening. Say the product name."); };
    recognition.onresult = event => {
      const transcript = event.results?.[0]?.[0]?.transcript?.trim() || "";
      if (transcript) {
        queryInput.value = transcript;
        sayStatus("I heard: " + transcript + ". Review the text and press Search products.");
      } else sayStatus("No speech was recognised. Please try again or type.");
    };
    recognition.onerror = event => {
      const known = {"not-allowed":"Microphone permission was denied.","no-speech":"No speech was detected.","audio-capture":"No microphone is available.","network":"The browser speech service reported a network error."};
      sayStatus(known[event.error] || "Voice input stopped: " + event.error);
    };
    recognition.onend = () => { listenButton.disabled = false; };
    listenButton.addEventListener("click", () => {
      recognition.lang = language.value || "en-UG";
      try { recognition.start(); } catch (_error) { sayStatus("Voice input is already starting. Please wait."); }
    });
  } else {
    listenButton.disabled = true;
    sayStatus("Voice typing is not supported in this browser. Type your product search instead.");
  }

  stopButton.addEventListener("click", () => {
    if (recognition) { try { recognition.stop(); } catch (_error) {} }
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    sayStatus("Voice activity stopped.");
  });
  window.addEventListener("pagehide", () => {
    if (recognition) { try { recognition.stop(); } catch (_error) {} }
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  });
})();
