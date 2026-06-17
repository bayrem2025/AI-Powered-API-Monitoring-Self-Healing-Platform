"""
Module d'injection de chaos pour l'API cobaye.
Simule des pannes aléatoires (latence, erreurs 500/504) via un décorateur async.
Contrôlé par la variable d'environnement CHAOS_ENABLED.
La latence est non-bloquante (asyncio.sleep) pour ne pas saturer uvicorn.
"""

import asyncio
import os
import random
import logging
import functools
from dotenv import load_dotenv
from fastapi import HTTPException

load_dotenv()

# Configuration du logger dédié au chaos
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger("chaos")


def _is_chaos_enabled() -> bool:
    """Vérifie si le mode chaos est activé via la variable d'environnement."""
    return os.getenv("CHAOS_ENABLED", "false").lower() == "true"


async def inject_chaos(route_path: str = "unknown") -> None:
    """
    Injecte aléatoirement une panne selon les probabilités définies :
    - 20% → latence entre 0.5 et 3 secondes (asyncio.sleep, non-bloquant)
    - 10% → HTTPException 500
    -  5% → HTTPException 504
    - 65% → comportement normal

    Args:
        route_path: Chemin de la route pour le log (ex: "GET /users").
    """
    roll = random.random()

    if roll < 0.20:
        delay = round(random.uniform(0.5, 3.0), 2)
        logger.info(f"[CHAOS] Latency injected: {delay}s on {route_path}")
        await asyncio.sleep(delay)

    elif roll < 0.30:
        logger.info(f"[CHAOS] Error 500 injected on {route_path}")
        raise HTTPException(status_code=500, detail="Internal Server Error")

    elif roll < 0.35:
        logger.info(f"[CHAOS] Error 504 injected on {route_path}")
        raise HTTPException(status_code=504, detail="Gateway Timeout")

    # else : 65% → comportement normal


def with_chaos(route_path: str):
    """
    Décorateur d'injection de chaos applicable sur une route FastAPI async.

    Usage:
        @app.get("/users")
        @with_chaos("GET /users")
        async def list_users():
            ...

    Args:
        route_path: Description de la route pour les logs.
    """
    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            if _is_chaos_enabled():
                await inject_chaos(route_path)
            return await func(*args, **kwargs)
        return wrapper
    return decorator
