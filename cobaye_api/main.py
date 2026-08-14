"""
API cobaye FastAPI pour la plateforme AI-Powered API Monitoring & Self-Healing.
Simule un service e-commerce avec utilisateurs, produits et commandes.
Toutes les données sont stockées en mémoire (pas de base de données).
"""

import asyncio
import csv
import json
import logging
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator
import joblib

from dotenv import load_dotenv
load_dotenv()  # charge .env avant tout import qui lit os.getenv

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from faker import Faker
from sqlalchemy.orm import Session

from cobaye_api.db import (
    SessionLocal,
    init_db,
    UserModel,
    ProductModel,
    OrderModel,
)
from cobaye_api.schemas import (
    User, UserCreate,
    Product,
    Order, OrderStatus, CheckoutPayload,
    HealthResponse,
)
from cobaye_api.chaos import with_chaos
from cobaye_api.graphql_analyzer import analyze_graphql_query, introspect_graphql_schema
try:
    from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
    PROM_AVAILABLE = True
except Exception:
    PROM_AVAILABLE = False

from starlette.responses import Response
from starlette.middleware.base import BaseHTTPMiddleware

# OpenTelemetry (optional)
try:
    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor, ConsoleSpanExporter
    TRACING_AVAILABLE = True
except Exception:
    TRACING_AVAILABLE = False


if PROM_AVAILABLE:
    # Prometheus metrics (handled safely if already registered)
    try:
        REQUEST_COUNT = Counter("api_requests_total", "Total number of HTTP requests", ["method", "endpoint", "http_status"])
        REQUEST_LATENCY = Histogram("api_request_latency_seconds", "Request latency in seconds", ["method", "endpoint"])
        GRAPHQL_OP_COUNT = Counter("graphql_operations_total", "Total GraphQL operations", ["operation"])
        GRAPHQL_LATENCY = Histogram("graphql_request_latency_seconds", "GraphQL request latency in seconds", ["operation"])
        GRAPHQL_ESTIMATED_COST = Histogram("graphql_estimated_cost", "Estimated GraphQL query cost")
    except Exception:
        from prometheus_client import REGISTRY
        REQUEST_COUNT = REGISTRY._names_to_collectors.get("api_requests_total", Counter("api_requests_total_fallback", "Total requests fallback", ["method", "endpoint", "http_status"]))
        REQUEST_LATENCY = REGISTRY._names_to_collectors.get("api_request_latency_seconds", Histogram("api_request_latency_seconds_fallback", "Request latency fallback", ["method", "endpoint"]))
        GRAPHQL_OP_COUNT = REGISTRY._names_to_collectors.get("graphql_operations_total", Counter("graphql_operations_total_fallback", "Total GraphQL ops fallback", ["operation"]))
        GRAPHQL_LATENCY = REGISTRY._names_to_collectors.get("graphql_request_latency_seconds", Histogram("graphql_request_latency_seconds_fallback", "GraphQL latency fallback", ["operation"]))
        GRAPHQL_ESTIMATED_COST = REGISTRY._names_to_collectors.get("graphql_estimated_cost", Histogram("graphql_estimated_cost_fallback", "Estimated GraphQL cost fallback"))

    class PrometheusMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            method = request.method
            path = request.url.path
            with REQUEST_LATENCY.labels(method=method, endpoint=path).time():
                # create a tracing span
                tracer = trace.get_tracer(__name__)
                with tracer.start_as_current_span(f"{method} {path}"):
                    response = await call_next(request)
            status = str(response.status_code)
            REQUEST_COUNT.labels(method=method, endpoint=path, http_status=status).inc()
            return response
else:
    # no-op metrics for environments without prometheus_client installed
    class _NoopMetric:
        def labels(self, *args, **kwargs):
            return self

        def inc(self, *args, **kwargs):
            return None

        from contextlib import contextmanager

        @contextmanager
        def time(self):
            yield


    REQUEST_COUNT = _NoopMetric()
    REQUEST_LATENCY = _NoopMetric()
    GRAPHQL_OP_COUNT = _NoopMetric()
    GRAPHQL_LATENCY = _NoopMetric()
    GRAPHQL_ESTIMATED_COST = _NoopMetric()

if TRACING_AVAILABLE:
    trace.set_tracer_provider(TracerProvider(resource=Resource.create({"service.name": "cobaye_api"})))
    trace.get_tracer_provider().add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
