"""The 8-Direction Vastu Colour Guide.

Transcribed from the owner's "Newmeric Compass 8-Direction Vastu Colour Guide"
PDF — every row of its table and every note under it. Each of the eight
directions carries three shades in each of four groups (Self, Enhance,
Supportive, Avoid / Limit), each shade a name and its HEX code exactly as the
PDF prints them. The notes that are not tied to one direction (how to use it,
the app-field table, the intensity guide, the research note and the
disclaimer) live in one `info` document beside them.

The table headings ("SELF COLOUR", "App guidance" …) are the app's layout, not
stored; what is stored is what the admin edits.
"""

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class Swatch(BaseModel):
    name: str
    hex: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")


class ColourZoneBase(BaseModel):
    code: str                       # N, NE, E, SE, S, SW, W, NW
    order: int = Field(ge=1, le=8)
    direction: str                  # "NORTH-EAST"
    association: str                # "Water / Space; Jupiter (varies)"
    self: List[Swatch]
    enhance: List[Swatch]
    supportive: List[Swatch]
    avoid: List[Swatch]
    guidance: str                   # App guidance
    is_active: bool = True


class ColourZoneUpdate(BaseModel):
    """Everything but the code and order, which tie a row to its direction."""
    direction: Optional[str] = None
    association: Optional[str] = None
    self: Optional[List[Swatch]] = None
    enhance: Optional[List[Swatch]] = None
    supportive: Optional[List[Swatch]] = None
    avoid: Optional[List[Swatch]] = None
    guidance: Optional[str] = None
    is_active: Optional[bool] = None


class ColourZoneResponse(ColourZoneBase):
    id: str
    model_config = ConfigDict(from_attributes=True)


class AppField(BaseModel):
    field: str                      # "Self Colour", "Room-use adjustment"
    show: str                       # What to show
    behaviour: str                  # Suggested UI behaviour


class Intensity(BaseModel):
    category: str
    coverage: str                   # Suggested coverage
    note: str                       # Practical note


class ColourGuideInfo(BaseModel):
    title: str
    subtitle: str = ""
    section_title: str = ""
    how_to_use: str
    important: str = ""
    app_fields: List[AppField] = Field(default_factory=list)
    intensity: List[Intensity] = Field(default_factory=list)
    research_note: str = ""
    references: str = ""
    disclaimer: str = ""


class ColourGuideInfoUpdate(BaseModel):
    title: Optional[str] = None
    subtitle: Optional[str] = None
    section_title: Optional[str] = None
    how_to_use: Optional[str] = None
    important: Optional[str] = None
    app_fields: Optional[List[AppField]] = None
    intensity: Optional[List[Intensity]] = None
    research_note: Optional[str] = None
    references: Optional[str] = None
    disclaimer: Optional[str] = None
