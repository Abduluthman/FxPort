// Loaded only by the explicitly enabled test-simulation template.
const packages = document.getElementById("packages");
FxPortApi.json("/api/esim/packages?country=US")
  .then(plans => {
    packages.replaceChildren();
    plans.forEach(plan => {
      const card = document.createElement("div");
      card.className = "card";
      const description = document.createElement("p");
      description.textContent = `${plan.data}GB - simulation price ${plan.price}`;
      const button = document.createElement("button");
      button.className = "btn";
      button.textContent = "Simulate purchase";
      button.addEventListener("click", () => buyEsim(plan.id));
      card.append(description, button);
      packages.append(card);
    });
  })
  .catch(error => { packages.textContent = error.message; });
async function buyEsim(planId) {
  // A retry for this plan on the same page reuses its operation key.
  buyEsim.keys ||= {};
  buyEsim.keys[planId] ||= crypto.randomUUID();
  const response = await FxPortApi.request("/api/esim/buy", {
    method: "POST",
    headers: { "Content-Type": "application/json", "Idempotency-Key": buyEsim.keys[planId] },
    body: JSON.stringify({ plan_id: planId }),
  });
  const data = await response.json();
  alert(response.ok && data.success ? "Test purchase recorded. No eSIM was issued." : (data.error || "Test purchase failed"));
}
