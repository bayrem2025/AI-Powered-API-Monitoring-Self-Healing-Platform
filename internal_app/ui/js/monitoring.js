/**
 * Dashboard & Telemetry Refresh Module
 * + LLM Advisor (AI Error Analysis) Integration
 */

// ─── Dashboard Telemetry ──────────────────────────────────────────────────────

window.refreshMonitoringDashboard = async function () {
  try {
    const res = await fetch("/internal/api/v1/system/status");
    if (!res.ok) return;
    const status = await res.json();

    document.getElementById("stat-status").textContent = status.status.toUpperCase();
    document.getElementById("stat-uptime").textContent = `${status.uptime_seconds}s`;
    document.getElementById("stat-cpu").textContent = `${status.cpu_load_percent}%`;
    document.getElementById("stat-memory").textContent = `${status.memory_usage_percent}%`;
    document.getElementById("stat-incidents").textContent = status.active_incidents_count;
    document.getElementById("stat-healing").textContent = status.total_healing_actions;

    const chaosToggle = document.getElementById("chaos-toggle-checkbox");
    if (chaosToggle) chaosToggle.checked = status.chaos_enabled;
    const chaosBadge = document.getElementById("chaos-status-badge");
    if (chaosBadge) {
      chaosBadge.textContent = status.chaos_enabled ? "CHAOS ACTIF" : "CHAOS DÉSACTIVÉ";
      chaosBadge.className = status.chaos_enabled ? "badge badge-rose" : "badge badge-emerald";
    }

    window.loadIncidentsTable();
  } catch (err) {
    console.warn("Telemetry refresh failed", err);
  }
};

// ─── Incidents Table ──────────────────────────────────────────────────────────

window.loadIncidentsTable = async function () {
  const tbody = document.getElementById("incidents-tbody");
  if (!tbody) return;

  try {
    const res = await fetch("/internal/api/v1/incidents");
    if (!res.ok) return;
    const incidents = await res.json();

    tbody.innerHTML = "";
    if (incidents.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align: center; color: var(--text-muted);">Aucun incident enregistré.</td></tr>`;
      return;
    }

    incidents.forEach((inc) => {
      const tr = document.createElement("tr");

      let sevBadgeClass = "badge-cyan";
      if (inc.severity === "HIGH") sevBadgeClass = "badge-amber";
      if (inc.severity === "CRITICAL") sevBadgeClass = "badge-rose";

      let statusBadgeClass = "badge-emerald";
      if (inc.status === "OPEN") statusBadgeClass = "badge-rose";
      if (inc.status === "HEALING") statusBadgeClass = "badge-amber";

      // Has the incident already been analysed by LLM?
      const alreadyAnalysed = !!inc.llm_explanation;

      tr.innerHTML = `
        <td>#${inc.id}</td>
        <td><strong>${inc.title}</strong></td>
        <td><code>${inc.endpoint}</code></td>
        <td><span class="badge ${sevBadgeClass}">${inc.severity}</span></td>
        <td><span class="badge ${statusBadgeClass}">${inc.status}</span></td>
        <td>${inc.latency_ms ? inc.latency_ms + " ms" : "N/A"}</td>
        <td>
          ${inc.status !== "RESOLVED"
            ? `<button class="btn btn-secondary" style="padding: 0.25rem 0.6rem; font-size: 0.75rem;" onclick="quickHealIncident(${inc.id})">Auto-Heal</button>`
            : `<span style="font-size: 0.75rem; color: var(--accent-emerald);">Healed ✓</span>`
          }
        </td>
        <td>
          <button
            class="btn ${alreadyAnalysed ? 'btn-secondary' : 'btn-ai'}"
            style="padding: 0.25rem 0.65rem; font-size: 0.75rem; display:flex; align-items:center; gap:0.35rem;"
            onclick="openLLMAdvisor(${inc.id}, '${escapeAttr(inc.title)}', '${escapeAttr(inc.endpoint)}')"
            title="${alreadyAnalysed ? 'Voir l\'analyse IA enregistrée' : 'Lancer l\'analyse IA'}"
          >
            🤖 ${alreadyAnalysed ? 'Voir Analyse' : 'Analyser'}
          </button>
        </td>
      `;
      tbody.appendChild(tr);
    });
  } catch (err) {
    console.error("Failed to load incidents table", err);
  }
};

function escapeAttr(str) {
  return (str || "").replace(/'/g, "\\'").replace(/"/g, "&quot;");
}

// ─── Quick Heal ───────────────────────────────────────────────────────────────

window.quickHealIncident = async function (incidentId) {
  try {
    const res = await fetch(`/internal/api/v1/incidents/${incidentId}/heal`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        strategy: "auto_retry_backoff",
        details: "Instant trigger from telemetry dashboard.",
      }),
    });
    if (res.ok) {
      window.refreshMonitoringDashboard();
    }
  } catch (err) {
    alert("Healing trigger error: " + err.message);
  }
};

// ─── Chaos Control ────────────────────────────────────────────────────────────

window.toggleChaosMode = async function (enabled) {
  try {
    await fetch("/internal/api/v1/system/chaos/control", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        enabled: enabled,
        latency_prob: 0.2,
        error_500_prob: 0.1,
        error_504_prob: 0.05,
      }),
    });
    window.refreshMonitoringDashboard();
  } catch (err) {
    alert("Chaos update error: " + err.message);
  }
};

// ─── Manual Incident Creation ─────────────────────────────────────────────────