else:
    # noop tracer replacement
    class _NoopSpan:
        def __enter__(self):
            return None

        def __exit__(self, exc_type, exc_val, exc_tb):
            return False


    class _NoopTracer:
        def start_as_current_span(self, name):
            return _NoopSpan()


    class _NoopTraceModule:
        def get_tracer(self, name=None):
            return _NoopTracer()

    trace = _NoopTraceModule()

# ── Initialisation ──────────────────────────────────────────────────────────

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("cobaye_api")

fake = Faker("fr_FR")
Faker.seed(42)  # reproductibilité des données fictives

APP_VERSION = "1.0.0"
APP_START_TIME = time.time()

app = FastAPI(
    title="Cobaye API",
    description="API de simulation pour la plateforme de monitoring AI-Powered.",
    version=APP_VERSION,
    docs_url="/docs",
    openapi_url="/openapi.json",
)

if PROM_AVAILABLE:
    app.add_middleware(PrometheusMiddleware)

try:
    from internal_app.main import internal_app
    app.mount("/internal", internal_app)
except Exception as exc:
    logger.warning(f"Could not mount internal_app: {exc}")



templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))

# lazy-loaded ML models — keyed by api_type/model_name
_ML_MODELS: dict[str, Any] = {
    # GraphQL models
    'gql_iforest': None,
    'gql_rf_latency': None,
    'gql_gbr_latency': None,
    # REST models
    'rest_iforest': None,
    'rest_rf_latency': None,
    'rest_logreg_success': None,
    # Legacy aliases kept for backward compatibility
    'iforest': None,
    'rf_latency': None,
}

_MODELS_DIR = Path(__file__).resolve().parent.parent / 'ai_engine' / 'models'


def _load_ml_models() -> dict[str, Any]:
    """Lazy-load all ML models from ai_engine/models/. Returns the model dict."""
    _model_files = {
        'gql_iforest':        'gql_iforest.pkl',
        'gql_rf_latency':     'gql_rf_latency.pkl',
        'gql_gbr_latency':    'gql_gbr_latency.pkl',
        'rest_iforest':       'rest_iforest.pkl',
        'rest_rf_latency':    'rest_rf_latency.pkl',
        'rest_logreg_success':'rest_logreg_success.pkl',
    }
    for key, filename in _model_files.items():
        if _ML_MODELS[key] is None:
            try:
                _ML_MODELS[key] = joblib.load(_MODELS_DIR / filename)
            except Exception:
                _ML_MODELS[key] = None
    # Keep legacy aliases in sync
    _ML_MODELS['iforest'] = _ML_MODELS['gql_iforest']
    _ML_MODELS['rf_latency'] = _ML_MODELS['gql_rf_latency']
    return _ML_MODELS

# ── Database helpers ───────────────────────────────────────────────────────

def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _generate_users() -> list[UserModel]:
    """Génère 20 utilisateurs fictifs pour initialiser la base."""
    users = []
    for i in range(1, 21):
        users.append(
            UserModel(
                name=fake.name(),
                email=fake.email(),
                created_at=fake.date_time_this_year(tzinfo=timezone.utc),
            )
        )
    return users


def _generate_products() -> list[ProductModel]:
    """Génère 10 produits fictifs pour initialiser la base."""
    products = []
    for _ in range(1, 11):
        products.append(
            ProductModel(
                name=fake.catch_phrase(),
                price=round(fake.pyfloat(min_value=5, max_value=500, right_digits=2), 2),
                stock=fake.random_int(min=0, max=200),
            )
        )
    return products


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
METRICS_CSV = DATA_DIR / "metrics.csv"
LOCUST_REPORT_JSON = DATA_DIR / "locust_report.json"


def seed_database(db: Session) -> None:
    if db.query(UserModel).count() == 0:
        db.add_all(_generate_users())
    if db.query(ProductModel).count() == 0:
        db.add_all(_generate_products())
    db.commit()


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    sorted_values = sorted(values)
    k = (len(sorted_values) - 1) * percentile / 100
    f = int(k)
    c = min(f + 1, len(sorted_values) - 1)
    if f == c:
        return float(sorted_values[f])
    d0 = sorted_values[f] * (c - k)
    d1 = sorted_values[c] * (k - f)
    return float(d0 + d1)


