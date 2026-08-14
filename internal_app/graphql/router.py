"""
Strawberry GraphQL Router for FastAPI integration.
Provides interactive GraphiQL interface at /graphql.
"""

from strawberry.fastapi import GraphQLRouter
from internal_app.graphql.schema import schema

graphql_router = GraphQLRouter(schema, graphql_ide="graphiql")
