"""N5 Vastu Audit: a whole property read through the 16 zones at once.

The user marks the zone of each room of a home, a shop or an office on the
Vedic Mandalam (the 16-zone grid); every placement is read against the same
rules the compass uses for one placement at the centre of that zone, and the
readings add up to a score, a status and a report. The main entrance is the
exception: it is marked by its pada (one of the 32 entrances, N1–W8) and read
from the client's own 32-entrance data — each pada's entrance rating, its
Vastu association and its challenges — exactly as the 32 Entrances tab shows.

What is audited is the admin's: the property types, the rooms each one lists,
how much each room weighs, the points a verdict is worth, the bands the score
falls into and every line of text around them live in one config document.
"""

from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Tone = Literal["excellent", "good", "average", "bad"]

# The client's entrance scale, best first, and how it is scored by default.
ENTRANCE_RATINGS = ["excellent", "good", "conditional", "challenging", "avoid"]
ENTRANCE_POINTS = {"excellent": 100, "good": 80, "conditional": 60, "challenging": 40, "avoid": 15}
ENTRANCE_TONES = {"excellent": "excellent", "good": "good", "conditional": "average",
                  "challenging": "bad", "avoid": "bad"}

DIRECTIONS_16 = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
                 "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]


class AuditRoom(BaseModel):
    key: str = Field(min_length=1, max_length=60)
    label: str = Field(min_length=1, max_length=80)
    # Which category's rules read this room. Several rooms may share one.
    category_slug: str
    weight: float = Field(default=1, gt=0, le=10)
    is_active: bool = True
    # Read from the 32-entrance data rather than the category's rules. None
    # means "decide from the category": the main entrance is, others are not.
    entrance: Optional[bool] = None


class PropertyType(BaseModel):
    key: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=60)
    icon: str = "home"                 # an Ionicons name
    description: Optional[str] = None
    order: int = 0
    is_active: bool = True
    rooms: List[AuditRoom] = Field(default_factory=list)


class ScoreBand(BaseModel):
    min: int = Field(ge=0, le=100)
    label: str
    tone: Tone = "good"
    message: Optional[str] = None


class AuditConfig(BaseModel):
    is_active: bool = True
    title: str = "N5 Vastu Audit"
    subtitle: str = ""
    card_points: List[str] = Field(default_factory=list)
    intro: str = ""
    pricing_title: str = ""
    pricing_body: str = ""
    pricing_note: str = ""
    pricing_footer: str = ""
    report_title: str = "N5 Vastu Audit Report"
    report_disclaimer: str = ""
    # The admin's switch to give the report away: no plan is checked and no
    # report is taken from a pack while it is on, up to and including
    # `free_until` (a YYYY-MM-DD date) when one is set.
    free_access: bool = False
    free_until: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    free_label: str = "Free for a limited time"
    min_rooms: int = Field(default=1, ge=1, le=50)
    allow_extra_rooms: bool = True
    verdict_points: Dict[Tone, int] = Field(
        default_factory=lambda: {"excellent": 100, "good": 80, "average": 55, "bad": 20})
    # An entrance is rated on the client's five-step scale; each step's points,
    # and the colour (tone) it is shown in, are the admin's.
    entrance_points: Dict[str, int] = Field(default_factory=lambda: dict(ENTRANCE_POINTS))
    entrance_tones: Dict[str, Tone] = Field(default_factory=lambda: dict(ENTRANCE_TONES))
    bands: List[ScoreBand] = Field(default_factory=list)
    property_types: List[PropertyType] = Field(default_factory=list)


# ---- What the app sends --------------------------------------------------------

class AuditPlacement(BaseModel):
    # The config room it fills, or none for a room the user added themselves.
    key: Optional[str] = Field(default=None, max_length=60)
    label: Optional[str] = Field(default=None, max_length=80)
    category_slug: str = Field(min_length=1, max_length=80)
    # The pada, N1–W8, for the main entrance. Every other room sends only
    # `dir16` and is read at the centre of that zone.
    pada: Optional[str] = Field(default=None, max_length=4)
    dir16: Optional[str] = None
    # The bearing, when it was read off the compass rather than picked.
    degree: Optional[float] = Field(default=None, ge=0, lt=360)


