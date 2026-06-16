const messagesEl = document.querySelector("#messages");
const proposalsEl = document.querySelector("#proposals");
const chatForm = document.querySelector("#chatForm");
const chatInput = document.querySelector("#chatInput");
const photoForm = document.querySelector("#photoForm");
const photoInput = document.querySelector("#photoInput");
const photoNotes = document.querySelector("#photoNotes");
const todayBtn = document.querySelector("#todayBtn");

let threadId = null;

function addMessage(role, text) {
  const el = document.createElement("div");
  el.className = `message ${role}`;
  el.textContent = text;
  messagesEl.appendChild(el);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `HTTP ${response.status}`);
  }
  return response.json();
}

async function refreshProposals() {
  const proposals = await api("/ai/proposals");
  proposalsEl.innerHTML = "";
  if (proposals.length === 0) {
    proposalsEl.textContent = "No hay propuestas pendientes.";
    return;
  }
  for (const proposal of proposals) {
    const item = document.createElement("article");
    item.className = "proposal";
    const body = renderProposalBody(proposal);
    item.innerHTML = `
      <strong>${proposal.title}</strong>
      <small>${proposal.kind}</small>
      ${body}
      <div class="proposal-actions">
        <button data-action="accept" data-id="${proposal.id}">Aceptar</button>
        <button class="secondary" data-action="reject" data-id="${proposal.id}">Rechazar</button>
      </div>
    `;
    proposalsEl.appendChild(item);
  }
}

function renderProposalBody(proposal) {
  if (proposal.kind === "coach_plan" && proposal.payload.plan_data) {
    const plan = proposal.payload.plan_data;
    const days = (plan.days || [])
      .map((day) => {
        const exercises = (day.exercises || [])
          .map((exercise) => `<li>${escapeHtml(exercise.name)} <span>${escapeHtml(exercise.target || "")}</span></li>`)
          .join("");
        return `<section class="plan-day"><h3>${escapeHtml(day.name)}</h3><ul>${exercises}</ul></section>`;
      })
      .join("");
    const notes = (plan.notes || []).map((note) => `<li>${escapeHtml(note)}</li>`).join("");
    return `
      <div class="plan-summary">
        <p><strong>Objetivo:</strong> ${escapeHtml(plan.goal || proposal.payload.goal || "")}</p>
        <p><strong>Días:</strong> ${escapeHtml(String(plan.days_per_week || proposal.payload.days_per_week || ""))}</p>
        ${plan.level ? `<p><strong>Nivel:</strong> ${escapeHtml(plan.level)}</p>` : ""}
        ${plan.equipment ? `<p><strong>Material:</strong> ${escapeHtml(plan.equipment)}</p>` : ""}
        ${plan.split ? `<p><strong>Split:</strong> ${escapeHtml(plan.split)}</p>` : ""}
        ${renderWeeklyTargets(plan.weekly_targets)}
        ${days}
        ${notes ? `<h3>Notas</h3><ul>${notes}</ul>` : ""}
      </div>
    `;
  }
  return `<pre>${escapeHtml(JSON.stringify(proposal.payload, null, 2))}</pre>`;
}

function renderWeeklyTargets(targets) {
  if (!targets) return "";
  const items = Object.entries(targets)
    .map(([key, value]) => `<li>${escapeHtml(key)}: ${escapeHtml(value)}</li>`)
    .join("");
  return `<h3>Objetivos semanales</h3><ul>${items}</ul>`;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const content = chatInput.value.trim();
  if (!content) return;
  chatInput.value = "";
  addMessage("user", content);
  try {
    const result = await api("/chat/messages", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content, thread_id: threadId }),
    });
    threadId = result.thread_id;
    addMessage("assistant", result.assistant_message);
    await refreshProposals();
  } catch (error) {
    addMessage("assistant", `Error: ${error.message}`);
  }
});

photoForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!photoInput.files.length) return;
  const form = new FormData();
  form.append("file", photoInput.files[0]);
  form.append("notes", photoNotes.value);
  try {
    await api("/meals/photo", { method: "POST", body: form });
    photoInput.value = "";
    photoNotes.value = "";
    await refreshProposals();
  } catch (error) {
    addMessage("assistant", `Error al analizar foto: ${error.message}`);
  }
});

proposalsEl.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const { action, id } = button.dataset;
  await api(`/ai/proposals/${id}/${action}`, { method: "POST" });
  await refreshProposals();
});

todayBtn.addEventListener("click", async () => {
  try {
    const result = await api("/coach/today");
    addMessage("assistant", `${result.recommendation}\n\n${JSON.stringify(result.suggested_workout, null, 2)}`);
  } catch (error) {
    addMessage("assistant", `Error: ${error.message}`);
  }
});

addMessage("assistant", "Listo. Puedes registrar comidas, entrenos, peso, pasos o sueño. Revisaré cada propuesta antes de guardar.");
refreshProposals();