def summarize_metrics() -> dict[str, Any]:
    if not METRICS_CSV.exists():
        return {
            "total_requests": 0,
            "total_failures": 0,
            "success_rate": 0.0,
            "error_rate": 0.0,
            "status_counts": {},
            "avg_response_time_ms": 0.0,
            "median_response_time_ms": 0.0,
            "p95_response_time_ms": 0.0,
            "p99_response_time_ms": 0.0,
            "endpoints": {},
        }

    response_times: list[float] = []
    status_counts: dict[str, int] = {}
    endpoint_counts: dict[str, int] = {}
    failures = 0
    total = 0

    with METRICS_CSV.open(newline="", encoding="utf-8") as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            total += 1
            status = row.get("status_code", "") or ""
            status_counts[status] = status_counts.get(status, 0) + 1
            endpoint = row.get("endpoint", "") or ""
            endpoint_counts[endpoint] = endpoint_counts.get(endpoint, 0) + 1
            success_raw = row.get("success") or "False"
            success = str(success_raw).lower() in {"true", "1", "yes"}
            if not success:
                failures += 1
            try:
                response_times.append(float(row.get("response_time_ms") or 0))
            except (ValueError, TypeError):
                continue

    if response_times:
        avg = statistics.mean(response_times)
        median = statistics.median(response_times)
        p95 = _percentile(response_times, 95)
        p99 = _percentile(response_times, 99)
    else:
        avg = median = p95 = p99 = 0.0

    return {
        "total_requests": total,
        "total_failures": failures,
        "success_rate": round((total - failures) / total * 100, 2) if total else 0.0,
        "error_rate": round(failures / total * 100, 2) if total else 0.0,
        "status_counts": status_counts,
        "avg_response_time_ms": round(avg, 2),
        "median_response_time_ms": round(median, 2),
        "p95_response_time_ms": round(p95, 2),
        "p99_response_time_ms": round(p99, 2),
        "endpoints": endpoint_counts,
    }


def load_locust_report() -> dict[str, Any] | None:
    if not LOCUST_REPORT_JSON.exists():
        return None

    try:
        with LOCUST_REPORT_JSON.open(encoding="utf-8") as file:
            return json.load(file)
    except (ValueError, OSError):
        return None


def load_recent_metrics(limit: int = 50) -> list[dict[str, Any]]:
    if not METRICS_CSV.exists():
        return []

    rows: list[dict[str, Any]] = []
    with METRICS_CSV.open(newline="", encoding="utf-8") as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            try:
                status_code = int(row.get("status_code") or 0)
            except (ValueError, TypeError):
                status_code = row.get("status_code", "") or ""
            try:
                response_time_ms = float(row.get("response_time_ms") or 0)
            except (ValueError, TypeError):
                response_time_ms = 0.0
            success_raw = row.get("success") or "False"
            rows.append(
                {
                    "timestamp": row.get("timestamp", "") or "",
                    "endpoint": row.get("endpoint", "") or "",
                    "status_code": status_code,
                    "response_time_ms": response_time_ms,
                    "success": str(success_raw).lower() in {"true", "1", "yes"},
                    "request_type": row.get("request_type", "") or "GET",
                    "name": row.get("name", "") or "",
                }
            )
    return rows[-limit:]


def summarize_graphql_dataset() -> dict[str, Any]:
    """Summarize the generated GraphQL results CSV for quick dashboard display."""
    gql_file = DATA_DIR / "graphql_results_generated.csv"
    if not gql_file.exists():
        return {
            "total": 0,
            "avg_latency_ms": 0.0,
            "p95_latency_ms": 0.0,
            "estimated_cost_avg": 0.0,
            "by_operation": {},
        }

    latencies = []
    costs = []
    op_counts = {}
    rows = []
    with gql_file.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                lat = float(row.get("latency_ms", 0) or 0)
            except ValueError:
                lat = 0.0
            try:
                cost = float(row.get("estimated_cost", 0) or 0)
            except ValueError:
                cost = 0.0
            op = row.get("operation", "unknown")
            latencies.append(lat)
            costs.append(cost)
            op_counts[op] = op_counts.get(op, 0) + 1
            rows.append({"timestamp": row.get("timestamp", ""), "operation": op, "latency_ms": lat, "estimated_cost": cost, "query_sample": row.get("query_sample", "")[:200]})

    def _p95(v):
        if not v:
            return 0.0
        s = sorted(v)
        k = int(len(s) * 0.95) - 1
        k = max(0, min(k, len(s) - 1))
        return round(s[k], 3)

    avg_lat = round((sum(latencies) / len(latencies)) if latencies else 0.0, 3)
    avg_cost = round((sum(costs) / len(costs)) if costs else 0.0, 3)

    return {
        "total": len(latencies),
        "avg_latency_ms": avg_lat,
        "p95_latency_ms": _p95(latencies),
        "estimated_cost_avg": avg_cost,
        "by_operation": op_counts,
        "recent": rows[-25:],
    }


