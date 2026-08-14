/**
 * REST API Explorer Logic
 */
window.executeRestRequest = async function () {
  const method = document.getElementById("rest-method").value;
  const endpoint = document.getElementById("rest-endpoint").value;
  const bodyInput = document.getElementById("rest-body").value;
  const responseOutput = document.getElementById("rest-response");
  const statusBadge = document.getElementById("rest-status-badge");

  responseOutput.textContent = "Execution en cours...";
  statusBadge.textContent = "EN COURS";
  statusBadge.className = "badge badge-amber";

  const startTime = performance.now();

  try {
    const options = {
      method: method,
      headers: {
        "Content-Type": "application/json",
      },
    };

    if ((method === "POST" || method === "PUT") && bodyInput.trim() !== "") {
      options.body = bodyInput;
    }

    const res = await fetch(endpoint, options);
    const duration = Math.round(performance.now() - startTime);

    let data;
    try {
      data = await res.json();
    } catch (e) {
      data = await res.text();
    }

    statusBadge.textContent = `${res.status} ${res.statusText} (${duration} ms)`;
    if (res.ok) {
      statusBadge.className = "badge badge-emerald";
    } else {
      statusBadge.className = "badge badge-rose";
    }

    responseOutput.textContent = typeof data === "object" ? JSON.stringify(data, null, 2) : data;
  } catch (err) {
    statusBadge.textContent = "ERREUR RÉSEAU";
    statusBadge.className = "badge badge-rose";
    responseOutput.textContent = `Erreur de connexion : ${err.message}`;
  }
};

window.loadRestTemplate = function (templateKey) {
  const methodSelect = document.getElementById("rest-method");
  const endpointInput = document.getElementById("rest-endpoint");
  const bodyInput = document.getElementById("rest-body");

  const templates = {
    system_status: { method: "GET", endpoint: "/internal/api/v1/system/status", body: "" },
    list_incidents: { method: "GET", endpoint: "/internal/api/v1/incidents", body: "" },
    create_incident: {
      method: "POST",
      endpoint: "/internal/api/v1/incidents",
      body: JSON.stringify({
        title: "Test Latency Alert",
        endpoint: "/checkout",
        severity: "HIGH",
        error_message: "HTTP 504 Gateway Timeout detected",
        latency_ms: 1850.0
      }, null, 2),
    },
    heal_incident: {
      method: "POST",
      endpoint: "/internal/api/v1/incidents/1/heal",
      body: JSON.stringify({
        strategy: "auto_retry_backoff",
        details: "Retry with exponential backoff strategy executed."
      }, null, 2),
    },
    chaos_control: {
      method: "POST",
      endpoint: "/internal/api/v1/system/chaos/control",
      body: JSON.stringify({
        enabled: true,
        latency_prob: 0.25,
        error_500_prob: 0.10,
        error_504_prob: 0.05
      }, null, 2),
    },
    settings_list: { method: "GET", endpoint: "/internal/api/v1/settings", body: "" },
  };

  if (templates[templateKey]) {
    const t = templates[templateKey];
    methodSelect.value = t.method;
    endpointInput.value = t.endpoint;
    bodyInput.value = t.body;
  }
};
