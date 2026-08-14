import json
from cobaye_api.graphql_analyzer import analyze_graphql_query


def test_analyze_simple_query():
    q = 'query { users { id name posts { id title } } }'
    r = analyze_graphql_query(q)
    assert r["operation_count"] == 1
    assert r["field_count"] >= 1
    assert r["max_depth"] >= 2


def test_analyze_empty_query():
    r = analyze_graphql_query("")
    assert r["operation_count"] == 0
    assert r["field_count"] == 0
    assert r["max_depth"] == 0
