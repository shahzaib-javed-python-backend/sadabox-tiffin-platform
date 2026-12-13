(function () {
  "use strict";
  document.querySelectorAll(".save-assignment").forEach((button) => {
    button.addEventListener("click", async () => {
      const id = button.dataset.orderId;
      const card = button.closest(".dispatch-card");
      const result = {
        order_id: Number(id),
        rider_id: card.querySelector(".rider-select").value || null,
        delivery_status: card.querySelector(".status-select").value,
        expected_updated_at: card.dataset.orderUpdated,
        client_request_id: window.KhanaOffline.createRequestId()
      };
      try {
        if (!navigator.onLine) {
          await window.KhanaOffline.enqueue(window.KHANA_DISPATCH.assignmentUrl, result, "assignment");
          button.textContent = "Saved · sync pending";
          return;
        }
        const response = await fetch(window.KHANA_DISPATCH.assignmentUrl, {
          method: "POST", credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-CSRFToken": document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] || "" },
          body: JSON.stringify(result)
        });
        const body = await response.json();
        if (!response.ok || !body.ok) throw new Error(body.error || "Could not save dispatch update.");
        card.dataset.orderUpdated = body.updated_at;
        button.textContent = "Saved";
      } catch (error) {
        button.textContent = "Save failed";
        console.error(error);
      }
      window.setTimeout(() => { button.textContent = "Save dispatch"; }, 2500);
    });
  });
  document.addEventListener("khana:sync-success", (event) => {
    if (event.detail.kind !== "assignment") return;
    const button = document.querySelector(`.save-assignment[data-order-id="${event.detail.payload.order_id}"]`);
    if (button) {
      button.textContent = "Dispatch synced";
      button.closest(".dispatch-card").dataset.orderUpdated = event.detail.result.updated_at;
    }
  });
  document.addEventListener("khana:sync-conflict", (event) => {
    if (event.detail.kind !== "assignment") return;
    const button = document.querySelector(`.save-assignment[data-order-id="${event.detail.payload.order_id}"]`);
    if (button) button.textContent = "Conflict · reload order";
  });
})();
