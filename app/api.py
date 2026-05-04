import base64
import json
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List
from . import schemas, models
from .database import get_db, get_products, get_users, delete_interaction_by_id, delete_user_history
from .service import RecommendationService

router = APIRouter()
rec_service = RecommendationService()


def _build_token(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("utf-8")


def _decode_token(token: str) -> dict:
    try:
        data = base64.urlsafe_b64decode(token.encode("utf-8")).decode("utf-8")
        return json.loads(data)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc


def _extract_token(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Authorization required")
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Authorization required")
    return token


def _require_admin(authorization: str | None) -> dict:
    token = _extract_token(authorization)
    payload = _decode_token(token)
    if payload.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return payload


@router.post("/auth/login", response_model=schemas.LoginResponse)
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)):
    username = payload.username.strip()
    password = payload.password.strip()

    if username == "admin":
        if password != "admin123":
            raise HTTPException(status_code=401, detail="Неверный логин или пароль")
        token_payload = {"role": "admin", "username": "admin"}
        return {
            "token": _build_token(token_payload),
            "role": "admin",
            "user_id": None,
            "display_name": "Администратор",
        }

    if not username.startswith("user"):
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    suffix = username[4:]
    if not suffix.isdigit():
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    user_id = int(suffix)
    expected_password = f"user{user_id}"
    if password != expected_password:
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")

    user_exists = db.query(models.User.id).filter(models.User.id == user_id).first()
    if not user_exists:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    token_payload = {"role": "user", "user_id": user_id, "username": username}
    return {
        "token": _build_token(token_payload),
        "role": "user",
        "user_id": user_id,
        "display_name": f"Пользователь #{user_id}",
    }


@router.get("/recommendations/{user_id}", response_model=schemas.RecommendationsResponse)
def get_recommendations(user_id: int, limit: int = 10):
    try:
        recs, reason = rec_service.get_weighted_recommendations(user_id, limit)
        return {"user_id": user_id, "items": recs, "reason": reason}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/interactions", response_model=schemas.MessageResponse)
def create_interaction(payload: schemas.InteractionCreate, db: Session = Depends(get_db)):
    try:
        interaction = models.Interaction(
            user_id=payload.user_id,
            product_id=payload.product_id,
            interaction_type=payload.interaction_type,
        )
        db.add(interaction)
        db.commit()
        db.refresh(interaction)
        return {"message": "Interaction stored"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/interactions/{interaction_id}", response_model=schemas.MessageResponse)
def delete_interaction(interaction_id: int, db: Session = Depends(get_db)):
    try:
        deleted = delete_interaction_by_id(db, interaction_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Interaction not found")
        return {"message": "Interaction deleted"}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/users", response_model=List[schemas.UserInfo])
def list_users(db: Session = Depends(get_db)):
    return get_users(db)


@router.get("/products", response_model=List[schemas.ProductInfo])
def list_products(
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return get_products(db=db, skip=offset, limit=limit)


@router.get("/users/{user_id}/history", response_model=schemas.UserHistoryResponse)
def get_user_history(
    user_id: int,
    interaction_type: str = Query("all", pattern="^(all|view|like|purchase)$"),
):
    items = rec_service.get_user_history_filtered(user_id, interaction_type)
    return {"user_id": user_id, "items": items}


@router.delete("/users/{user_id}/history", response_model=schemas.MessageResponse)
def clear_user_history(user_id: int, db: Session = Depends(get_db)):
    try:
        deleted_count = delete_user_history(db, user_id)
        return {"message": f"Deleted {deleted_count} interactions"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/admin/stats", response_model=schemas.AdminStatsResponse)
def get_admin_stats(
    authorization: str | None = Header(default=None),
    user_id: int | None = Query(default=None, ge=1),
):
    _require_admin(authorization)
    return rec_service.get_admin_stats(user_id=user_id)