@app.on_event("startup")
async def on_startup() -> None:
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()

# ── CSV writer (thread-safe append) ─────────────────────────────────────────

import threading
_csv_lock = threading.Lock()

def _append_metric(endpoint: str, method: str, status_code: int,
                   response_time_ms: float, success: bool) -> None:
    """Appends one row to data/metrics.csv for real-time dashboard consumption."""
    # Skip internal monitoring calls to avoid noise
    if endpoint.startswith(("/metrics", "/dashboard", "/ws/", "/api/alerts", "/docs", "/openapi")):
        return
    try:
        file_exists = METRICS_CSV.exists() and METRICS_CSV.stat().st_size > 0
        with _csv_lock:
            with METRICS_CSV.open("a", newline="", encoding="utf-8") as f:
                import csv as _csv
                writer = _csv.writer(f)
                if not file_exists:
                    writer.writerow(["timestamp", "endpoint", "response_time_ms",
                                     "status_code", "success"])
                writer.writerow([
                    datetime.now(tz=timezone.utc).isoformat(),
                    endpoint,
                    response_time_ms,
                    status_code,
                    success,
                ])
    except Exception:
        pass  # never crash the request pipeline

# ── Middleware de logging ────────────────────────────────────────────────────

@app.middleware("http")
async def log_requests(request: Request, call_next):
    """
    Middleware qui logue chaque requête HTTP avec méthode, chemin,
    code de statut et durée en millisecondes.
    Écrit également dans data/metrics.csv pour le dashboard temps réel.
    """
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    logger.info(
        f"{request.method} {request.url.path} "
        f"→ {response.status_code} ({duration_ms}ms)"
    )
    success = response.status_code < 400
    _append_metric(request.url.path, request.method,
                   response.status_code, duration_ms, success)
    return response

# ── Routes ───────────────────────────────────────────────────────────────────

@app.get("/health", response_model=HealthResponse, tags=["Monitoring"])
@with_chaos("GET /health")
async def health_check():
    """
    Retourne le statut de l'API, la version et l'uptime en secondes.
    Utilisé comme heartbeat par les outils de monitoring.
    """
    return HealthResponse(
        status="ok",
        version=APP_VERSION,
        uptime_seconds=round(time.time() - APP_START_TIME, 2),
    )


_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def _read_template(name: str) -> str:
    return (_TEMPLATES_DIR / name).read_text(encoding="utf-8")


@app.get("/dashboard", response_class=HTMLResponse, tags=["Dashboard"])
async def dashboard(request: Request):
    """General monitoring dashboard."""
    return HTMLResponse(_read_template("dashboard_general.html"))


@app.get("/dashboard/rest", response_class=HTMLResponse, tags=["Dashboard"])
async def dashboard_rest(request: Request):
    """REST API monitoring dashboard."""
    return HTMLResponse(_read_template("dashboard_rest.html"))


@app.get("/dashboard/graphql", response_class=HTMLResponse, tags=["Dashboard"])
async def dashboard_graphql(request: Request):
    """GraphQL monitoring dashboard."""
    return HTMLResponse(_read_template("dashboard_graphql.html"))


