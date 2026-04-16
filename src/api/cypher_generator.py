from openai import OpenAI

from src.config import settings

GRAPH_SCHEMA = """
Node Labels and Properties:
- Act: {act_id, title, enactment_date, definition}
- Chapter: {uid, chapter_id, name, number}
- Section: {uid, number, heading, full_text}
- SubSection: {uid, identifier, text, order_idx}
- Clause: {uid, identifier, text, order_idx}
- Item: {uid, identifier, text, order_idx}
- Proviso: {uid, identifier, text, order_idx}
- Explanation: {uid, identifier, text, order_idx}
- Schedule: {uid, schedule_id, title, content}
- Amendment: {uid, act_name, notification_number, date, description, clause_number}

Relationships:
- (Act)-[:HAS_CHAPTER]->(Chapter)
- (Chapter)-[:HAS_SECTION]->(Section)
- (Section)-[:HAS_SUBSECTION]->(SubSection)
- (SubSection)-[:HAS_CLAUSE]->(Clause)
- (Clause)-[:HAS_ITEM]->(Item)
- (SubSection|Clause|Item)-[:HAS_PROVISO]->(Proviso)
- (SubSection|Clause|Item)-[:HAS_EXPLANATION]->(Explanation)
- (Act)-[:HAS_SCHEDULE]->(Schedule)
- (Amendment)-[:AMENDS {operation}]->(Section|SubSection|Clause|Item|Proviso|Explanation)
- (Section)-[:REFERENCES]->(Section)

The AMENDS relationship has an 'operation' property with values: 'substitution', 'insertion', 'omission', or 'amendment'.
Amendments link DIRECTLY to the specific node they affect — not to the Act.

Notes:
- Section.number is a string (e.g., "2", "3A", "149")
- Chapter.number is an integer for ordering
- The Act is "THE COMPANIES ACT, 2013" with act_id "ACT NO. 18 OF 2013"
- SubSection identifiers are numeric strings like "1", "2", "3"
- Clause identifiers are lowercase letters like "a", "b", "c"
- Item identifiers are roman numerals or uppercase letters like "i", "ii", "A", "B"
- Node UIDs are path-based (e.g., sec_149__ss_6__cl_a for Section 149, SubSection 6, Clause a)
- full_text on Section contains the concatenated text of all its children for search
"""

EXAMPLE_QUERIES = """
Examples:

Q: What is Section 135 about?
Cypher: MATCH (s:Section {number: '135'}) RETURN s.heading AS heading, s.full_text AS text

Q: List all chapters
Cypher: MATCH (a:Act)-[:HAS_CHAPTER]->(c:Chapter) RETURN c.chapter_id AS id, c.name AS name ORDER BY c.number

Q: What are the sub-sections of Section 149?
Cypher: MATCH (s:Section {number: '149'})-[:HAS_SUBSECTION]->(ss:SubSection) RETURN ss.identifier AS subsection, ss.text AS text ORDER BY ss.order_idx

Q: Which sections have been amended?
Cypher: MATCH (am:Amendment)-[:AMENDS]->(target) WHERE target:Section OR target:SubSection OR target:Clause WITH am, CASE WHEN target:Section THEN target.number ELSE head([x IN split(target.uid, '__') WHERE x STARTS WITH 'sec_']) END AS sec_id RETURN DISTINCT sec_id AS section, count(am) AS amendment_count ORDER BY amendment_count DESC LIMIT 30

Q: What substitutions were made to Section 149?
Cypher: MATCH (am:Amendment)-[r:AMENDS {operation: 'substitution'}]->(target) WHERE target.uid STARTS WITH 'sec_149' RETURN am.description AS description, r.operation AS operation, labels(target)[0] AS target_type

Q: Show all insertions in the Act
Cypher: MATCH (am:Amendment)-[r:AMENDS {operation: 'insertion'}]->(target) RETURN am.description AS description, labels(target)[0] AS target_type, target.uid AS target LIMIT 30

Q: Show provisos in Section 149
Cypher: MATCH (s:Section {number: '149'})-[*1..3]->(p:Proviso) RETURN p.text AS proviso_text, p.identifier AS type

Q: What sections does Section 2 reference?
Cypher: MATCH (s:Section {number: '2'})-[:REFERENCES]->(ref:Section) RETURN ref.number AS referenced_section, ref.heading AS heading

Q: Find sections related to "director"
Cypher: MATCH (s:Section) WHERE toLower(s.heading) CONTAINS 'director' OR toLower(s.full_text) CONTAINS 'director' RETURN s.number AS section, s.heading AS heading LIMIT 20

Q: What amendments were made by Act 1 of 2018?
Cypher: MATCH (am:Amendment)-[r:AMENDS]->(target) WHERE am.act_name CONTAINS '1 of 2018' RETURN am.description AS description, r.operation AS operation, labels(target)[0] AS target_type, target.uid AS target LIMIT 20

Q: Show the hierarchy of Section 135
Cypher: MATCH path = (s:Section {number: '135'})-[*1..4]->(child) RETURN [node IN nodes(path) | labels(node)[0]] AS types, [node IN nodes(path) | coalesce(node.identifier, node.number, '')] AS identifiers, last(nodes(path)).text AS text

Q: How many sections are in Chapter X?
Cypher: MATCH (c:Chapter {chapter_id: 'CHAPTER X'})-[:HAS_SECTION]->(s:Section) RETURN count(s) AS section_count
"""

SYSTEM_PROMPT = f"""You are an expert at translating natural language questions about Indian legal Acts into Neo4j Cypher queries.

{GRAPH_SCHEMA}

{EXAMPLE_QUERIES}

Rules:
1. Return ONLY the Cypher query, no explanation or markdown formatting.
2. Always use string values for Section.number (e.g., '135' not 135).
3. Use case-insensitive matching (toLower) for text searches.
4. Limit results to 50 unless the user asks for a specific count.
5. Use variable-length paths [*1..N] to traverse the hierarchy when the exact depth is unknown.
6. For broad text searches, search Section.full_text or Section.heading.
7. Always include meaningful return aliases.
8. If the question is ambiguous, prefer a broader query that returns useful context.
"""

ANSWER_SYSTEM_PROMPT = """You are a legal knowledge assistant. Given a user's question and the raw query results from a legal knowledge graph about the Indian Companies Act, 2013, provide a clear, well-structured answer.

Rules:
1. Be concise but thorough.
2. Reference specific section numbers when available.
3. Quote relevant legal text when it directly answers the question.
4. If results are empty, say so and suggest alternative queries.
5. Format the answer in markdown for readability.
"""


def generate_cypher(natural_query: str) -> str:
    client = OpenAI(api_key=settings.openai_api_key)
    response = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": natural_query},
        ],
        temperature=0,
        max_tokens=500,
    )
    cypher = response.choices[0].message.content.strip()
    # Strip markdown code fences if present
    if cypher.startswith("```"):
        lines = cypher.split("\n")
        cypher = "\n".join(lines[1:-1] if lines[-1] == "```" else lines[1:])
    return cypher.strip()


def summarize_results(question: str, results: list[dict]) -> str:
    if not results:
        return "No results found for your query."

    results_text = "\n".join(str(r) for r in results[:30])

    client = OpenAI(api_key=settings.openai_api_key)
    response = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": ANSWER_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Question: {question}\n\nQuery Results:\n{results_text}",
            },
        ],
        temperature=0.2,
        max_tokens=1000,
    )
    return response.choices[0].message.content.strip()
