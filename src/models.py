from dataclasses import dataclass, field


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
    section_reference: str = ""


@dataclass
class Relationship:
    from_uid: str
    to_uid: str
    rel_type: str
    properties: dict = field(default_factory=dict)
