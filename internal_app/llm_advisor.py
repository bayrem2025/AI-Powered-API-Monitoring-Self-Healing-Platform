"""
LLM Error Advisor Module for AI-Powered API Monitoring & Self-Healing Platform.
Integrates with OpenAI / Tokensmix / Gemini APIs to analyze API errors,
explain root causes, and provide suggested code fixes for developers.
"""

import os
import json
import logging
import requests
from typing import Dict, Any, Optional

logger = logging.getLogger("llm_advisor")

DEFAULT_TOKENSMIX_URL = "https://api.tokenmix.ai/v1/chat/completions"


def get_llm_config() -> Dict[str, str]:
    api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY") or "sk-tm-0oGu6MQWNedMWOQdn9jP8lVkS9xYIQnmF5TPvXWfCykqMlwY"
    base_url = os.getenv("LLM_BASE_URL") or "https://api.tokenmix.ai/v1/chat/completions"
    model_name = os.getenv("LLM_MODEL") or "gpt-4o-mini"
    return {
        "api_key": api_key,
        "base_url": base_url,
        "model": model_name,
    }


def analyze_incident_with_llm(
    title: str,
    endpoint: str,
    error_message: Optional[str] = None,
    latency_ms: Optional[float] = None,
    severity: str = "MEDIUM",
) -> Dict[str, Any]:
    """
    Queries the LLM API to generate a developer-friendly error explanation,
    root cause analysis, code fix recommendation, and self-healing strategy.
    """
    config = get_llm_config()
    api_key = config["api_key"]

    no_error_msg = "Aucun message d'erreur spécifique fourni"
    error_display = error_message or no_error_msg

    prompt_content = f"""Tu es un expert DevOps et développeur FastAPI / GraphQL sur une plateforme d'API Monitoring et Self-Healing.
Un incident a été détecté sur l'API :
- Titre : {title}
- Endpoint : {endpoint}
- Sévérité : {severity}
- Message d'erreur : {error_display}
- Latence mesurée : {latency_ms or 0} ms

Fournis une réponse au format JSON STRICT contenant les clefs suivantes :
1. "root_cause_analysis": Une explication claire et concise pour le développeur de la cause racine probable de ce dysfonctionnement (en Français).
2. "suggested_code_fix": Un exemple de code Python FastAPI ou de configuration pour corriger le problème.
3. "recommended_strategy": Choisis parmi : "auto_retry_backoff", "circuit_breaker", "cache_fallback", "rate_limit_adjust".
4. "developer_action_steps": Une liste étape par étape des actions à effectuer pour résoudre définitivement le bug.
"""

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": config["model"],
        "messages": [
            {"role": "system", "content": "Tu es un assistant IA spécialisé dans l'analyse d'erreurs d'API et le debugging."},
            {"role": "user", "content": prompt_content},
        ],
        "temperature": 0.3,
    }

    try:
        logger.info(f"Sending LLM request to {config['base_url']} (model={config['model']})...")
        resp = requests.post(config["base_url"], json=payload, headers=headers, timeout=10.0)

        if resp.status_code == 200:
            result_json = resp.json()
            raw_text = result_json["choices"][0]["message"]["content"]
            
            # Clean markdown code blocks if wrapped in ```json ... ```
            cleaned_text = raw_text.strip()
            if cleaned_text.startswith("```json"):
                cleaned_text = cleaned_text[7:]
            if cleaned_text.startswith("```"):
                cleaned_text = cleaned_text[3:]
            if cleaned_text.endswith("```"):
                cleaned_text = cleaned_text[:-3]

            parsed = json.loads(cleaned_text.strip())
            parsed["provider"] = f"Tokenmix AI ({config['model']})"
            return parsed

        elif resp.status_code in (401, 403):
            logger.warning(
                f"LLM API key rejected (HTTP {resp.status_code}) — "
                "The key has no access to this model. Falling back to expert heuristic engine."
            )
        else:
            logger.warning(f"LLM API returned HTTP {resp.status_code}. Falling back to expert heuristic engine.")

    except Exception as exc:
        logger.warning(f"LLM API request failed: {exc}. Falling back to expert heuristic engine.")

    # Rule-based fallback if API call fails or key has no model access
    return generate_fallback_explanation(title, endpoint, error_message, latency_ms, severity)


def generate_fallback_explanation(
    title: str,
    endpoint: str,
    error_message: Optional[str] = None,
    latency_ms: Optional[float] = None,
    severity: str = "MEDIUM",
) -> Dict[str, Any]:
    """Generates expert heuristic diagnosis when offline or when LLM API call fails."""
    err_lower = (error_message or "").lower()

    if "504" in err_lower or "timeout" in err_lower or (latency_ms and latency_ms > 2000):
        return {
            "root_cause_analysis": f"Le endpoint {endpoint} subit une latence excessive ({latency_ms or '>2000'} ms) provoquant des timeouts Gateway 504. Cela est probablement dû à une requête lourde non indexée en base de données ou à une injection de chaos de latence.",
            "suggested_code_fix": f"""# Exemple de correctif avec timeout async & cache Redis / Memcached
from fastapi import HTTPException
import asyncio

async function execute_with_timeout():
    try:
        return await asyncio.wait_for(db_query(), timeout=1.5)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="Gateway Timeout - Fallback Cache active")""",
            "recommended_strategy": "cache_fallback",
            "developer_action_steps": [
                "Vérifier les index de la table en base de données SQLite/PostgreSQL.",
                "Mettre en place un cache de réponse pour les requêtes répétitives.",
                "Ajuster le paramètre de timeout du client HTTP ou du load balancer."
            ],
            "provider": "Expert Heuristic Fallback Engine"
        }
    elif "500" in err_lower or "internal" in err_lower:
        return {
            "root_cause_analysis": f"Une exception non interceptée a provoqué une erreur serveur 500 sur {endpoint}. Probable pointeur nul (NullPointer / AttributeError) ou exception levée lors de la sérialisation Pydantic.",
            "suggested_code_fix": f"""# Exemple de gestionnaire d'exception et validation de données
from fastapi import HTTPException, status

@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.error(f"Uncaught exception on {{request.url.path}}: {{exc}}")
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={{"detail": "Internal Server Error handled safely"}}
    )""",
            "recommended_strategy": "auto_retry_backoff",
            "developer_action_steps": [
                "Inspecter la pile d'exécution (stack trace) dans les logs applicatifs.",
                "Ajouter un bloc try/except autour du traitement de la requête.",
                "Valider que tous les champs requis sont correctement renseignés."
            ],
            "provider": "Expert Heuristic Fallback Engine"
        }
    else:
        return {
            "root_cause_analysis": f"Une anomalie de performance a été identifiée sur {endpoint} ({severity}). Le comportement s'écarte des métriques baseline habituelles.",
            "suggested_code_fix": f"""# Implémentation d'un coupe-circuit (Circuit Breaker)
from pybreaker import CircuitBreaker

db_breaker = CircuitBreaker(fail_max=5, reset_timeout=30)

@db_breaker
def call_external_service():
    # Effectuer l'appel réseau risqué
    pass""",
            "recommended_strategy": "circuit_breaker",
            "developer_action_steps": [
                "Consulter les métriques Prometheus de latence P95/P99.",
                "Exécuter un test de charge ciblé avec Locust.",
                "Activer le circuit breaker pour isoler le composant instable."
            ],
            "provider": "Expert Heuristic Fallback Engine"
        }
