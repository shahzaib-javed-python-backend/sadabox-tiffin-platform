(function () {
  "use strict";
  const form = document.getElementById("order-form");
  if (!form) return;
  const slotFields = ["includes_breakfast", "includes_lunch", "includes_dinner"];
  const slotNames = { includes_breakfast: "Breakfast", includes_lunch: "Lunch", includes_dinner: "Dinner" };
  const priceTotal = document.getElementById("price-total");
  const breakdown = document.getElementById("price-breakdown");
  const hint = document.getElementById("slot-hint");
  const whatsApp = document.getElementById("whatsapp-order");
  let menu = { items: [], areas: [] };

  async function loadMenu() {
    try {
      const response = await fetch(window.KHANA_ORDER.menuUrl);
      if (!response.ok) throw new Error(`Menu request failed: ${response.status}`);
      menu = await response.json();
      await window.KhanaOffline.cacheSnapshot("menu", menu);
    } catch (error) {
      const saved = await window.KhanaOffline.getSnapshot("menu");
      if (saved) menu = saved;
      else console.warn("Menu pricing unavailable offline.", error);
    }
    recalculate();
  }

  function recalculate() {
    const frequency = document.getElementById("id_frequency_type").value;
    const expected = { ONE_TIME: 1, TWO_TIME: 2, THREE_TIME: 3 }[frequency];
    const chosen = slotFields.filter((name) => form.elements[name].checked);
    const urdu = document.documentElement.lang === "ur";
    hint.textContent = !expected
      ? urdu ? "کھانے کی تعداد منتخب کریں۔" : "Choose a meal frequency."
      : chosen.length === expected
        ? urdu ? `${chosen.length} کھانے منتخب ہیں` : `${chosen.map((name) => slotNames[name]).join(" + ")} selected`
        : urdu ? `بالکل ${expected} کھانے منتخب کریں۔` : `Select exactly ${expected} meal slot${expected === 1 ? "" : "s"}.`;
    const duration = Number(document.getElementById("id_duration_days").value || 1);
    const areaId = document.getElementById("id_service_area").value;
    const area = menu.areas.find((entry) => String(entry.id) === areaId);
    let mealSum = 0;
    for (const field of chosen) {
      const slot = field.replace("includes_", "").toUpperCase();
      const prices = menu.items.filter((item) => item.meal_type === slot).map((item) => Number(item.price));
      mealSum += prices.length ? Math.min(...prices) : 250;
    }
    const feePerMeal = document.getElementById("id_delivery_mode").value === "TAKEAWAY" ? 0 : Number(area?.delivery_fee || 0);
    const fee = feePerMeal * duration * chosen.length;
    const total = mealSum * duration + fee;
    priceTotal.textContent = `PKR ${total.toFixed(2)}`;
    breakdown.textContent = document.documentElement.lang === "ur"
      ? `${chosen.length} کھانے × ${duration} دن${fee ? ` + ڈیلیوری PKR ${fee.toFixed(2)}` : ""}۔ صرف تخمینہ۔`
      : `${chosen.length} meal slot(s) × ${duration} day(s)${fee ? ` + PKR ${fee.toFixed(2)} delivery` : ""}. Estimate only.`;
    updateWhatsApp(chosen, duration, total);
  }

  function updateWhatsApp(chosen, duration, total) {
    const name = form.elements.customer_name.value || "";
    const area = document.getElementById("id_service_area");
    const address = form.elements.address.value || "";
    const message = `Assalam-o-Alaikum! I'd like to order ${chosen.map((field) => slotNames[field]).join(", ") || "a meal"} for ${duration} day(s). Name: ${name}. Area: ${area.options[area.selectedIndex]?.text || ""}. Address: ${address}. Estimated total: PKR ${total.toFixed(2)}.`;
    whatsApp.href = `https://wa.me/923401787064?text=${encodeURIComponent(message)}`;
  }

  form.addEventListener("change", (event) => {
    if (event.target.name === "frequency_type") {
      const allowed = Number({ ONE_TIME: 1, TWO_TIME: 2, THREE_TIME: 3 }[event.target.value]);
      const selected = slotFields.filter((field) => form.elements[field].checked);
      while (selected.length > allowed) form.elements[selected.pop()].checked = false;
    }
    recalculate();
  });
  form.addEventListener("input", recalculate);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = document.getElementById("offline-order-message");
    if (!window.KhanaOffline) {
      message.hidden = false;
      message.textContent = "Order service is unavailable. Please retry after reconnecting.";
      return;
    }
    if (!form.reportValidity()) return;
    const data = Object.fromEntries(new FormData(form).entries());
    for (const field of slotFields) data[field] = form.elements[field].checked;
    data.service_area = Number(data.service_area);
    data.duration_days = Number(data.duration_days);
    data.client_request_id = window.KhanaOffline.createRequestId();
    const showResult = (text) => {
      message.hidden = false;
      message.textContent = text;
    };
    if (navigator.onLine) {
      try {
        const csrf = decodeURIComponent(document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] || window.KHANA_ORDER.csrfToken);
        const response = await fetch(window.KHANA_ORDER.orderUrl, {
          method: "POST", credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
          body: JSON.stringify(data)
        });
        const result = await response.json();
        if (!response.ok || !result.ok) {
          showResult(result.error || "We couldn't accept the order. Please check your details.");
          return;
        }
        showResult(`Order request #${result.id} received. Estimated total: PKR ${result.total_amount}. Our team will contact you to confirm.`);
        form.querySelector(".submit-button").disabled = true;
        return;
      } catch (error) {
        console.info("Order server unavailable; saving the request for sync.", error);
      }
    }
    try {
      const queued = await window.KhanaOffline.enqueue(window.KHANA_ORDER.orderUrl, data, "order");
      showResult(`Order saved on this device (reference ${queued.slice(0, 8)}). It will sync automatically when you reconnect.`);
      form.querySelector(".submit-button").disabled = true;
    } catch (error) {
      console.error("Could not save an offline order.", error);
      showResult("This device could not save the order offline. Please call 0340 1787064.");
    }
  });
  document.addEventListener("khana:sync-success", (event) => {
    if (event.detail.kind !== "order") return;
    const message = document.getElementById("offline-order-message");
    message.hidden = false;
    message.textContent = `Order request #${event.detail.result.id} synced. Estimated total: PKR ${event.detail.result.total_amount}.`;
  });
  loadMenu();
})();
