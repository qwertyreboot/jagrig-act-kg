from src.graph.connection import get_session
from src.models import (
    ActNode,
    AmendmentNode,
    ChapterNode,
    ProvisionNode,
    Relationship,
    ScheduleNode,
    SectionNode,
)

BATCH_SIZE = 500


def load_graph(nodes: list, relationships: list[Relationship]):
    _load_nodes(nodes)
    _load_relationships(relationships)
    _link_pdf_amendments(nodes)


def _load_nodes(nodes: list):
    acts = [n for n in nodes if isinstance(n, ActNode)]
    chapters = [n for n in nodes if isinstance(n, ChapterNode)]
    sections = [n for n in nodes if isinstance(n, SectionNode)]
    provisions = [n for n in nodes if isinstance(n, ProvisionNode)]
    schedules = [n for n in nodes if isinstance(n, ScheduleNode)]
    amendments = [n for n in nodes if isinstance(n, AmendmentNode)]

    with get_session() as session:
        for act in acts:
            session.run(
                """
                MERGE (a:Act {act_id: $act_id})
                SET a.title = $title,
                    a.enactment_date = $enactment_date,
                    a.definition = $definition
                """,
                act_id=act.act_id,
                title=act.title,
                enactment_date=act.enactment_date,
                definition=act.definition,
            )

        _batch_create(
            session,
            "Chapter",
            [
                {
                    "uid": c.uid,
                    "chapter_id": c.chapter_id,
                    "name": c.name,
                    "number": c.number,
                }
                for c in chapters
            ],
        )

        _batch_create(
            session,
            "Section",
            [
                {
                    "uid": s.uid,
                    "number": s.number,
                    "heading": s.heading,
                    "full_text": s.full_text,
                }
                for s in sections
            ],
        )

        provision_groups: dict[str, list[dict]] = {}
        for p in provisions:
            provision_groups.setdefault(p.node_type, []).append(
                {
                    "uid": p.uid,
                    "identifier": p.identifier,
                    "text": p.text,
                    "order_idx": p.order,
                }
            )
        for label, batch in provision_groups.items():
            _batch_create(session, label, batch)

        _batch_create(
            session,
            "Schedule",
            [
                {
                    "uid": s.uid,
                    "schedule_id": s.schedule_id,
                    "title": s.title,
                    "content": s.content,
                }
                for s in schedules
            ],
        )

        _batch_create(
            session,
            "Amendment",
            [
                {
                    "uid": a.uid,
                    "act_name": a.act_name,
                    "notification_number": a.notification_number,
                    "date": a.date,
                    "description": a.description,
                    "section_reference": a.section_reference,
                }
                for a in amendments
            ],
        )


def _batch_create(session, label: str, items: list[dict]):
    for i in range(0, len(items), BATCH_SIZE):
        batch = items[i : i + BATCH_SIZE]
        session.run(
            f"UNWIND $batch AS props MERGE (n:{label} {{uid: props.uid}}) SET n += props",
            batch=batch,
        )


def _load_relationships(relationships: list[Relationship]):
    grouped: dict[str, list[Relationship]] = {}
    for rel in relationships:
        grouped.setdefault(rel.rel_type, []).append(rel)

    label_map = _build_label_map()

    with get_session() as session:
        for rel_type, rels in grouped.items():
            batch = [
                {
                    "from_uid": r.from_uid,
                    "to_uid": r.to_uid,
                    **r.properties,
                }
                for r in rels
            ]
            for i in range(0, len(batch), BATCH_SIZE):
                chunk = batch[i : i + BATCH_SIZE]
                from_label = _guess_label(chunk[0]["from_uid"], label_map)
                to_label = _guess_label(chunk[0]["to_uid"], label_map)
                from_key = "act_id" if from_label == "Act" else "uid"
                to_key = "act_id" if to_label == "Act" else "uid"

                session.run(
                    f"""
                    UNWIND $batch AS rel
                    MATCH (a:{from_label} {{{from_key}: rel.from_uid}})
                    MATCH (b:{to_label} {{{to_key}: rel.to_uid}})
                    MERGE (a)-[r:{rel_type}]->(b)
                    SET r += rel
                    """,
                    batch=chunk,
                )


def _build_label_map() -> dict[str, str]:
    return {
        "ch_": "Chapter",
        "sec_": "Section",
        "subsection_": "SubSection",
        "clause_": "Clause",
        "item_": "Item",
        "proviso_": "Proviso",
        "explanation_": "Explanation",
        "sch_": "Schedule",
        "amend_": "Amendment",
        "pdf_amend_": "Amendment",
        "ACT": "Act",
    }


def _guess_label(uid: str, label_map: dict[str, str]) -> str:
    if uid.startswith("ACT"):
        return "Act"
    for prefix, label in sorted(label_map.items(), key=lambda x: -len(x[0])):
        if uid.startswith(prefix):
            return label
    return "Section"


def _link_pdf_amendments(nodes: list):
    """Link PDF-sourced Amendment nodes to their target sections."""
    pdf_amendments = [
        n
        for n in nodes
        if isinstance(n, AmendmentNode)
        and n.uid.startswith("pdf_amend_")
        and n.section_reference
    ]
    if not pdf_amendments:
        return

    with get_session() as session:
        batch = [
            {"uid": a.uid, "sec_uid": f"sec_{a.section_reference}"}
            for a in pdf_amendments
        ]
        for i in range(0, len(batch), BATCH_SIZE):
            chunk = batch[i : i + BATCH_SIZE]
            session.run(
                """
                UNWIND $batch AS rel
                MATCH (a:Amendment {uid: rel.uid})
                MATCH (s:Section {uid: rel.sec_uid})
                MERGE (a)-[:AMENDS_SECTION]->(s)
                """,
                batch=chunk,
            )
