(function () {
  "use strict";
  document.querySelectorAll(".record-payment").forEach((button) => {
    button.addEventListener("click", async () => {
      const row = button.closest("tr");
      const amount = Number(row.querySelector(".payment-amount").value);
      const result = row.querySelector(".payment-result");
      if (!Number.isFinite(amount) || amount <= 0) {
        result.textContent = "Enter a valid amount.";
        return;
      }
      const payload = {
        bill_id: Number(button.dataset.billId),
        amount: amount.toFixed(2),
        method: row.querySelector(".payment-method").value,
        client_request_id: window.KhanaOffline.createRequestId()
      };
      try {
        if (!navigator.onLine) {
          await window.KhanaOffline.enqueue(window.KHANA_LEDGER.paymentUrl, payload, "payment");
          result.textContent = "Saved locally · sync pending";
          row.querySelector(".payment-amount").value = "";
          return;
        }
        const csrf = decodeURIComponent(document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] || "");
        const response = await fetch(window.KHANA_LEDGER.paymentUrl, {
          method: "POST", credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
          body: JSON.stringify(payload)
        });
        const body = await response.json();
        if (!response.ok || !body.ok) throw new Error(body.error || "Payment could not be recorded.");
        result.textContent = "Payment recorded.";
        row.querySelector(".payment-amount").value = "";
        window.location.reload();
      } catch (error) {
        result.textContent = "Could not save. Please retry.";
        console.error(error);
      }
    });
  });
  document.addEventListener("khana:sync-success", (event) => {
    if (event.detail.kind !== "payment") return;
    const result = document.querySelector(`tr[data-bill-id="${event.detail.payload.bill_id}"] .payment-result`);
    if (result) result.textContent = "Payment synced.";
  });
})();
