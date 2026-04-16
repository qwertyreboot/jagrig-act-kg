import json
import re
from pathlib import Path

from src.models import (
    TYPE_PREFIX,
    ActNode,
    AmendmentNode,
    ChapterNode,
    ProvisionNode,
    Relationship,
    ScheduleNode,
    SectionNode,
)

SUBSECTION_RE = re.compile(r"^\((\d+)\)")
CLAUSE_RE = re.compile(r"^\(([a-z])\)")
ROMAN_RE = re.compile(r"^\(([ivxlc]+)\)")
UPPER_ITEM_RE = re.compile(r"^\(([A-Z])\)")
PROVISO_RE = re.compile(r"^(\d+\[)?Provided\b", re.IGNORECASE)
EXPLANATION_RE = re.compile(r"^(\d+\[)?Explanation", re.IGNORECASE)
SECTION_CROSS_REF_RE = re.compile(r"section\s+(\d+[A-Z]?)", re.IGNORECASE)

ROMAN_NUMERALS = frozenset(
    {
        "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x",
        "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx",
    }
)

RELATIONSHIP_MAP = {
    "SubSection": "HAS_SUBSECTION",
    "Clause": "HAS_CLAUSE",
    "Item": "HAS_ITEM",
    "Proviso": "HAS_PROVISO",
    "Explanation": "HAS_EXPLANATION",
}

FOOTNOTE_OPERATION_RE = re.compile(
    r"\b(subs\.|substituted|ins\.|inserted|omitted|added|renumbered)\b",
    re.IGNORECASE,
)

OPERATION_MAP = {
    "subs.": "substitution",
    "substituted": "substitution",
    "ins.": "insertion",
    "inserted": "insertion",
    "added": "insertion",
    "omitted": "omission",
    "renumbered": "substitution",
}