class AuditRequest(BaseModel):
    property_type: str = Field(min_length=1, max_length=40)
    property_name: Optional[str] = Field(default=None, max_length=120)
    owner_name: Optional[str] = Field(default=None, max_length=120)
    language: Optional[str] = Field(default=None, max_length=8)
    rooms: List[AuditPlacement] = Field(min_length=1, max_length=60)


# ---- What comes back ------------------------------------------------------------

class ZoneInfo(BaseModel):
    title: Optional[str] = None        # "THE WEALTH & OPPORTUNITY CONDUIT"
    emoji: Optional[str] = None
    deity: Optional[str] = None
    element: Optional[str] = None
    life_aspect: Optional[str] = None  # the pada's: "Money & Opportunities"
    organ: Optional[str] = None


class PadaInfo(BaseModel):
    """The pada a room stands in, as the 32 Entrances tab describes it."""
    code: str
    name: Optional[str] = None           # "Soma"
    lord: Optional[str] = None           # "Kubera"
    deity_english: Optional[str] = None  # "Lord of Wealth"
    start_deg: Optional[float] = None
    end_deg: Optional[float] = None
    life_aspect: Optional[str] = None
    # The client's entrance data for this pada.
    rating: Optional[str] = None         # excellent | good | conditional | challenging | avoid
    rating_label: Optional[str] = None   # "Conditional"
    rating_category: Optional[str] = None
    rating_color: Optional[str] = None
    association: Optional[str] = None


class RoomResult(BaseModel):
    key: Optional[str] = None
    label: str
    category_slug: str
    category_name: str
    dir16: str
    dir16_full: str
    degree: Optional[float] = None
    pada_code: str
    verdict: Tone
    points: int
    weight: float
    effects: List[str] = Field(default_factory=list)
    treatments: List[str] = Field(default_factory=list)
    notes: Optional[str] = None
    is_configured: bool = True
    zone: ZoneInfo = Field(default_factory=ZoneInfo)
    # "entrance": read from the 32-entrance data; "rules": from the category.
    reading: Literal["rules", "entrance"] = "rules"
    # The verdict in the data's own words when it says more than the tone,
    # e.g. "Generally Avoid for Main Entrance".
    verdict_label: Optional[str] = None
    pada: Optional[PadaInfo] = None


class PadaResult(BaseModel):
    code: str
    dir16: str
    verdict: Tone                       # the weakest placement in it
    score: int
    rooms: List[str]
    info: PadaInfo


class ZoneResult(BaseModel):
    code: str
    full: str
    verdict: Tone                       # the weakest placement in it
    score: int                          # the mean of its placements' points
    rooms: List[str]
    info: ZoneInfo = Field(default_factory=ZoneInfo)


class AuditResult(BaseModel):
    property_type: str
    property_type_name: str
    property_name: Optional[str] = None
    owner_name: Optional[str] = None
    score: int
    band: ScoreBand
    counts: Dict[Tone, int]
    rooms: List[RoomResult]
    zones: List[ZoneResult]
    # The padas in use, in compass order from N1. Empty on reports made before
    # the 32-pada audit.
    padas: List[PadaResult] = Field(default_factory=list)
    # True on a preview: the verdicts are there, the effects and remedies are not.
    locked: bool = False


class AuditReport(AuditResult):
    id: str
    created_at: datetime
    user_email: Optional[str] = None
    user_name: Optional[str] = None
    language: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class AuditReportSummary(BaseModel):
    id: str
    created_at: datetime
    property_type: str
    property_type_name: str
    property_name: Optional[str] = None
    owner_name: Optional[str] = None
    score: int
    band: ScoreBand
    room_count: int
    user_email: Optional[str] = None
    user_name: Optional[str] = None


class PaginatedAuditReports(BaseModel):
    items: List[AuditReportSummary]
    total: int
    page: int
    limit: int