@app.get("/api/alerts", tags=["Dashboard"])
async def api_alerts():
    """Returns a list of active alerts derived from recent metrics and ML inference.

    Reads the last 100 rows of metrics.csv, runs ML inference on each, and returns
    alerts for:  is_anomaly=1, predicted_latency > 500ms (REST), error_rate > 5%
    """
    alerts: list[dict] = []

    if not METRICS_CSV.exists():
        return JSONResponse([])

    rows: list[dict] = []
    with METRICS_CSV.open(newline="", encoding="utf-8") as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            rows.append(row)
    rows = rows[-100:]

    models = _load_ml_models()
    rest_iforest = models.get("rest_iforest")
    rest_rf = models.get("rest_rf_latency")

    for row in rows:
        endpoint = row.get("endpoint", "unknown")
        ts = row.get("timestamp", "")
        try:
            status_code = int(row.get("status_code", 200))
        except ValueError:
            status_code = 200
        try:
            response_time_ms = float(row.get("response_time_ms", 0) or 0)
        except ValueError:
            response_time_ms = 0.0
        success_raw = row.get("success", "True")
        success = int(str(success_raw).lower() in ("true", "1", "yes"))

        # Error rate alert (per-row level: status >= 400 treated as error)
        if status_code >= 400:
            alerts.append({
                "type": "error",
                "api_type": "rest",
                "endpoint_or_operation": endpoint,
                "value": f"HTTP {status_code}",
                "timestamp": ts,
            })

        # ML-based anomaly & latency alerts
        try:
            if rest_iforest is not None:
                import pandas as _pd
                X = _pd.DataFrame([{"status_code": status_code, "success": success, "endpoint": endpoint}])
                is_anomaly = int(rest_iforest.predict(X)[0] == -1)
                if is_anomaly:
                    alerts.append({
                        "type": "anomaly",
                        "api_type": "rest",
                        "endpoint_or_operation": endpoint,
                        "value": "ML anomaly detected",
                        "timestamp": ts,
                    })
        except Exception:
            pass

        try:
            if rest_rf is not None:
                import pandas as _pd
                X_rf = _pd.DataFrame([{"status_code": status_code, "success": success, "endpoint": endpoint}])
                pred_lat = float(rest_rf.predict(X_rf)[0])
                if pred_lat > 500:
                    alerts.append({
                        "type": "latency",
                        "api_type": "rest",
                        "endpoint_or_operation": endpoint,
                        "value": f"{pred_lat:.1f} ms predicted",
                        "timestamp": ts,
                    })
        except Exception:
            pass

    # Also check GraphQL data for predicted latency > 300 alerts
    gql_file = DATA_DIR / "graphql_results_generated.csv"
    if gql_file.exists():
        gql_rows: list[dict] = []
        with gql_file.open(newline="", encoding="utf-8") as gf:
            reader = csv.DictReader(gf)
            for r in reader:
                gql_rows.append(r)
        gql_rows = gql_rows[-100:]

        gql_iforest = models.get("gql_iforest")
        gql_rf = models.get("gql_rf_latency")

        for row in gql_rows:
            op = row.get("operation", "unknown")
            ts = row.get("timestamp", "")
            try:
                est_cost = float(row.get("estimated_cost", 0) or 0)
            except ValueError:
                est_cost = 0.0
            try:
                lat = float(row.get("latency_ms", 0) or 0)
            except ValueError:
                lat = 0.0

            op_code = {"query": 0, "mutation": 1, "subscription": 2}.get(op, 0)
            features = [[est_cost, 0.0, 0.0, op_code]]

            try:
                if gql_iforest is not None:
                    is_anomaly = int(gql_iforest.predict(features)[0] == -1)
                    if is_anomaly:
                        alerts.append({
                            "type": "anomaly",
                            "api_type": "graphql",
                            "endpoint_or_operation": op,
                            "value": "ML anomaly detected",
                            "timestamp": ts,
                        })
            except Exception:
                pass

            try:
                if gql_rf is not None:
                    pred_lat = float(gql_rf.predict(features)[0])
                    if pred_lat > 300:
                        alerts.append({
                            "type": "latency",
                            "api_type": "graphql",
                            "endpoint_or_operation": op,
                            "value": f"{pred_lat:.1f} ms predicted",
                            "timestamp": ts,
                        })
            except Exception:
                pass

    # Deduplicate: keep last 20 distinct (type, api_type, endpoint_or_operation) combos
    seen_keys: set = set()
    deduped: list[dict] = []
    for alert in reversed(alerts):
        key = (alert["type"], alert["api_type"], alert["endpoint_or_operation"])
        if key not in seen_keys:
            seen_keys.add(key)
            deduped.append(alert)
        if len(deduped) >= 20:
            break

    return JSONResponse(deduped)


@app.post("/api/explain-alert", tags=["Dashboard"])
async def explain_alert(request: Request):
    """
    Calls the LLM Advisor to explain a real-time ML alert detected on the monitoring platform.
    Receives alert context (type, endpoint, value, latency) and returns AI analysis.
    Falls back to the expert heuristic engine if the LLM API is unavailable.
    """
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON body"}, status_code=400)

    alert_type      = body.get("type", "anomaly")
    endpoint        = body.get("endpoint_or_operation", "/unknown")
    value           = body.get("value", "")
    latency_ms      = body.get("latency_ms")
    api_type        = body.get("api_type", "REST").upper()

    # Build a meaningful title and error message from the alert data
    type_labels = {
        "anomaly": "Anomalie ML détectée",
        "latency": "Latence excessive détectée",
        "error":   "Taux d'erreur critique détecté",
    }
    title = f"{type_labels.get(alert_type, 'Alerte')} sur {api_type} {endpoint}"
    error_message = value or f"Alerte de type '{alert_type}' générée par le moteur ML"

    severity = "CRITICAL" if alert_type == "anomaly" else ("HIGH" if alert_type == "latency" else "MEDIUM")

    try:
        from internal_app.llm_advisor import analyze_incident_with_llm
        result = analyze_incident_with_llm(
            title=title,
            endpoint=endpoint,
            error_message=error_message,
            latency_ms=float(latency_ms) if latency_ms else None,
            severity=severity,
        )
        return JSONResponse(result)
    except Exception as exc:
        logger.warning(f"LLM explain-alert failed: {exc}")
        return JSONResponse({"error": str(exc)}, status_code=500)


