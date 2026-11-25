"""The 16 zones and the Brahmasthan: what each one governs.

Transcribed from the owner's "16 Zones Significances" document — every line of
it, in English and Hindi. The headings in front of each line ("Core Insights",
"Home", "Shop / Office" …) are identical for all seventeen entries, so they
belong to the app's layout and are not stored; what is stored is what follows
each heading, which is what differs from zone to zone and what the admin edits.

`planets`, `elements` and `gunas` are the same facts as the `planet`, `element`
and `guna` lines, reduced to keys the app can draw — a planet's artwork, an
element's colour on the dial. They are derived from the wording, not added to it.
"""

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ZoneText(BaseModel):
    """One language's reading of a zone."""
    core: str                 # Core Insights
    planet_label: str         # the name inside "Planet (…)"
    planet: str               # Research — the planet line
    home: str                 # Research — Home
    office: str               # Research — Shop / Office
    health: str               # Health & Vitality
    danger: str               # Danger Signs (If Wrong)
    suitable: str
    avoid: str


class ZoneTextUpdate(BaseModel):
    core: Optional[str] = None
    planet_label: Optional[str] = None
    planet: Optional[str] = None
    home: Optional[str] = None
    office: Optional[str] = None
    health: Optional[str] = None
    danger: Optional[str] = None
    suitable: Optional[str] = None
    avoid: Optional[str] = None


class ZoneSignificanceBase(BaseModel):
    code: str                 # N … NNW, or CENTER
    order: int = Field(ge=1, le=17)
    direction: str            # "NORTH", "CENTER • BRAHMASTHAN"
    title: str                # "THE WEALTH & OPPORTUNITY CONDUIT"
    emoji: str = ""
    element: str              # "Water (Jal)"
    guna: str                 # "Sattva-Rajas"
    planet: str               # "Mercury (Budh)"
    planets: List[str] = Field(default_factory=list)
    elements: List[str] = Field(default_factory=list)
    gunas: List[str] = Field(default_factory=list)
    deity: str = ""
    en: ZoneText
    hi: ZoneText
    is_active: bool = True


class ZoneSignificanceUpdate(BaseModel):
    """Everything but the code and order, which tie an entry to its place on the dial."""
    direction: Optional[str] = None
    title: Optional[str] = None
    emoji: Optional[str] = None
    element: Optional[str] = None
    guna: Optional[str] = None
    planet: Optional[str] = None
    planets: Optional[List[str]] = None
    elements: Optional[List[str]] = None
    gunas: Optional[List[str]] = None
    deity: Optional[str] = None
    en: Optional[ZoneTextUpdate] = None
    hi: Optional[ZoneTextUpdate] = None
    is_active: Optional[bool] = None


class ZoneSignificanceResponse(ZoneSignificanceBase):
    id: str
    model_config = ConfigDict(from_attributes=True)
