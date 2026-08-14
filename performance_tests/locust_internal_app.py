"""
Script Locust pour les tests de charge de l'application interne.

Cible : http://localhost:8000/internal
Couvre :
  - REST  : /api/v1/system/status, /api/v1/incidents, /api/v1/settings
  - GraphQL : /graphql (systemHealth, incidents, healingActions, platformSettings)

Les métriques sont enregistrées dans data/metrics_internal.csv
"""

import csv
import json
import random
import string
from datetime import datetime, timezone
from pathlib import Path

from locust import HttpUser, between, events, task

BASE = "/internal"
METRICS_CSV = Path(__file__).parent.parent / "data" / "metrics_internal.csv"

_csv_file = None
_csv_writer = None


def _open_csv():
    exists = METRICS_CSV.exists() and METRICS_CSV.stat().st_size > 0
    f = open(METRICS_CSV, "a", newline="", encoding="utf-8")
    w = csv.writer(f)
    if not exists:
        w.writerow(["timestamp", "api_type", "endpoint", "method",
                    "response_time_ms", "status_code", "success"])
    return f, w


def _record(api_type, endpoint, method, rt_ms, status, success):
    if _csv_writer:
        _csv_writer.writerow([
            datetime.now(tz=timezone.utc).isoformat(),
            api_type, endpoint, method,
            round(rt_ms, 2), status, success,
        ])


@events.init.add_listener
def on_init(environment, **_):
    global _csv_file, _csv_writer
    _csv_file, _csv_writer = _open_csv()


@events.quitting.add_listener
def on_quit(environment, **_):
    if _csv_file:
        _csv_file.flush()
        _csv_file.close()


# ── REST scenarios ────────────────────────────────────────────────────────────

