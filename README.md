# Legal Knowledge Graph — Companies Act, 2013

A Neo4j knowledge graph for the Indian Companies Act, 2013 with natural language and Cypher query support powered by an LLM.

## Graph Schema Design

```
Act
 ├── Chapter (HAS_CHAPTER)
 │    └── Section (HAS_SECTION)
 │         ├── SubSection (HAS_SUBSECTION)
 │         │    ├── Clause (HAS_CLAUSE)
 │         │    │    └── Item (HAS_ITEM)
 │         │    ├── Proviso (HAS_PROVISO)
 │         │    └── Explanation (HAS_EXPLANATION)
 │         ├── Proviso (HAS_PROVISO)
 │         └── Explanation (HAS_EXPLANATION)
 └──Schedule (HAS_SCHEDULE)

Amendment ──AMENDS {operation}──> Section | SubSection | Clause | Item | Proviso | Explanation
Section ──REFERENCES──> Section  (cross-references)
```

### Node Properties

| Node | Properties |
|------|-----------|
| **Act** | `act_id`, `title`, `enactment_date`, `definition` |
| **Chapter** | `uid`, `chapter_id`, `name`, `number` |
| **Section** | `uid`, `number`, `heading`, `full_text` |
| **SubSection** | `uid`, `identifier`, `text`, `order_idx` |
| **Clause** | `uid`, `identifier`, `text`, `order_idx` |
| **Item** | `uid`, `identifier`, `text`, `order_idx` |
| **Proviso** | `uid`, `identifier` (first/further/also), `text`, `order_idx` |
| **Explanation** | `uid`, `identifier`, `text`, `order_idx` |
| **Schedule** | `uid`, `schedule_id`, `title`, `content` |
| **Amendment** | `uid`, `act_name`, `notification_number`, `date`, `description`, `clause_number` |

### AMENDS Relationship Properties

| Property | Values | Description |
|----------|--------|-------------|
| `operation` | `substitution`, `insertion`, `omission`, `amendment` | How the amendment affects the target node |

## Key Modeling Decisions

1. **Hierarchical structure mirrors legal document structure.** The Act → Chapter → Section → SubSection → Clause → Item hierarchy preserves the legal citation path (`Section 149(6)(a)(i)`), enabling precise traversal at any depth.

2. **Provisos and Explanations are separate node types.** Rather than embedding them in parent text, they are first-class nodes connected via `HAS_PROVISO` / `HAS_EXPLANATION`. This allows querying all provisos or explanations across the entire Act.

3. **Amendments link to the specific node they affect, not to the Act.** The PDF parser resolves target paths like "in sub-section (5), in clause (a)" to construct the exact target UID (e.g., `sec_40__ss_5__cl_a`). The operation type (substitution / insertion / omission) is stored as a property on the `AMENDS` relationship — not on the Amendment node — because one amendment clause can perform different operations on different targets.

4. **Cross-references between sections.** The parser extracts inter-section references (e.g., "referred to in section 133") and creates `REFERENCES` relationships, enabling graph traversal of related legal provisions.

5. **Full-text indexing on sections.** A Neo4j fulltext index on `Section.heading` and `Section.full_text` enables efficient keyword search.

6. **Node classification by text patterns.** Legal elements are classified using regex pattern matching on their leading text: `(1)` → SubSection, `(a)` → Clause, `(i)` → Item, `Provided that` → Proviso, `Explanation` → Explanation.

7. **Path-based UIDs for deterministic cross-referencing.** Node UIDs encode their full path in the hierarchy (e.g., `sec_149__ss_6__cl_a__it_i`). This allows the amendment parser to construct target UIDs from path descriptions in the PDF without querying the graph, and ensures both parsers produce matching UIDs using the same classification logic.

8. **Operation type on the AMENDS relationship, not on the node.** A single amendment clause (e.g., "25. In section 40,—") can substitute text in one sub-section and insert a new sub-section elsewhere. Putting the operation on the relationship rather than the node correctly models this — each `AMENDS` edge carries its own `operation` property.

