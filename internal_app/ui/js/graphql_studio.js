/**
 * GraphQL Studio & Query Executor Logic
 */
window.executeGraphQLQuery = async function () {
  const queryText = document.getElementById("gql-query").value;
  const variablesText = document.getElementById("gql-variables").value;
  const responseOutput = document.getElementById("gql-response");
  const statusBadge = document.getElementById("gql-status-badge");

  responseOutput.textContent = "Exécution GraphQL en cours...";
  statusBadge.textContent = "EN COURS";
  statusBadge.className = "badge badge-amber";

  const startTime = performance.now();

  try {
    let variables = {};
    if (variablesText.trim() !== "") {
      try {
        variables = JSON.parse(variablesText);
      } catch (e) {
        statusBadge.textContent = "ERREUR JSON VARIABLES";
        statusBadge.className = "badge badge-rose";
        responseOutput.textContent = "Erreur de syntaxe JSON dans les variables.";
        return;
      }
    }

    const res = await fetch("/internal/graphql", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        query: queryText,
        variables: variables,
      }),
    });

    const duration = Math.round(performance.now() - startTime);
    const data = await res.json();

    statusBadge.textContent = `${res.status} OK (${duration} ms)`;
    statusBadge.className = data.errors ? "badge badge-rose" : "badge badge-emerald";
    responseOutput.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    statusBadge.textContent = "ERREUR RÉSEAU";
    statusBadge.className = "badge badge-rose";
    responseOutput.textContent = `Erreur GraphQL : ${err.message}`;
  }
};

window.loadGraphQLTemplate = function (templateKey) {
  const queryInput = document.getElementById("gql-query");
  const variablesInput = document.getElementById("gql-variables");

  const templates = {
    system_health: {
      query: `query GetSystemHealth {
  systemHealth {
    status
    uptimeSeconds
    cpuLoadPercent
    memoryUsagePercent
    chaosEnabled
    activeIncidentsCount
    totalHealingActions
    timestamp
  }
}`,
      variables: "{}",
    },
    incidents_list: {
      query: `query ListIncidents {
  incidents {
    id
    title
    endpoint
    severity
    status
    errorMessage
    latencyMs
    createdAt
  }
}`,
      variables: "{}",
    },
    trigger_healing: {
      query: `mutation TriggerSelfHealing($incidentId: Int!, $strategy: String!, $details: String) {
  triggerSelfHealing(incidentId: $incidentId, strategy: $strategy, details: $details) {
    id
    incidentId
    strategy
    status
    executedAt
  }
}`,
      variables: JSON.stringify({
        incidentId: 1,
        strategy: "circuit_breaker",
        details: "Triggered via GraphQL Studio"
      }, null, 2),
    },
    toggle_chaos: {
      query: `mutation ToggleChaos($enabled: Boolean!, $latencyProb: Float!) {
  toggleChaos(enabled: $enabled, latencyProb: $latencyProb)
}`,
      variables: JSON.stringify({
        enabled: true,
        latencyProb: 0.20
      }, null, 2),
    },
    settings_list: {
      query: `query GetPlatformSettings {
  platformSettings {
    key
    value
    description
    updatedAt
  }
}`,
      variables: "{}",
    },
  };

  if (templates[templateKey]) {
    queryInput.value = templates[templateKey].query;
    variablesInput.value = templates[templateKey].variables;
  }
};