window.createNewIncidentManual = async function () {
  const title = document.getElementById("new-inc-title").value;
  const endpoint = document.getElementById("new-inc-endpoint").value;
  const severity = document.getElementById("new-inc-severity").value;
  const latency = parseFloat(document.getElementById("new-inc-latency").value || "0");

  if (!title || !endpoint) {
    alert("Veuillez remplir le titre et le endpoint.");
    return;
  }

  try {
    const res = await fetch("/internal/api/v1/incidents", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: title,
        endpoint: endpoint,
        severity: severity,
        latency_ms: latency,
        error_message: "Manual alert trigger from control panel.",
      }),
    });
    if (res.ok) {
      alert("Incident créé avec succès !");
      window.refreshMonitoringDashboard();
    }
  } catch (err) {
    alert("Erreur création incident: " + err.message);
  }
};

// ─── LLM Advisor Modal ────────────────────────────────────────────────────────

let _currentLLMReport = null; // Store last result for export

window.openLLMAdvisor = async function (incidentId, title, endpoint) {
  const overlay = document.getElementById("llm-modal-overlay");
  const loading = document.getElementById("llm-modal-loading");
  const content = document.getElementById("llm-modal-content");

  // Reset UI state
  document.getElementById("llm-modal-subtitle").textContent = `Incident #${incidentId} — ${endpoint}`;
  loading.style.display = "flex";
  content.style.display = "none";
  overlay.classList.add("active");
  document.body.style.overflow = "hidden";
  _currentLLMReport = null;

  try {
    const res = await fetch(`/internal/api/v1/incidents/${incidentId}/explain`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
    });

    if (!res.ok) {
      const errBody = await res.json().catch(() => ({}));
      throw new Error(errBody.detail || `HTTP ${res.status}`);
    }

    const data = await res.json();
    _currentLLMReport = { incidentId, title, endpoint, ...data };
    renderLLMModal(data);
  } catch (err) {
    loading.style.display = "none";
    content.style.display = "block";
    // Show inline error
    document.getElementById("llm-root-cause").textContent =
      `⚠️ Erreur lors de l'appel à l'API LLM : ${err.message}`;
    document.getElementById("llm-code-fix").textContent = "";
    document.getElementById("llm-action-steps").innerHTML = "";
    document.getElementById("llm-strategy-badge").textContent = "";
    document.getElementById("llm-provider-badge").textContent = "Erreur";
    document.getElementById("llm-provider-badge").className = "badge badge-rose";
  }
};

function renderLLMModal(data) {
  const loading = document.getElementById("llm-modal-loading");
  const content = document.getElementById("llm-modal-content");

  // Root cause
  document.getElementById("llm-root-cause").textContent =
    data.root_cause_analysis || "Aucune analyse disponible.";

  // Code fix
  document.getElementById("llm-code-fix").textContent =
    data.suggested_code_fix || "# Aucune correction suggérée.";

  // Action steps
  const ol = document.getElementById("llm-action-steps");
  ol.innerHTML = "";
  const steps = data.developer_action_steps || [];
  steps.forEach((step) => {
    const li = document.createElement("li");
    li.textContent = step;
    ol.appendChild(li);
  });

  // Strategy badge
  const stratBadge = document.getElementById("llm-strategy-badge");
  const strategy = data.recommended_strategy || "";
  stratBadge.textContent = strategy.replace(/_/g, " ").toUpperCase();
  const stratColors = {
    auto_retry_backoff: "badge-emerald",
    circuit_breaker: "badge-amber",
    cache_fallback: "badge-cyan",
    rate_limit_adjust: "badge-rose",
  };
  stratBadge.className = `badge ${stratColors[strategy] || "badge-cyan"}`;

  // Provider badge
  const providerBadge = document.getElementById("llm-provider-badge");
  const provider = data.provider || "AI Engine";
  providerBadge.textContent = provider;
  providerBadge.className = provider.includes("Fallback")
    ? "badge badge-amber"
    : "badge badge-cyan";

  loading.style.display = "none";
  content.style.display = "block";
}

window.closeLLMModal = function (event) {
  // If event came from overlay click, only close if user clicked the backdrop
  if (event && event.target !== document.getElementById("llm-modal-overlay")) return;
  const overlay = document.getElementById("llm-modal-overlay");
  overlay.classList.remove("active");
  document.body.style.overflow = "";
};

// Close on ESC key
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    const overlay = document.getElementById("llm-modal-overlay");
    if (overlay && overlay.classList.contains("active")) {
      overlay.classList.remove("active");
      document.body.style.overflow = "";
    }
  }
});

// ─── Export LLM Report as text ────────────────────────────────────────────────

window.exportLLMReport = function () {
  if (!_currentLLMReport) return;
  const r = _currentLLMReport;
  const steps = (r.developer_action_steps || [])
    .map((s, i) => `  ${i + 1}. ${s}`)
    .join("\n");

  const report = `AI-Powered API Monitoring — Rapport d'Analyse IA
=================================================
Incident #${r.incidentId} — ${r.title}
Endpoint : ${r.endpoint}
Provider : ${r.provider}
Stratégie : ${(r.recommended_strategy || "").replace(/_/g, " ").toUpperCase()}

ANALYSE CAUSE RACINE
--------------------
${r.root_cause_analysis}

CORRECTION DE CODE SUGGÉRÉE
----------------------------
${r.suggested_code_fix}

ÉTAPES DE RÉSOLUTION
---------------------
${steps}
`;

  const blob = new Blob([report], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `rapport_ia_incident_${r.incidentId}.txt`;
  a.click();
  URL.revokeObjectURL(url);
};
