from dataclasses import dataclass, field

ROMAN_NUMERALS = frozenset(
    {
        "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x",
        "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx",
    }
)

TYPE_PREFIX = {
    "SubSection": "ss",
    "Clause": "cl",
    "Item": "it",
    "Proviso": "prov",
    "Explanation": "expl",
}


def identifier_to_prefix(ident: str) -> str:
    """Map an identifier string to a UID prefix using the same classification
    logic as ActParser._classify, so both parsers produce matching UIDs."""
    if ident.isdigit():
        return "ss"
    lower = ident.lower()
    if lower in ROMAN_NUMERALS and len(lower) > 1:
        return "it"
    if len(lower) == 1 and lower.isalpha():
        if lower in ROMAN_NUMERALS and lower not in {"c", "d", "l", "m"}:
            return "it"
        if lower.isupper():
            return "it"
        return "cl"
    if len(ident) == 1 and ident.isupper():
        return "it"
    return "ss"


@dataclass
class ActNode:
    title: str
    act_id: str
    enactment_date: str
    definition: str


@dataclass
class ChapterNode:
    uid: str
    chapter_id: str
    name: str
    number: int


@dataclass
class SectionNode:
    uid: str
    number: str
    heading: str
    full_text: str = ""


@dataclass
class ProvisionNode:
    uid: str
    node_type: str
    identifier: str
    text: str
    order: int = 0


@dataclass
class ScheduleNode:
    uid: str
    schedule_id: str
    title: str
    content: str


@dataclass
class AmendmentNode:
    uid: str
    act_name: str = ""
    notification_number: str = ""
    date: str = ""
    description: str = ""
    clause_number: str = ""


@dataclass
class Relationship:
    from_uid: str
    to_uid: str
    rel_type: str
    properties: dict = field(default_factory=dict)
