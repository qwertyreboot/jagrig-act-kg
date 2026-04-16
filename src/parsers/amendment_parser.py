import re
from pathlib import Path

import pymupdf

from src.models import AmendmentNode, Relationship

AMENDMENT_SECTION_RE = re.compile(
    r"(\d+)\.\s+In\s+section\s+(\d+[A-Z]?)\s+of\s+the\s+principal\s+Act",
    re.IGNORECASE,
)
INSERTION_RE = re.compile(
    r"(\d+)\.\s+After\s+section\s+(\d+[A-Z]?)\s+of\s+the\s+principal\s+Act",
    re.IGNORECASE,
)
NEW_SECTION_RE = re.compile(
    r"Insertion\s+of\s+new\s+section\s+(\d+[A-Z]?)", re.IGNORECASE
)
SUBSTITUTION_RE = re.compile(
    r"(\d+)\.\s+For\s+section\s+(\d+[A-Z]?)\s+of\s+the\s+principal\s+Act",
    re.IGNORECASE,
)
OMISSION_RE = re.compile(
    r"(\d+)\.\s+Section\s+(\d+[A-Z]?)\s+of\s+the\s+principal\s+Act.*?shall\s+be\s+omitted",
    re.IGNORECASE,
)
MARGINAL_NOTE_RE = re.compile(
    r"Amendment\s+of\s+section\s+(\d+[A-Z]?)", re.IGNORECASE
)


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

        nodes: list[AmendmentNode] = []
        relationships: list[Relationship] = []

        entries = self._split_entries(full_text)
        for entry in entries:
            amendment = self._parse_entry(entry)
            if amendment:
                nodes.append(amendment)

        return nodes, relationships

    def _clean_text(self, text: str) -> str:
        # Line numbers in margins (standalone numbers on lines)
        text = re.sub(r"^\d{1,2}\s*$", "", text, flags=re.MULTILINE)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def _split_entries(self, text: str) -> list[str]:
        # Split by numbered amendment clause boundaries
        pattern = re.compile(r"\n(\d{1,3})\.\s+(?=In\s+section|After\s+section|For\s+section|Section)", re.IGNORECASE)
        positions = [m.start() for m in pattern.finditer(text)]

        # Also capture insertion notes
        marginal_pattern = re.compile(r"\n(?=(?:Amendment|Insertion|Substitution|Omission)\s+of)", re.IGNORECASE)
        marginal_pos = [m.start() for m in marginal_pattern.finditer(text)]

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

    def _parse_entry(self, entry: str) -> AmendmentNode | None:
        section_ref = ""
        amendment_type = ""

        m = AMENDMENT_SECTION_RE.search(entry)
        if m:
            section_ref = m.group(2)
            amendment_type = "amendment"

        if not section_ref:
            m = INSERTION_RE.search(entry)
            if m:
                section_ref = m.group(2)
                amendment_type = "insertion"

        if not section_ref:
            m = NEW_SECTION_RE.search(entry)
            if m:
                section_ref = m.group(1)
                amendment_type = "insertion"

        if not section_ref:
            m = SUBSTITUTION_RE.search(entry)
            if m:
                section_ref = m.group(2)
                amendment_type = "substitution"

        if not section_ref:
            m = OMISSION_RE.search(entry)
            if m:
                section_ref = m.group(2)
                amendment_type = "omission"

        if not section_ref:
            m = MARGINAL_NOTE_RE.search(entry)
            if m:
                section_ref = m.group(1)
                amendment_type = "amendment"

        if not section_ref:
            return None

        description = re.sub(r"\s+", " ", entry).strip()[:2000]

        return AmendmentNode(
            uid=self._uid(),
            act_name="Companies (Amendment) Act, 2020",
            notification_number="",
            date="",
            description=description,
            section_reference=section_ref,
        )
