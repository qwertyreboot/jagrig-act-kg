from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from src.api.routes import QueryRequest, QueryResponse, execute_query
from src.graph.connection import close_driver


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    close_driver()


app = FastAPI(
    title="Legal Knowledge Graph API",
    description="Query the Companies Act, 2013 knowledge graph using natural language or Cypher.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.post("/query", response_model=QueryResponse)
def query_graph(request: QueryRequest):
    try:
        return execute_query(request)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/schema")
def get_schema():
    return {
        "nodes": {
            "Act": ["act_id", "title", "enactment_date", "definition"],
            "Chapter": ["uid", "chapter_id", "name", "number"],
            "Section": ["uid", "number", "heading", "full_text"],
            "SubSection": ["uid", "identifier", "text", "order_idx"],
            "Clause": ["uid", "identifier", "text", "order_idx"],
            "Item": ["uid", "identifier", "text", "order_idx"],
            "Proviso": ["uid", "identifier", "text", "order_idx"],
            "Explanation": ["uid", "identifier", "text", "order_idx"],
            "Schedule": ["uid", "schedule_id", "title", "content"],
            "Amendment": [
                "uid",
                "act_name",
                "notification_number",
                "date",
                "description",
                "clause_number",
            ],
        },
        "relationships": [
            "Act -[HAS_CHAPTER]-> Chapter",
            "Chapter -[HAS_SECTION]-> Section",
            "Section -[HAS_SUBSECTION]-> SubSection",
            "SubSection -[HAS_CLAUSE]-> Clause",
            "Clause -[HAS_ITEM]-> Item",
            "* -[HAS_PROVISO]-> Proviso",
            "* -[HAS_EXPLANATION]-> Explanation",
            "Act -[HAS_SCHEDULE]-> Schedule",
            "Amendment -[AMENDS {operation}]-> Section|SubSection|Clause|Item|Proviso|Explanation",
            "Section -[REFERENCES]-> Section",
        ],
        "amends_operations": [
            "substitution",
            "insertion",
            "omission",
            "amendment",
        ],
    }
