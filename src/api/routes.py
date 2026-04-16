from enum import Enum

from pydantic import BaseModel

from src.api.cypher_generator import generate_cypher, summarize_results
from src.graph.connection import get_session


class QueryType(str, Enum):
    natural = "natural"
    cypher = "cypher"


class QueryRequest(BaseModel):
    query: str
    type: QueryType = QueryType.natural


class QueryResponse(BaseModel):
    cypher: str
    raw_results: list[dict]
    answer: str


def execute_query(request: QueryRequest) -> QueryResponse:
    if request.type == QueryType.cypher:
        cypher = request.query
    else:
        cypher = generate_cypher(request.query)

    raw_results = _run_cypher(cypher)

    answer = ""
    if request.type == QueryType.natural:
        answer = summarize_results(request.query, raw_results)
    else:
        answer = f"Returned {len(raw_results)} result(s)."

    return QueryResponse(cypher=cypher, raw_results=raw_results, answer=answer)


def _run_cypher(cypher: str) -> list[dict]:
    with get_session() as session:
        result = session.run(cypher)
        return [dict(record) for record in result]
