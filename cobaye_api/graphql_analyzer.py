"""Simple GraphQL analysis utilities: introspection and lightweight query analysis.

This module provides functions to perform an introspection query against a
GraphQL endpoint and to compute a simple static "complexity" estimate for a
GraphQL query by counting fields and estimating nesting depth. It's intentionally
lightweight (no heavy GraphQL parsing dependency) so it can be used in this
project without extra install steps, though `requests` is required.
"""
from __future__ import annotations

import json
import re
from typing import Dict, Any

import requests


INTROSPECTION_QUERY = """
query IntrospectionQuery {
  __schema {
    types { name kind fields { name type { name kind ofType { name kind } } } }
  }
}
"""


def introspect_graphql_schema(url: str, timeout: float = 5.0) -> Dict[str, Any]:
    """Runs a minimal introspection query against `url` and returns the JSON.

    Returns a dict with the raw JSON response or raises requests.RequestException
    on network errors.
    """
    resp = requests.post(url, json={"query": INTROSPECTION_QUERY}, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def _estimate_depth(query: str) -> int:
    # naive depth estimate: track brace nesting ignoring strings and comments
    depth = 0
    max_depth = 0
    in_str = False
    escape = False
    for ch in query:
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            continue
        if ch == '{':
            depth += 1
            if depth > max_depth:
                max_depth = depth
        elif ch == '}':
            depth = max(depth - 1, 0)
    return max_depth


def analyze_graphql_query(query: str) -> Dict[str, Any]:
    """Return a lightweight analysis of a GraphQL query string.

    Output contains:
    - operation_count: number of 'query'/'mutation'/'subscription' tokens found
    - field_count: approximate number of fields (based on identifier regex)
    - max_depth: estimated nesting depth
    - estimated_cost: heuristic cost = field_count * (1 + max_depth*0.5)
    """
    if not isinstance(query, str):
        query = str(query or "")
    ops = re.findall(r"\b(query|mutation|subscription)\b", query, flags=re.IGNORECASE)
    # rough field count: count identifiers followed by optional params and opening brace or newline
    fields = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b(?=\s*(\(|\{|$))", query)
    field_count = max(len(fields) - len(ops), 0)
    max_depth = _estimate_depth(query)
    estimated_cost = int(field_count * (1 + max_depth * 0.5))
    return {
        "operation_count": len(ops),
        "field_count": field_count,
        "max_depth": max_depth,
        "estimated_cost": estimated_cost,
    }
