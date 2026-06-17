# AI-Powered API Monitoring & Self-Healing Platform

Plateforme de monitoring d'API avec détection d'anomalies ML et self-healing LLM.

## Architecture

```
├── cobaye_api/          # API FastAPI cobaye (e-commerce simulé)
│   ├── main.py          # Routes + middleware logging
│   ├── chaos.py         # Injection de pannes aléatoires
│   └── schemas.py       # Modèles Pydantic v2
├── performance_tests/
│   └── locustfile.py    # Générateur de trafic (Locust)
├── ai_engine/
│   ├── eda.py           # Analyse exploratoire (script)
│   └── eda.ipynb        # Analyse exploratoire (notebook)
├── data/
│   ├── metrics.csv      # Métriques collectées
│   └── plots/           # Graphiques EDA
├── tests/
│   └── test_cobaye.py   # Tests Pytest
└── .env.example         # Variables d'environnement
```

## Installation

```bash
py -m venv venv
venv\Scripts\activate
pip install fastapi "uvicorn[standard]" pydantic faker locust pandas httpx pytest pytest-asyncio python-dotenv matplotlib seaborn nbformat ipykernel nbconvert
```

## Lancement

```bash
# Copier et configurer l'environnement
copy .env.example .env

# Démarrer l'API
uvicorn cobaye_api.main:app --reload --port 8000

# Générer du trafic (dans un autre terminal)
locust -f performance_tests/locustfile.py --headless -u 100 -r 20 --run-time 3m --host http://localhost:8000

# Lancer les tests
pytest tests/test_cobaye.py -v

# EDA
python ai_engine/eda.py
# ou ouvrir ai_engine/eda.ipynb dans Jupyter
```

## Chaos Engineering

Le module chaos injecte des pannes aléatoires sur chaque route :

| Probabilité | Comportement |
|---|---|
| 20% | Latence 0.5–3s (asyncio, non-bloquant) |
| 10% | HTTP 500 Internal Server Error |
| 5%  | HTTP 504 Gateway Timeout |
| 65% | Comportement normal |

## Résultats EDA (Bloc 1)

- **10 871 requêtes** collectées sur 3 minutes
- **Latence bimodale** : médiane 2.75ms (normal) / P95 2363ms (chaos)
- **Taux d'erreur** : 15.21% (10% HTTP 500 + 5.2% HTTP 504)
- **Taux d'anomalie** : ~20% → `contamination=0.20` pour le modèle ML
- **Throughput** : ~63 req/s stable (CV=11%)

## Roadmap

- [x] Bloc 1 — Simulation API + chaos + collecte métriques
- [x] Bloc 1 — EDA complète + notebook
- [ ] Bloc 2 — Détection d'anomalies ML (Isolation Forest / LSTM)
- [ ] Bloc 3 — Agent self-healing LLM
