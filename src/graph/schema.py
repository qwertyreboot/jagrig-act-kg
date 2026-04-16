from src.graph.connection import get_session

CONSTRAINTS = [
    "CREATE CONSTRAINT act_id IF NOT EXISTS FOR (a:Act) REQUIRE a.act_id IS UNIQUE",
    "CREATE CONSTRAINT chapter_uid IF NOT EXISTS FOR (c:Chapter) REQUIRE c.uid IS UNIQUE",
    "CREATE CONSTRAINT section_uid IF NOT EXISTS FOR (s:Section) REQUIRE s.uid IS UNIQUE",
    "CREATE CONSTRAINT subsection_uid IF NOT EXISTS FOR (ss:SubSection) REQUIRE ss.uid IS UNIQUE",
    "CREATE CONSTRAINT clause_uid IF NOT EXISTS FOR (c:Clause) REQUIRE c.uid IS UNIQUE",
    "CREATE CONSTRAINT item_uid IF NOT EXISTS FOR (i:Item) REQUIRE i.uid IS UNIQUE",
    "CREATE CONSTRAINT proviso_uid IF NOT EXISTS FOR (p:Proviso) REQUIRE p.uid IS UNIQUE",
    "CREATE CONSTRAINT explanation_uid IF NOT EXISTS FOR (e:Explanation) REQUIRE e.uid IS UNIQUE",
    "CREATE CONSTRAINT schedule_uid IF NOT EXISTS FOR (s:Schedule) REQUIRE s.uid IS UNIQUE",
    "CREATE CONSTRAINT amendment_uid IF NOT EXISTS FOR (a:Amendment) REQUIRE a.uid IS UNIQUE",
]

INDEXES = [
    "CREATE FULLTEXT INDEX section_search IF NOT EXISTS FOR (s:Section) ON EACH [s.heading, s.full_text]",
    "CREATE INDEX section_number IF NOT EXISTS FOR (s:Section) ON (s.number)",
    "CREATE INDEX amendment_section_ref IF NOT EXISTS FOR (a:Amendment) ON (a.section_reference)",
]


def create_schema():
    with get_session() as session:
        for constraint in CONSTRAINTS:
            session.run(constraint)
        for index in INDEXES:
            session.run(index)


def drop_all():
    with get_session() as session:
        session.run("MATCH (n) DETACH DELETE n")
