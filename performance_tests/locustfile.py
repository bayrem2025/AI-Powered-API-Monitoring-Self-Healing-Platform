"""
Script Locust pour les tests de charge de l'API cobaye.
Simule des utilisateurs réels naviguant sur la plateforme e-commerce.
Sauvegarde les métriques dans data/metrics.csv et un rapport JSON à l'arrêt.
"""

import csv
import json
import os
import random
from datetime import datetime, timezone
from pathlib import Path

from locust import HttpUser, between, events, task

# Chemin vers le fichier de métriques CSV
METRICS_CSV = Path(__file__).parent.parent / "data" / "metrics.csv"
REPORT_JSON = Path(__file__).parent.parent / "data" / "locust_report.json"

# Référence globale au writer CSV (initialisé dans on_start)
_csv_file = None
_csv_writer = None


def _open_csv():
    """Ouvre (ou crée) le fichier CSV et retourne (file, writer)."""
    file_exists = METRICS_CSV.exists() and METRICS_CSV.stat().st_size > 0
    f = open(METRICS_CSV, "a", newline="", encoding="utf-8")
    writer = csv.writer(f)
    if not file_exists:
        # Écrit l'en-tête si le fichier est vide
        writer.writerow([
            "timestamp",
            "request_type",
            "name",
            "endpoint",
            "response_time_ms",
            "status_code",
            "success",
        ])
    return f, writer


def _record(request_type: str, name: str, endpoint: str, response_time_ms: float, status_code: int, success: bool):
    """
    Enregistre une ligne de métrique dans le CSV.

    Args:
        request_type: Méthode HTTP utilisée.
        name: Nom logique de la requête Locust.
        endpoint: Chemin de la route appelée.
        response_time_ms: Temps de réponse en millisecondes.
        status_code: Code HTTP retourné.
        success: True si la requête a réussi (2xx).
    """
    global _csv_writer
    if _csv_writer:
        _csv_writer.writerow([
            datetime.now(tz=timezone.utc).isoformat(),
            request_type,
            name,
            endpoint,
            round(response_time_ms, 2),
            status_code,
            success,
        ])


# ── Hooks globaux ──────────────────────────────────────────────────────────

@events.init.add_listener
def on_locust_init(environment, **kwargs):
    """Ouvre le fichier CSV au démarrage de Locust."""
    global _csv_file, _csv_writer
    _csv_file, _csv_writer = _open_csv()


@events.quitting.add_listener
def on_locust_quit(environment, **kwargs):
    """
    Ferme le CSV et sauvegarde un rapport JSON de synthèse
    lors de l'arrêt de Locust.
    """
    global _csv_file
    if _csv_file:
        _csv_file.flush()
        _csv_file.close()

    # Construction du rapport JSON depuis les stats Locust
    stats = environment.stats
    report = {
        "generated_at": datetime.now(tz=timezone.utc).isoformat(),
        "total_requests": stats.total.num_requests,
        "total_failures": stats.total.num_failures,
        "avg_response_time_ms": round(stats.total.avg_response_time, 2),
        "min_response_time_ms": round(stats.total.min_response_time or 0, 2),
        "max_response_time_ms": round(stats.total.max_response_time or 0, 2),
        "requests_per_second": round(stats.total.current_rps, 2),
        "endpoints": {},
    }

    for name, entry in stats.entries.items():
        report["endpoints"][str(name)] = {
            "requests": entry.num_requests,
            "failures": entry.num_failures,
            "avg_ms": round(entry.avg_response_time, 2),
            "p95_ms": round(entry.get_response_time_percentile(0.95) or 0, 2),
        }

    with open(REPORT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print(f"\n[Locust] Rapport sauvegardé : {REPORT_JSON}")


# ── Utilisateur simulé ──────────────────────────────────────────────────────

class APIUser(HttpUser):
    """
    Simule un utilisateur réel naviguant sur la plateforme.
    Attend entre 0.5 et 2 secondes entre chaque requête.
    """

    host = "http://localhost:8000"
    wait_time = between(0.5, 2)

    def on_start(self):
        """Vérifie que l'API répond avant de démarrer les scénarios."""
        with self.client.get("/health", catch_response=True, name="/health (warmup)") as resp:
            if resp.status_code != 200:
                resp.failure(f"API non disponible au démarrage : {resp.status_code}")
            else:
                resp.success()

    def on_stop(self):
        """Appelé à l'arrêt de cet utilisateur simulé."""
        pass  # Le flush CSV est géré par le hook global on_locust_quit

    # ── Scénarios avec poids ───────────────────────────────────────────────

    @task(3)
    def browse_products(self):
        """Consulte le catalogue des produits (tâche fréquente)."""
        with self.client.get("/products", catch_response=True, name="/products") as resp:
            success = resp.status_code == 200
            if not success:
                resp.failure(f"Status inattendu : {resp.status_code}")
            _record("GET", "/products", "/products", resp.elapsed.total_seconds() * 1000, resp.status_code, success)

    @task(3)
    def list_users(self):
        """Consulte la liste des utilisateurs (tâche fréquente)."""
        with self.client.get("/users", catch_response=True, name="/users") as resp:
            success = resp.status_code == 200
            if not success:
                resp.failure(f"Status inattendu : {resp.status_code}")
            _record("GET", "/users", "/users", resp.elapsed.total_seconds() * 1000, resp.status_code, success)

    @task(2)
    def get_user(self):
        """Consulte le profil d'un utilisateur aléatoire (id 1–20)."""
        user_id = random.randint(1, 20)
        endpoint = f"/users/{user_id}"
        with self.client.get(endpoint, name="/users/{id}", catch_response=True) as resp:
            success = resp.status_code == 200
            if not success:
                resp.failure(f"Status inattendu : {resp.status_code}")
            _record("GET", "/users/{id}", endpoint, resp.elapsed.total_seconds() * 1000, resp.status_code, success)

    @task(2)
    def do_checkout(self):
        """Passe une commande avec un payload valide aléatoire."""
        payload = {
            "user_id": random.randint(1, 20),
            "product_id": random.randint(1, 10),
            "quantity": random.randint(1, 5),
        }
        with self.client.post("/checkout", json=payload, catch_response=True, name="/checkout") as resp:
            success = resp.status_code == 200
            if not success:
                resp.failure(f"Checkout échoué : {resp.status_code}")
            _record("POST", "/checkout", "/checkout", resp.elapsed.total_seconds() * 1000, resp.status_code, success)

    @task(1)
    def health_check(self):
        """Vérifie le heartbeat de l'API (tâche peu fréquente)."""
        with self.client.get("/health", catch_response=True, name="/health") as resp:
            success = resp.status_code == 200
            if not success:
                resp.failure(f"Health check échoué : {resp.status_code}")
            _record("GET", "/health", "/health", resp.elapsed.total_seconds() * 1000, resp.status_code, success)
