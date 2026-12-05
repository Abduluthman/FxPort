document.addEventListener("DOMContentLoaded", () => {
  const status = document.getElementById("admin-order-status"), list = document.getElementById("admin-orders-list");
  const message = FxPortDom.element('p'); message.setAttribute('role','status'); list.before(message);
  let orderPager; const orderQuery = FxPortHistory.filters(list,[['reference','Exact order reference'],['user_id','Order customer ID'],['status','Exact order state']],() => orderPager.refresh());
  orderPager = FxPortHistory.mount(list,'/api/v2/admin/orders',orders => {if (!orders.length) FxPortUi.empty(list, "No order exceptions recorded.", "Orders requiring investigation will appear here with their original references.");
    for (const row of orders) {
      const card = FxPortDom.element("article", "", "card");
      card.append(FxPortDom.element("h2", row.reference, "reference"), FxPortDom.element("p", `${row.state}; customer ${row.user_id}; provider order ${row.provider_order_id || "not recorded"}`), FxPortDom.element("p", `Expected cost: ${row.expected_cost_units}; observed: ${row.observed_cost_units || "unverified"}; ${row.cost_currency} exponent ${row.cost_exponent}`));
      if (row.last_error) card.append(FxPortDom.element("p", row.last_error));
      if (["reserved", "provisioning", "pending", "unknown"].includes(row.state)) card.append(FxPortDom.button("Queue lookup of existing order", async () => {
        try { status.textContent = (await FxPortApi.post(`/api/admin/orders/${encodeURIComponent(row.reference)}/reconcile`, {})).message; } catch (error) { status.textContent = error.message; }
      }));list.append(card);
    }
  },message,{query:orderQuery});
    const history = document.getElementById("admin-refunds-list"), refundStatus = FxPortDom.element('p'); refundStatus.setAttribute('role','status'); history.before(refundStatus);
    let refundPager; const refundQuery = FxPortHistory.filters(history,[['reference','Exact refund reference'],['user_id','Refund customer ID'],['status','Exact refund state']],() => refundPager.refresh());
    refundPager = FxPortHistory.mount(history,'/api/v2/admin/refunds',refunds => { for (const row of refunds) history.append(FxPortDom.element("p", `${row.reference}: ${row.kind}, ${row.state}, ${row.currency} ${row.amount}${row.last_error ? "; " + row.last_error : ""}`));
  },refundStatus,{query:refundQuery});
  async function load() { await orderPager.refresh(); await refundPager.refresh(); }
  const refresh = () => load().catch(error => { status.textContent = error.message; });document.getElementById("refresh-admin-orders").addEventListener("click", refresh);
  let key = crypto.randomUUID();
  document.getElementById("refund-form").addEventListener("submit", async event => {
    event.preventDefault();const button = event.target.querySelector("button");button.disabled = true;
    try {
      const row = await FxPortApi.json("/api/admin/refunds", { method: "POST", headers: { "Content-Type": "application/json", "Idempotency-Key": key }, body: JSON.stringify(Object.fromEntries(new FormData(event.target))) });
      status.textContent = `Refund ${row.reference}: ${row.state}. This is not proof of completed cash repayment.`;key = crypto.randomUUID();event.target.reset();await load();
    } catch (error) { status.textContent = error.message; } finally { button.disabled = false; }
  });refresh();
});
