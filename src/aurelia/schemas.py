from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=256)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    created_at: datetime


class BookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    author: str
    description: str
    language: str
    genres: list[str]
    year: int | None
    readable: bool = False  # the full text can be opened in the app


class ShelfUpdate(BaseModel):
    status: Literal["want", "reading", "read"] = "read"
    rating: int | None = Field(default=None, ge=1, le=5)


class ShelfItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    book: BookOut
    status: str
    rating: int | None
    added_at: datetime
    chapter: int | None = None
    paragraph: int | None = None
    progress: float | None = None
    last_read_at: datetime | None = None


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=10_000)


class NoteCreate(NoteIn):
    quote: str | None = Field(default=None, max_length=4000)
    chapter: int | None = Field(default=None, ge=0)
    paragraph: int | None = Field(default=None, ge=0)


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    book_id: int
    text: str
    quote: str | None = None
    chapter: int | None = None
    paragraph: int | None = None
    created_at: datetime
    updated_at: datetime


class NoteSearch(BaseModel):
    # Sent in the body, not the URL, so the query never shows up in access logs.
    query: str = Field(min_length=1, max_length=1000)
    limit: int = Field(default=10, ge=1, le=50)


class NoteHit(NoteOut):
    score: float


class ChapterInfo(BaseModel):
    title: str
    chars: int


class BookContents(BaseModel):
    source: str
    source_url: str
    chapters: list[ChapterInfo]


class ChapterText(BaseModel):
    title: str
    paragraphs: list[str]


class ReadingPosition(BaseModel):
    chapter: int = Field(ge=0)
    paragraph: int = Field(ge=0)
    finished: bool = False


class Recommendation(BaseModel):
    book: BookOut
    score: float
    because: str | None = None  # title of the liked book it is most similar to


class RecommendationList(BaseModel):
    system: str
    use_notes: bool
    cold_start: bool
    items: list[Recommendation]