class ActParser:
    def __init__(self, filepath: str | Path):
        self.filepath = Path(filepath)
        self.nodes: list = []
        self.relationships: list[Relationship] = []
        self._uid_counter = 0

    def _fallback_suffix(self) -> str:
        self._uid_counter += 1
        return str(self._uid_counter)

    def parse(self) -> tuple[list, list[Relationship]]:
        with open(self.filepath) as f:
            data = json.load(f)

        act = ActNode(
            title=data["Act Title"],
            act_id=data["Act ID"],
            enactment_date=data.get("Enactment Date", ""),
            definition=data.get("Act Definition", {}).get("0", ""),
        )
        self.nodes.append(act)

        self._parse_chapters(data.get("Chapters", {}), act.act_id)
        self._parse_schedules(data.get("Schedule", {}), act.act_id)
        self._parse_footnotes(data.get("Footnotes", {}))

        section_uids = {
            n.number for n in self.nodes if isinstance(n, SectionNode)
        }
        self._extract_cross_references(section_uids)

        return self.nodes, self.relationships

    def _parse_chapters(self, chapters: dict, act_id: str):
        for idx_str, chapter_data in sorted(
            chapters.items(), key=lambda x: int(x[0])
        ):
            chapter_id = chapter_data.get("ID", f"CHAPTER {idx_str}")
            uid = f"ch_{chapter_id.replace(' ', '_').lower()}"
            chapter = ChapterNode(
                uid=uid,
                chapter_id=chapter_id,
                name=chapter_data.get("Name", ""),
                number=int(idx_str),
            )
            self.nodes.append(chapter)
            self.relationships.append(
                Relationship(act_id, uid, "HAS_CHAPTER", {"order": int(idx_str)})
            )

            for sec_key, sec_data in chapter_data.get("Sections", {}).items():
                self._parse_section(sec_key, sec_data, uid)

    def _parse_section(self, sec_key: str, sec_data: dict, chapter_uid: str):
        sec_num = sec_key.replace("Section ", "").rstrip(".")
        uid = f"sec_{sec_num}"
        full_text = self._collect_text(sec_data.get("paragraphs", {}))

        section = SectionNode(
            uid=uid,
            number=sec_num,
            heading=sec_data.get("heading", ""),
            full_text=full_text[:10000],
        )
        self.nodes.append(section)
        self.relationships.append(Relationship(chapter_uid, uid, "HAS_SECTION"))

        self._parse_provisions(sec_data.get("paragraphs", {}), uid)

    def _collect_text(self, data) -> str:
        parts: list[str] = []
        self._walk_text(data, parts)
        return " ".join(parts)

    def _walk_text(self, data, parts: list[str]):
        if isinstance(data, str):
            parts.append(data)
        elif isinstance(data, dict):
            if "text" in data:
                parts.append(data["text"])
                if "contains" in data:
                    self._walk_text(data["contains"], parts)
            else:
                for key in sorted(
                    data.keys(), key=lambda x: int(x) if x.isdigit() else 0
                ):
                    self._walk_text(data[key], parts)

    def _parse_provisions(self, paragraphs: dict, parent_uid: str):
        for idx_str, content in sorted(
            paragraphs.items(),
            key=lambda x: int(x[0]) if x[0].isdigit() else 0,
        ):
            order = int(idx_str) if idx_str.isdigit() else 0
            if isinstance(content, str):
                self._add_provision(content, parent_uid, order)
            elif isinstance(content, dict):
                text = content.get("text", "")
                node = self._add_provision(text, parent_uid, order)
                if node and "contains" in content:
                    self._parse_provisions(content["contains"], node.uid)

    def _add_provision(
        self, text: str, parent_uid: str, order: int
    ) -> ProvisionNode | None:
        if not text.strip():
            return None

        node_type, identifier = self._classify(text)
        prefix = TYPE_PREFIX.get(node_type, "n")
        uid = f"{parent_uid}__{prefix}_{identifier}"

        # Deduplicate: if this UID already exists, append a counter
        existing = {n.uid for n in self.nodes if hasattr(n, "uid")}
        if uid in existing:
            uid = f"{uid}_{self._fallback_suffix()}"

        node = ProvisionNode(
            uid=uid,
            node_type=node_type,
            identifier=identifier,
            text=text,
            order=order,
        )
        self.nodes.append(node)
        rel_type = RELATIONSHIP_MAP.get(node_type, "CONTAINS")
        self.relationships.append(
            Relationship(parent_uid, uid, rel_type, {"order": order})
        )
        return node

    def _classify(self, text: str) -> tuple[str, str]:
        clean = re.sub(r"^\d+\[", "", text.strip())

        if PROVISO_RE.match(text.strip()):
            if "further" in clean.lower()[:30]:
                return "Proviso", "further"
            if "also" in clean.lower()[:30]:
                return "Proviso", "also"
            return "Proviso", "first"

        if EXPLANATION_RE.match(text.strip()):
            m = re.match(r"Explanation\s*([IVX\d.]*)", clean)
            ident = m.group(1).strip(".") if m and m.group(1) else ""
            return "Explanation", ident or "0"

        m = SUBSECTION_RE.match(clean)
        if m:
            return "SubSection", m.group(1)

        m = CLAUSE_RE.match(clean)
        if m:
            letter = m.group(1)
            if letter in ROMAN_NUMERALS and letter not in {"c", "d", "l", "m"}:
                return "Item", letter
            return "Clause", letter

        m = ROMAN_RE.match(clean)
        if m and m.group(1) in ROMAN_NUMERALS:
            return "Item", m.group(1)

        m = UPPER_ITEM_RE.match(clean)
        if m:
            return "Item", m.group(1)

        return "SubSection", f"p{self._fallback_suffix()}"

    def _parse_schedules(self, schedules: dict, act_id: str):
        for schedule_id, schedule_data in schedules.items():
            content = self._collect_text(schedule_data)
            uid = f"sch_{schedule_id.replace(' ', '_').lower()}"
            schedule = ScheduleNode(
                uid=uid,
                schedule_id=schedule_id,
                title=schedule_id,
                content=content[:10000],
            )
            self.nodes.append(schedule)
            self.relationships.append(
                Relationship(act_id, uid, "HAS_SCHEDULE")
            )

    def _parse_footnotes(self, footnotes: dict):
        for page, notes in footnotes.items():
            for note_num, note_text in notes.items():
                amendment = self._parse_footnote(page, note_num, note_text)
                if not amendment:
                    continue

                self.nodes.append(amendment)
                target_uid, operation = self._resolve_footnote_target(note_text)
                if target_uid:
                    self.relationships.append(
                        Relationship(
                            amendment.uid,
                            target_uid,
                            "AMENDS",
                            {"operation": operation},
                        )
                    )

    def _parse_footnote(
        self, page: str, note_num: str, text: str
    ) -> AmendmentNode | None:
        if not text.strip():
            return None

        self._uid_counter += 1
        act_match = re.search(
            r"by\s+(Act\s+\d+\s+of\s+\d{4})", text, re.IGNORECASE
        )
        date_match = re.search(
            r"w\.e\.f\.\s*(\d{1,2}-\d{1,2}-\d{4})", text
        )
        notification_match = re.search(
            r"((?:G\.?S\.?R|S\.?O)\.?\s*\d+\(E\))", text
        )

        return AmendmentNode(
            uid=f"fn_amend_{self._uid_counter}",
            act_name=act_match.group(1) if act_match else "",
            notification_number=(
                notification_match.group(1) if notification_match else ""
            ),
            date=date_match.group(1) if date_match else "",
            description=text[:2000],
        )

    def _resolve_footnote_target(self, text: str) -> tuple[str, str]:
        """Extract the target node UID and operation from footnote text."""
        operation = "amendment"
        m = FOOTNOTE_OPERATION_RE.search(text)
        if m:
            operation = OPERATION_MAP.get(m.group(1).lower(), "amendment")

        section_match = re.search(r"\bs\.\s*(\d+[A-Z]?)", text)
        if not section_match:
            return "", operation

        sec_num = section_match.group(1)
        sec_uid = f"sec_{sec_num}"
        section_exists = any(
            isinstance(n, SectionNode) and n.uid == sec_uid
            for n in self.nodes
        )
        if not section_exists:
            return "", operation

        return sec_uid, operation

    def _extract_cross_references(self, valid_sections: set[str]):
        for node in list(self.nodes):
            if not isinstance(node, SectionNode):
                continue

            refs = set(SECTION_CROSS_REF_RE.findall(node.full_text))
            for ref_num in refs:
                target_uid = f"sec_{ref_num}"
                if ref_num in valid_sections and target_uid != node.uid:
                    self.relationships.append(
                        Relationship(node.uid, target_uid, "REFERENCES")
                    )