@app.get("/metrics", tags=["Monitoring"])
async def metrics():
    """Renvoie les métriques de monitoring agrégées au format JSON."""
    return {
        "summary": summarize_metrics(),
        "locust_report": load_locust_report(),
    }


@app.get("/metrics/report", tags=["Monitoring"])
async def metrics_report():
    """Renvoie le dernier rapport Locust disponible et un résumé des métriques."""
    return {
        "summary": summarize_metrics(),
        "locust_report": load_locust_report(),
    }


@app.get("/metrics/realtime", tags=["Monitoring"])
async def metrics_realtime():
    """Renvoie les métriques en temps réel, y compris le dernier flux de requêtes."""
    return {
        "summary": summarize_metrics(),
        "locust_report": load_locust_report(),
        "recent_requests": load_recent_metrics(50),
        "updated_at": datetime.now(tz=timezone.utc).isoformat(),
    }


@app.get("/metrics/prometheus", tags=["Monitoring"])
async def metrics_prometheus():
    """Expose Prometheus-format metrics collected in-process."""
    data = generate_latest()
    return Response(content=data, media_type=CONTENT_TYPE_LATEST)


@app.websocket("/ws/metrics")
async def websocket_metrics(websocket: WebSocket):
    """Flux WebSocket des métriques d'API pour un tableau de bord temps réel."""
    await websocket.accept()
    try:
        while True:
            payload = {
                "summary": summarize_metrics(),
                "gql_summary": summarize_graphql_dataset(),
                "updated_at": datetime.now(tz=timezone.utc).isoformat(),
            }
            await websocket.send_json(payload)
            await asyncio.sleep(2.0)
    except (WebSocketDisconnect, RuntimeError):
        return


@app.get("/metrics/graphql", tags=["Monitoring"])
async def metrics_graphql():
    """Expose a small summary of the generated GraphQL results dataset for the dashboard."""
    return summarize_graphql_dataset()


@app.post('/ml/infer/graphql', tags=['ML'])
@with_chaos("POST /ml/infer/graphql")
async def ml_infer_graphql(request: Request):
    """Infer latency prediction and anomaly score for a GraphQL request.

    Accepts JSON with either raw features or a `query` field. Example:
      {"query":"{ orders { id total } }"}
      {"estimated_cost":10, "response_size_bytes":1200, "field_count":5, "operation":"query"}
    """
    body = await request.json()
    # prefer supplied features
    est_cost = body.get('estimated_cost')
    response_size = body.get('response_size_bytes')
    field_count = body.get('field_count')
    op = body.get('operation')
    query = body.get('query')

    if query and (est_cost is None or field_count is None):
        analysis = analyze_graphql_query(query)
        est_cost = est_cost or analysis.get('estimated_cost', 0)
        field_count = field_count or analysis.get('max_depth', 1)
        # crude op detection
        if not op:
            if 'mutation' in query.lower():
                op = 'mutation'
            else:
                op = 'query'

    # default fallback
    try:
        est_cost = float(est_cost)
    except Exception:
        est_cost = 0.0
    try:
        response_size = float(response_size or 0.0)
    except Exception:
        response_size = 0.0
    try:
        field_count = float(field_count or 0.0)
    except Exception:
        field_count = 0.0

    op_code = 0
    if op:
        op_code = {'query': 0, 'mutation': 1, 'subscription': 2}.get(op, 0)

    models = _load_ml_models()
    features = [[est_cost, response_size, field_count, op_code]]

    rf = models.get('rf_latency')
    iforest = models.get('iforest')

    pred_latency = None
    anomaly_score = None
    is_anomaly = None
    try:
        if rf is not None:
            pred_latency = float(rf.predict(features)[0])
    except Exception:
        pred_latency = None

    try:
        if iforest is not None:
            # decision_function: higher == more normal; invert for anomaly score
            score = float(iforest.decision_function(features)[0])
            anomaly_score = score
            is_anomaly = int(iforest.predict(features)[0] == -1)
    except Exception:
        anomaly_score = None
        is_anomaly = None

    return JSONResponse({
        'predicted_latency_ms': pred_latency,
        'anomaly_score': anomaly_score,
        'is_anomaly': is_anomaly,
        'used_features': {'estimated_cost': est_cost, 'response_size_bytes': response_size, 'field_count': field_count, 'operation': op},
    })