class InternalAppUser(HttpUser):
    """
    Simule un opérateur utilisant la console de gestion interne.
    Mix de requêtes REST et GraphQL sur l'application montée à /internal.
    """
    host = "http://localhost:8000"
    wait_time = between(0.5, 2.0)

    # ── REST ──────────────────────────────────────────────────────────────────

    @task(4)
    def get_system_status(self):
        """Consulte le statut système (CPU, mémoire, chaos, incidents actifs)."""
        ep = f"{BASE}/api/v1/system/status"
        with self.client.get(ep, name="REST /system/status", catch_response=True) as r:
            ok = r.status_code == 200
            if not ok:
                r.failure(f"Status {r.status_code}")
            _record("REST", "/api/v1/system/status", "GET",
                    r.elapsed.total_seconds() * 1000, r.status_code, ok)

    @task(3)
    def list_incidents(self):
        """Liste tous les incidents (avec ou sans filtre de statut)."""
        status_filter = random.choice(["", "?status=OPEN", "?status=RESOLVED", "?status=HEALING"])
        ep = f"{BASE}/api/v1/incidents{status_filter}"
        name = "REST /incidents"
        with self.client.get(ep, name=name, catch_response=True) as r:
            ok = r.status_code == 200
            if not ok:
                r.failure(f"Status {r.status_code}")
            _record("REST", "/api/v1/incidents", "GET",
                    r.elapsed.total_seconds() * 1000, r.status_code, ok)

    @task(2)
    def create_incident(self):
        """Crée un incident aléatoire pour simuler une alerte entrante."""
        severities = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
        endpoints = ["/users", "/products", "/checkout", "/orders", "/graphql"]
        payload = {
            "title": f"Incident auto-{random.randint(1000, 9999)}",
            "endpoint": random.choice(endpoints),
            "severity": random.choice(severities),
            "error_message": random.choice([
                "Connection timeout",
                "Service unavailable",
                "High latency detected",
                "ML anomaly score below threshold",
                None,
            ]),
            "latency_ms": round(random.uniform(50, 5000), 2),
        }
        ep = f"{BASE}/api/v1/incidents"
        with self.client.post(ep, json=payload, name="REST POST /incidents", catch_response=True) as r:
            ok = r.status_code == 201
            if not ok:
                r.failure(f"Status {r.status_code}")
            _record("REST", "/api/v1/incidents", "POST",
                    r.elapsed.total_seconds() * 1000, r.status_code, ok)
            # Retourne l'ID pour les tâches suivantes
            if ok:
                try:
                    self._last_incident_id = r.json().get("id")
                except Exception:
                    pass

    @task(2)
    def heal_incident(self):
        """Déclenche un auto-healing sur le dernier incident créé."""
        incident_id = getattr(self, "_last_incident_id", None)
        if not incident_id:
            return
        strategies = [
            "auto_retry_backoff",
            "circuit_breaker",
            "scale_out",
            "cache_fallback",
            "rate_limit_reduce",
        ]
        payload = {
            "strategy": random.choice(strategies),
            "details": f"Automated healing triggered by Locust load test at {datetime.now().isoformat()}",
        }
        ep = f"{BASE}/api/v1/incidents/{incident_id}/heal"
        with self.client.post(ep, json=payload, name="REST POST /incidents/{id}/heal",
                               catch_response=True) as r:
            ok = r.status_code == 200
            if not ok:
                r.failure(f"Status {r.status_code}")
            _record("REST", "/api/v1/incidents/{id}/heal", "POST",
                    r.elapsed.total_seconds() * 1000, r.status_code, ok)

    @task(2)
    def list_settings(self):
        """Consulte les paramètres de la plateforme."""
        ep = f"{BASE}/api/v1/settings"
        with self.client.get(ep, name="REST /settings", catch_response=True) as r:
            ok = r.status_code == 200
            if not ok:
                r.failure(f"Status {r.status_code}")
            _record("REST", "/api/v1/settings", "GET",
                    r.elapsed.total_seconds() * 1000, r.status_code, ok)

    @task(1)
    def chaos_control(self):
        """Active ou désactive le chaos de façon aléatoire."""
        enabled = random.choice([True, False])
        payload = {
            "enabled": enabled,
            "latency_prob": round(random.uniform(0.1, 0.3), 2),
            "error_500_prob": round(random.uniform(0.05, 0.15), 2),
            "error_504_prob": round(random.uniform(0.02, 0.08), 2),
        }
        ep = f"{BASE}/api/v1/system/chaos/control"
        with self.client.post(ep, json=payload, name="REST POST /chaos/control",
                               catch_response=True) as r:
            ok = r.status_code == 200
            if not ok:
                r.failure(f"Status {r.status_code}")
            _record("REST", "/api/v1/system/chaos/control", "POST",
                    r.elapsed.total_seconds() * 1000, r.status_code, ok)

    # ── GraphQL ───────────────────────────────────────────────────────────────

    @task(4)
    def gql_system_health(self):
        """Query GraphQL systemHealth."""
        query = """
        query {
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
        }
        """
        self._gql_request(query, "GQL systemHealth")

    @task(3)
    def gql_incidents(self):
        """Query GraphQL incidents avec filtre optionnel."""
        status_filter = random.choice(['', 'OPEN', 'RESOLVED', 'HEALING'])
        if status_filter:
            query = f'query {{ incidents(status: "{status_filter}") {{ id title endpoint severity status latencyMs }} }}'
        else:
            query = "query { incidents { id title endpoint severity status latencyMs } }"
        self._gql_request(query, "GQL incidents")

    @task(2)
    def gql_platform_settings(self):
        """Query GraphQL platformSettings."""
        query = "query { platformSettings { key value description } }"
        self._gql_request(query, "GQL platformSettings")

    @task(2)
    def gql_healing_actions(self):
        """Query GraphQL healingActions."""
        query = "query { healingActions { id incidentId strategy status details } }"
        self._gql_request(query, "GQL healingActions")

    @task(1)
    def gql_mutation_toggle_chaos(self):
        """Mutation GraphQL toggleChaos."""
        enabled = random.choice(["true", "false"])
        query = f"mutation {{ toggleChaos(enabled: {enabled}) }}"
        self._gql_request(query, "GQL toggleChaos")

    @task(1)
    def gql_mutation_self_healing(self):
        """Mutation GraphQL triggerSelfHealing sur un incident aléatoire."""
        incident_id = getattr(self, "_last_incident_id", 1)
        strategies = ["auto_retry_backoff", "circuit_breaker", "cache_fallback"]
        strategy = random.choice(strategies)
        query = f'mutation {{ triggerSelfHealing(incidentId: {incident_id}, strategy: "{strategy}") {{ id strategy status }} }}'
        self._gql_request(query, "GQL triggerSelfHealing")

    def _gql_request(self, query: str, name: str):
        """Envoie une requête GraphQL et enregistre les métriques."""
        ep = f"{BASE}/graphql"
        with self.client.post(
            ep,
            json={"query": query},
            headers={"Content-Type": "application/json"},
            name=name,
            catch_response=True,
        ) as r:
            ok = r.status_code == 200
            try:
                data = r.json()
                if "errors" in data:
                    ok = False
                    r.failure(f"GraphQL errors: {data['errors']}")
            except Exception:
                pass
            _record("GraphQL", "/graphql", "POST",
                    r.elapsed.total_seconds() * 1000, r.status_code, ok)