## Prerequisites

- Python 3.13+
- [uv](https://docs.astral.sh/uv/) package manager
- Neo4j 5.x (local or remote)
- OpenAI API key (for natural language queries)

## Setup

```bash
# Install dependencies
uv sync

# Configure environment
cp .env.example .env
# Edit .env with your Neo4j credentials and OpenAI API key
```

## Usage

### 1. Load data into Neo4j

```bash
# First load (parses act.json + amendment.pdf, creates schema, loads graph)
uv run python main.py load

# Reset and reload
uv run python main.py load --reset
```

### 2. Start the API server

```bash
uv run python main.py serve

# With auto-reload for development
uv run python main.py serve --reload --port 8000
```

### 3. Query the graph

**Via API:**

```bash
# Natural language query (converted to Cypher via LLM)
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is Section 135 about?", "type": "natural"}'

# Direct Cypher query
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"query": "MATCH (s:Section {number: '\''135'\''}) RETURN s.heading, s.number", "type": "cypher"}'

# View graph schema
curl http://localhost:8000/schema
```

**Via CLI:**

```bash
# Natural language
uv run python main.py query "What are the provisions about independent directors?"

# Cypher
uv run python main.py query --cypher "MATCH (s:Section)-[:HAS_SUBSECTION]->(ss) WHERE s.number = '149' RETURN ss.text" --raw
```

### API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/query` | Execute a natural language or Cypher query |
| `GET` | `/schema` | Return the graph schema |
| `GET` | `/health` | Health check |

### Query Request Body

```json
{
  "query": "string",
  "type": "natural | cypher"
}
```

### Query Response

```json
{
  "cypher": "generated or provided Cypher",
  "raw_results": [...],
  "answer": "LLM-summarized answer (for natural queries)"
}
```

## Example Cypher Queries

```cypher
-- List all chapters
MATCH (a:Act)-[:HAS_CHAPTER]->(c:Chapter)
RETURN c.chapter_id, c.name ORDER BY c.number

-- Full hierarchy of a section
MATCH path = (s:Section {number: '149'})-[*1..4]->(child)
RETURN [n IN nodes(path) | labels(n)[0]] AS types,
       [n IN nodes(path) | coalesce(n.identifier, n.number)] AS ids,
       last(nodes(path)).text AS text

-- All amendments (any operation) targeting Section 135 or its children
MATCH (am:Amendment)-[r:AMENDS]->(target)
WHERE target.uid STARTS WITH 'sec_135'
RETURN am.description, r.operation, labels(target)[0] AS target_type

-- All substitutions across the Act
MATCH (am:Amendment)-[r:AMENDS {operation: 'substitution'}]->(target)
RETURN am.description, labels(target)[0] AS target_type, target.uid
LIMIT 20

-- Sections with the most provisos
MATCH (s:Section)-[*1..3]->(p:Proviso)
RETURN s.number, s.heading, count(p) AS proviso_count
ORDER BY proviso_count DESC LIMIT 10

-- Cross-referenced sections from Section 2
MATCH (s:Section {number: '2'})-[:REFERENCES]->(ref:Section)
RETURN ref.number, ref.heading
```

## Project Structure

```
├── src/
│   ├── config.py                # Settings (Neo4j, OpenAI)
│   ├── models.py                # Data models for graph nodes
│   ├── parsers/
│   │   ├── act_parser.py        # Parse data/act.json
│   │   └── amendment_parser.py  # Parse data/amendment.pdf
│   ├── graph/
│   │   ├── connection.py        # Neo4j driver management
│   │   ├── schema.py            # Constraints and indexes
│   │   └── loader.py            # Batch load into Neo4j
│   └── api/
│       ├── app.py               # FastAPI application
│       ├── routes.py            # Query endpoint logic
│       └── cypher_generator.py  # LLM-powered NL → Cypher
├── data/
│   ├── act.json                 # Companies Act, 2013
│   └── amendment.pdf            # Companies (Amendment) Act
├── main.py                      # CLI entry point
├── pyproject.toml
└── .env.example
```