@app.post('/ml/infer/rest', tags=['ML'])
@with_chaos("POST /ml/infer/rest")
async def ml_infer_rest(request: Request):
    """Infer latency prediction, anomaly score, and success probability for a REST request.

    Accepts JSON with REST request features. Example:
      {"endpoint": "/checkout", "status_code": 200, "response_time_ms": 45.0}
      {"endpoint": "/users/{id}", "status_code": 504, "response_time_ms": 1200.0}
    """
    body = await request.json()

    # Extract features
    endpoint = str(body.get('endpoint', '/unknown'))
    status_code = int(body.get('status_code', 200))
    response_time_ms = float(body.get('response_time_ms', 0.0))
    # success defaults to True when status_code < 400 if not provided
    success_raw = body.get('success')
    if success_raw is None:
        success = int(status_code < 400)
    else:
        success = int(str(success_raw).lower() in ('true', '1', 'yes'))

    models = _load_ml_models()

    # ── Anomaly detection (IsolationForest pipeline) ──
    anomaly_score = None
    is_anomaly = None
    rest_iforest = models.get('rest_iforest')
    if rest_iforest is not None:
        try:
            import pandas as _pd
            X_rest = _pd.DataFrame([{
                'response_time_ms': response_time_ms,
                'status_code': status_code,
                'success': success,
                'endpoint': endpoint,
            }])
            anomaly_score = float(rest_iforest.decision_function(X_rest)[0])
            is_anomaly = int(rest_iforest.predict(X_rest)[0] == -1)
        except Exception:
            pass

    # ── Latency prediction (RandomForest pipeline) ──
    pred_latency = None
    rest_rf = models.get('rest_rf_latency')
    if rest_rf is not None:
        try:
            import pandas as _pd
            X_rf = _pd.DataFrame([{
                'status_code': status_code,
                'success': success,
                'endpoint': endpoint,
            }])
            pred_latency = float(rest_rf.predict(X_rf)[0])
        except Exception:
            pass

    # ── Success probability (LogisticRegression pipeline) ──
    success_proba = None
    rest_logreg = models.get('rest_logreg_success')
    if rest_logreg is not None:
        try:
            import pandas as _pd
            X_cls = _pd.DataFrame([{
                'response_time_ms': response_time_ms,
                'status_code': status_code,
                'endpoint': endpoint,
            }])
            proba = rest_logreg.predict_proba(X_cls)[0]
            # index 1 = success class
            success_proba = round(float(proba[1]), 4)
        except Exception:
            pass

    return JSONResponse({
        'api_type': 'rest',
        'predicted_latency_ms': pred_latency,
        'anomaly_score': anomaly_score,
        'is_anomaly': is_anomaly,
        'success_probability': success_proba,
        'used_features': {
            'endpoint': endpoint,
            'status_code': status_code,
            'response_time_ms': response_time_ms,
            'success': success,
        },
    })


@app.post("/analyze/graphql", tags=["Analysis"])
async def analyze_graphql(request: Request):
    """Analyse un corps GraphQL simple envoyé en JSON.

    Corps attendu: {"url": "http://.../graphql", "query": "...", "introspect": true}
    """
    body = await request.json()
    url = body.get("url", "http://127.0.0.1:8001/graphql")
    query = body.get("query", "")
    introspect = bool(body.get("introspect", False))
    analysis = analyze_graphql_query(query)
    result = {"analysis": analysis}
    if introspect:
        try:
            result["schema"] = introspect_graphql_schema(url)
        except Exception as e:
            result["schema_error"] = str(e)
    return JSONResponse(result)


