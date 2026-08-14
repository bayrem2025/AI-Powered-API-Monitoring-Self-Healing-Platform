GraphQL analyzer and testing
===========================

Usage examples:

1. Analyze a query locally (no remote call):

```bash
python - <<'PY'
from cobaye_api.graphql_analyzer import analyze_graphql_query
q = 'query { orders { id total status items { product_id quantity } } }'
print(analyze_graphql_query(q))
PY
```

2. Use the FastAPI analyzer endpoint (server must be running):

```bash
curl -X POST http://127.0.0.1:8001/analyze/graphql \
  -H "Content-Type: application/json" \
  -d '{"query":"query { orders { id total } }", "introspect": false}'
```

3. Run the Locust GraphQL profile:

```bash
locust -f performance_tests/locust_graphql.py --host http://127.0.0.1:8001
```
