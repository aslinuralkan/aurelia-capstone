from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from aurelia.catalog.models import Book
from aurelia.db import get_db
from aurelia.deps import current_user
from aurelia.recommender.algorithms import SYSTEMS
from aurelia.recommender.service import RecommenderService
from aurelia.schemas import BookOut, Recommendation, RecommendationList
from aurelia.users.models import User

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


def get_service(request: Request) -> RecommenderService:
    return request.app.state.recommender


@router.get("", response_model=RecommendationList)
def get_recommendations(
    system: str = Query(default="H2", pattern="^(" + "|".join(SYSTEMS) + ")$"),
    use_notes: bool = True,
    k: int = Query(default=10, ge=1, le=50),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    service: RecommenderService = Depends(get_service),
):
    served = service.recommend(db, user.id, system, use_notes, k)
    ids = set(served.book_ids) | {b for b in served.because if b is not None}
    books = {b.id: b for b in db.scalars(select(Book).where(Book.id.in_(ids))).all()} if ids else {}
    items = [
        Recommendation(
            book=BookOut.model_validate(books[bid]),
            score=score,
            because=books[because].title if because in books else None,
        )
        for bid, score, because in zip(served.book_ids, served.scores, served.because, strict=True)
    ]
    return RecommendationList(
        system=system, use_notes=use_notes, cold_start=served.cold_start, items=items
    )