# --- Minimal GraphQL stub endpoint for local testing --------------------------------
@app.post("/graphql", tags=["GraphQL"])
async def graphql_stub(request: Request):
    """Very small GraphQL endpoint stub that accepts a query and returns fake data.

    This is not a GraphQL server; it's only useful for local testing of the analyzer
    and load profiles (Locust). It recognizes a simple `orders` field and returns
    static structured data.
    """
    body = await request.json()
    query = body.get("query", "")
    # perform lightweight analysis and record metrics when available
    analysis = analyze_graphql_query(query)
    op_count = analysis.get("operation_count", 0)
    est_cost = analysis.get("estimated_cost", 0)
    max_depth = analysis.get("max_depth", 0)

    start = time.time()
    # naive response generation
    if "orders" in query:
        data = {
            "data": {
                "orders": [
                    {"id": 1, "total": 49.9, "status": "shipped", "items": [{"product_id": 2, "quantity": 1}]},
                    {"id": 2, "total": 129.0, "status": "processing", "items": [{"product_id": 5, "quantity": 3}]},
                ]
            }
        }
    else:
        data = {"data": {"ok": True}}
    elapsed = time.time() - start

    # update GraphQL metrics
    try:
        # treat operation label as 'query' or 'mutation' if detected
        op_label = 'unknown'
        if op_count > 0:
            # crude determination
            if 'mutation' in query.lower():
                op_label = 'mutation'
            elif 'subscription' in query.lower():
                op_label = 'subscription'
            else:
                op_label = 'query'

        GRAPHQL_OP_COUNT.labels(operation=op_label).inc(op_count or 1)
        GRAPHQL_LATENCY.labels(operation=op_label).observe(elapsed)
        GRAPHQL_ESTIMATED_COST.observe(est_cost)
    except Exception:
        pass

    return JSONResponse(data)


@app.get("/users", response_model=list[User], tags=["Users"])
@with_chaos("GET /users")
async def list_users(db: Session = Depends(get_db)):
    """Retourne la liste des utilisateurs."""
    return db.query(UserModel).all()


@app.get("/users/{user_id}", response_model=User, tags=["Users"])
@with_chaos("GET /users/{id}")
async def get_user(user_id: int, db: Session = Depends(get_db)):
    """
    Retourne le détail d'un utilisateur par son ID.
    Lève une 404 si l'utilisateur n'existe pas.

    Args:
        user_id: L'identifiant de l'utilisateur.
    """
    user = db.query(UserModel).filter(UserModel.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail=f"User {user_id} not found")
    return user


@app.post("/users", response_model=User, status_code=201, tags=["Users"])
@with_chaos("POST /users")
async def create_user(payload: UserCreate, db: Session = Depends(get_db)):
    """
    Crée un nouvel utilisateur et le stocke en mémoire.

    Args:
        payload: Nom et email du nouvel utilisateur.
    """
    new_user = UserModel(
        name=payload.name,
        email=payload.email,
        created_at=datetime.now(tz=timezone.utc),
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


@app.get("/products", response_model=list[Product], tags=["Products"])
@with_chaos("GET /products")
async def list_products(db: Session = Depends(get_db)):
    """Retourne le catalogue complet des produits."""
    return db.query(ProductModel).all()


@app.post("/checkout", response_model=Order, tags=["Orders"])
@with_chaos("POST /checkout")
async def checkout(payload: CheckoutPayload, db: Session = Depends(get_db)):
    """
    Passe une commande pour un utilisateur et un produit donnés.
    Vérifie l'existence de l'utilisateur et du produit (404 si absent).
    Retourne l'objet Order créé avec un order_id unique.

    Args:
        payload: user_id, product_id et quantity de la commande.
    """
    user = db.query(UserModel).filter(UserModel.id == payload.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail=f"User {payload.user_id} not found")

    product = db.query(ProductModel).filter(ProductModel.id == payload.product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail=f"Product {payload.product_id} not found")

    if payload.quantity <= 0:
        raise HTTPException(status_code=400, detail="Quantity must be greater than zero")

    if product.stock < payload.quantity:
        raise HTTPException(status_code=400, detail="Not enough stock for product")

    total = round(product.price * payload.quantity, 2)
    product.stock -= payload.quantity

    order = OrderModel(
        user_id=payload.user_id,
        product_id=payload.product_id,
        quantity=payload.quantity,
        total_price=total,
        status=OrderStatus.CONFIRMED.value,
        timestamp=datetime.now(tz=timezone.utc),
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


@app.get("/orders", response_model=list[Order], tags=["Orders"])
@with_chaos("GET /orders")
async def list_orders(db: Session = Depends(get_db)):
    """Retourne l'historique complet des commandes passées."""
    return db.query(OrderModel).all()
