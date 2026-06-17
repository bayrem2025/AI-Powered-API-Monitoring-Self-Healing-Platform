"""
API cobaye FastAPI pour la plateforme AI-Powered API Monitoring & Self-Healing.
Simule un service e-commerce avec utilisateurs, produits et commandes.
Toutes les données sont stockées en mémoire (pas de base de données).
"""

import time
import logging
from datetime import datetime, timezone
from typing import Any

from dotenv import load_dotenv
load_dotenv()  # charge .env avant tout import qui lit os.getenv

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from faker import Faker

from cobaye_api.schemas import (
    User, UserCreate,
    Product,
    Order, OrderStatus, CheckoutPayload,
    HealthResponse,
)
from cobaye_api.chaos import with_chaos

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

# ── Données en mémoire ───────────────────────────────────────────────────────

def _generate_users() -> dict[int, User]:
    """Génère 20 utilisateurs fictifs et les stocke dans un dict indexé par id."""
    users = {}
    for i in range(1, 21):
        users[i] = User(
            id=i,
            name=fake.name(),
            email=fake.email(),
            created_at=fake.date_time_this_year(tzinfo=timezone.utc),
        )
    return users


def _generate_products() -> dict[int, Product]:
    """Génère 10 produits fictifs et les stocke dans un dict indexé par id."""
    products = {}
    for i in range(1, 11):
        products[i] = Product(
            id=i,
            name=fake.catch_phrase(),
            price=round(fake.pyfloat(min_value=5, max_value=500, right_digits=2), 2),
            stock=fake.random_int(min=0, max=200),
        )
    return products


# Stockage en mémoire
users_db: dict[int, User] = _generate_users()
products_db: dict[int, Product] = _generate_products()
orders_db: dict[int, Order] = {}
_order_counter: int = 1  # auto-incrément pour les IDs de commande
_user_counter: int = 21  # prochain ID utilisateur disponible

# ── Middleware de logging ────────────────────────────────────────────────────

@app.middleware("http")
async def log_requests(request: Request, call_next):
    """
    Middleware qui logue chaque requête HTTP avec méthode, chemin,
    code de statut et durée en millisecondes.
    """
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    logger.info(
        f"{request.method} {request.url.path} "
        f"→ {response.status_code} ({duration_ms}ms)"
    )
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


@app.get("/users", response_model=list[User], tags=["Users"])
@with_chaos("GET /users")
async def list_users():
    """Retourne la liste des 20 utilisateurs fictifs."""
    return list(users_db.values())


@app.get("/users/{user_id}", response_model=User, tags=["Users"])
@with_chaos("GET /users/{id}")
async def get_user(user_id: int):
    """
    Retourne le détail d'un utilisateur par son ID.
    Lève une 404 si l'utilisateur n'existe pas.

    Args:
        user_id: L'identifiant de l'utilisateur.
    """
    user = users_db.get(user_id)
    if not user:
        raise HTTPException(status_code=404, detail=f"User {user_id} not found")
    return user


@app.post("/users", response_model=User, status_code=201, tags=["Users"])
@with_chaos("POST /users")
async def create_user(payload: UserCreate):
    """
    Crée un nouvel utilisateur et le stocke en mémoire.

    Args:
        payload: Nom et email du nouvel utilisateur.
    """
    global _user_counter
    new_user = User(
        id=_user_counter,
        name=payload.name,
        email=payload.email,
        created_at=datetime.now(tz=timezone.utc),
    )
    users_db[_user_counter] = new_user
    _user_counter += 1
    return new_user


@app.get("/products", response_model=list[Product], tags=["Products"])
@with_chaos("GET /products")
async def list_products():
    """Retourne le catalogue complet des 10 produits fictifs."""
    return list(products_db.values())


@app.post("/checkout", response_model=Order, tags=["Orders"])
@with_chaos("POST /checkout")
async def checkout(payload: CheckoutPayload):
    """
    Passe une commande pour un utilisateur et un produit donnés.
    Vérifie l'existence de l'utilisateur et du produit (404 si absent).
    Retourne l'objet Order créé avec un order_id unique.

    Args:
        payload: user_id, product_id et quantity de la commande.
    """
    global _order_counter

    # Validation utilisateur
    user = users_db.get(payload.user_id)
    if not user:
        raise HTTPException(status_code=404, detail=f"User {payload.user_id} not found")

    # Validation produit
    product = products_db.get(payload.product_id)
    if not product:
        raise HTTPException(status_code=404, detail=f"Product {payload.product_id} not found")

    total = round(product.price * payload.quantity, 2)

    order = Order(
        order_id=_order_counter,
        user_id=payload.user_id,
        product_id=payload.product_id,
        quantity=payload.quantity,
        total_price=total,
        status=OrderStatus.CONFIRMED,
        timestamp=datetime.now(tz=timezone.utc),
    )
    orders_db[_order_counter] = order
    _order_counter += 1
    return order


@app.get("/orders", response_model=list[Order], tags=["Orders"])
@with_chaos("GET /orders")
async def list_orders():
    """Retourne l'historique complet des commandes passées."""
    return list(orders_db.values())
