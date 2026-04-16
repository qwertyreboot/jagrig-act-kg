import re
from pathlib import Path

import pymupdf

from src.models import AmendmentNode, Relationship, identifier_to_prefix

ENTRY_SPLIT_RE = re.compile(
    r"\n(\d{1,3})\.\s+(?=In\s+section|After\s+section|For\s+section|Section)",
    re.IGNORECASE,
)
MARGINAL_SPLIT_RE = re.compile(
    r"\n(?=(?:Amendment|Insertion|Substitution|Omission)\s+of)",
    re.IGNORECASE,
)
SECTION_RE = re.compile(
    r"(?:In|After|For)\s+section\s+(\d+[A-Z]?)\s+of\s+the\s+principal\s+Act",
    re.IGNORECASE,
)
CLAUSE_NUM_RE = re.compile(r"^(\d{1,3})\.")

SUBSECTION_PATH_RE = re.compile(r"sub-section\s*\((\d+)\)", re.IGNORECASE)
CLAUSE_PATH_RE = re.compile(r"(?:sub-)?clause\s*\(([a-zA-Z]+)\)", re.IGNORECASE)
PROVISO_PATH_RE = re.compile(r"(?:the\s+)?(?:\w+\s+)?proviso", re.IGNORECASE)

OPERATION_RE = re.compile(
    r"shall\s+be\s+(substituted|inserted|omitted)", re.IGNORECASE
)
INSERTION_CONTEXT_RE = re.compile(
    r"(?:following\s+\w+\s+shall\s+be\s+inserted|shall\s+be\s+inserted)",
    re.IGNORECASE,
)

# Top-level sub-amendment markers: (a), (b), ... at start of line or after semicolon
SUB_AMENDMENT_RE = re.compile(r";\s*\n?\s*\(([a-z])\)\s+", re.IGNORECASE)

OPERATION_MAP = {
    "substituted": "substitution",
    "inserted": "insertion",
    "omitted": "omission",
}


class AmendmentParser:
    def __init__(self, filepath: str | Path):
        self.filepath = Path(filepath)
        self._counter = 0

    def _uid(self) -> str:
        self._counter += 1
        return f"pdf_amend_{self._counter}"

    def parse(self) -> tuple[list[AmendmentNode], list[Relationship]]:
        doc = pymupdf.open(str(self.filepath))
        full_text = ""
        for page in doc:
            full_text += page.get_text() + "\n"
        doc.close()

        full_text = self._clean_text(full_text)
        entries = self._split_entries(full_text)

        nodes: list[AmendmentNode] = []
        relationships: list[Relationship] = []

        for entry in entries:
            section = self._extract_section(entry)
            if not section:
                continue

            clause_number = ""
            m = CLAUSE_NUM_RE.match(entry.strip())
            if m:
                clause_number = m.group(1)

            sub_amendments = self._split_sub_amendments(entry)
            for sub_text in sub_amendments:
                target_uid, operation = self._resolve_target(section, sub_text)
                description = re.sub(r"\s+", " ", sub_text).strip()[:2000]

                node = AmendmentNode(
                    uid=self._uid(),
                    act_name="Companies (Amendment) Act, 2020",
                    description=description,
                    clause_number=clause_number,
                )
                nodes.append(node)
                relationships.append(
                    Relationship(
                        node.uid,
                        target_uid,
                        "AMENDS",
                        {"operation": operation},
                    )
                )

        return nodes, relationships

    def _clean_text(self, text: str) -> str:
        text = re.sub(r"^\d{1,2}\s*$", "", text, flags=re.MULTILINE)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def _split_entries(self, text: str) -> list[str]:
        positions = [m.start() for m in ENTRY_SPLIT_RE.finditer(text)]
        marginal_pos = [m.start() for m in MARGINAL_SPLIT_RE.finditer(text)]

        all_pos = sorted(set(positions + marginal_pos))
        if not all_pos:
            return [text] if text.strip() else []

        entries = []
        for i, pos in enumerate(all_pos):
            end = all_pos[i + 1] if i + 1 < len(all_pos) else len(text)
            chunk = text[pos:end].strip()
            if chunk:
                entries.append(chunk)
        return entries

    def _extract_section(self, entry: str) -> str:
        m = SECTION_RE.search(entry)
        if m:
            return m.group(1)

        m = re.search(
            r"(?:Amendment|Insertion|Substitution)\s+of\s+section\s+(\d+[A-Z]?)",
            entry,
            re.IGNORECASE,
        )
        return m.group(1) if m else ""

    def _split_sub_amendments(self, entry: str) -> list[str]:
        """Split compound entries like '25. In section 40,— (a)...; (b)...'
        into individual sub-amendment texts. Each sub-part inherits the
        section context from the entry header."""

        # Find positions of top-level (a), (b), etc.
        parts: list[str] = []
        split_points: list[int] = []

        for m in re.finditer(r"(?:,—\s*\n?\s*|;\s*\n?\s*)\(([a-z])\)\s+", entry):
            split_points.append(m.start())

        if len(split_points) < 2:
            return [entry]

        header_end = split_points[0]
        header = entry[:header_end]

        for i, sp in enumerate(split_points):
            end = split_points[i + 1] if i + 1 < len(split_points) else len(entry)
            sub_text = entry[sp:end].strip().lstrip(",;—–\n ")
            parts.append(f"{header} {sub_text}")

        return parts

    def _resolve_target(self, section: str, text: str) -> tuple[str, str]:
        """Walk the path references in text to build the deepest target UID.
        Returns (target_uid, operation)."""

        target = f"sec_{section}"

        # Find subsection — take the LAST one (most specific context)
        ss_matches = list(SUBSECTION_PATH_RE.finditer(text))
        last_ss_end = 0
        if ss_matches:
            last_ss = ss_matches[-1]
            target = f"{target}__ss_{last_ss.group(1)}"
            last_ss_end = last_ss.end()

        # Find clause/item references AFTER the last subsection match
        remaining = text[last_ss_end:]
        for cm in CLAUSE_PATH_RE.finditer(remaining):
            ident = cm.group(1).lower()
            prefix = identifier_to_prefix(ident)
            target = f"{target}__{prefix}_{ident}"

        operation = self._detect_operation(text)
        return target, operation

    def _detect_operation(self, text: str) -> str:
        m = OPERATION_RE.search(text)
        if m:
            return OPERATION_MAP.get(m.group(1).lower(), "amendment")

        if INSERTION_CONTEXT_RE.search(text):
            return "insertion"

        if re.search(r"After\s+section", text, re.IGNORECASE):
            return "insertion"

        return "amendment"
