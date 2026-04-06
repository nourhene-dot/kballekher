from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from config.firebase import get_db
from datetime import datetime
from typing import Optional, List

router = APIRouter(prefix="/tournaments", tags=["Tournaments"])

class TournamentCreate(BaseModel):
    name: str
    description: str
    format: str = "round_robin"
    location: str
    start_date: str
    end_date: str
    entry_fee: float = 0
    max_participants: int = 16

def verify_token(authorization: str) -> dict:
    import jwt, os
    try:
        token = authorization.replace("Bearer ", "")
        return jwt.decode(
            token,
            os.getenv("JWT_SECRET", "secret"),
            algorithms=["HS256"]
        )
    except:
        raise HTTPException(status_code=401, detail="Invalid token")

# ── GET ALL TOURNAMENTS ──
@router.get("/")
async def get_tournaments():
    try:
        db = get_db()
        snap = db.collection("tournaments").stream()

        tournaments = []
        for t in snap:
            td = t.to_dict()
            td["id"] = t.id
            td["participants_count"] = len(
                td.get("participants", [])
            )

            now = datetime.now().strftime("%Y-%m-%d")
            if td.get("start_date", "") > now:
                td["status"] = "upcoming"
            elif td.get("end_date", "") < now:
                td["status"] = "ended"
            else:
                td["status"] = "active"

            tournaments.append(td)

        return {
            "success": True,
            "tournaments": tournaments,
            "count": len(tournaments)
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── GET TOURNAMENT BY ID ──
@router.get("/{tournament_id}")
async def get_tournament(tournament_id: str):
    try:
        db = get_db()
        doc = db.collection("tournaments")\
            .document(tournament_id).get()

        if not doc.exists:
            raise HTTPException(
                status_code=404,
                detail="Tournament not found"
            )

        td = doc.to_dict()
        td["id"] = doc.id
        return {"success": True, "tournament": td}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── S'INSCRIRE À UN TOURNOI ──
@router.post("/{tournament_id}/register")
async def register_tournament(
    tournament_id: str,
    authorization: str = Header(...)
):
    try:
        payload = verify_token(authorization)
        user_id = payload["uid"]
        db = get_db()

        doc = db.collection("tournaments")\
            .document(tournament_id).get()

        if not doc.exists:
            raise HTTPException(
                status_code=404,
                detail="Tournament not found"
            )

        td = doc.to_dict()
        participants = td.get("participants", [])

        if user_id in participants:
            raise HTTPException(
                status_code=400,
                detail="Already registered"
            )

        if len(participants) >= td.get("max_participants", 16):
            raise HTTPException(
                status_code=400,
                detail="Tournament is full"
            )

        participants.append(user_id)
        db.collection("tournaments")\
            .document(tournament_id)\
            .update({"participants": participants})

        return {
            "success": True,
            "message": "Successfully registered"
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── SE DÉSINSCRIRE ──
@router.delete("/{tournament_id}/unregister")
async def unregister_tournament(
    tournament_id: str,
    authorization: str = Header(...)
):
    try:
        payload = verify_token(authorization)
        user_id = payload["uid"]
        db = get_db()

        doc = db.collection("tournaments")\
            .document(tournament_id).get()

        if not doc.exists:
            raise HTTPException(
                status_code=404,
                detail="Tournament not found"
            )

        td = doc.to_dict()
        participants = td.get("participants", [])

        if user_id not in participants:
            raise HTTPException(
                status_code=400,
                detail="Not registered"
            )

        participants.remove(user_id)
        db.collection("tournaments")\
            .document(tournament_id)\
            .update({"participants": participants})

        return {
            "success": True,
            "message": "Successfully unregistered"
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── GET RANKINGS ──
@router.get("/{tournament_id}/rankings")
async def get_rankings(tournament_id: str):
    try:
        db = get_db()
        doc = db.collection("tournaments")\
            .document(tournament_id).get()

        if not doc.exists:
            raise HTTPException(
                status_code=404,
                detail="Tournament not found"
            )

        td = doc.to_dict()
        participants = td.get("participants", [])

        rankings = []
        for i, user_id in enumerate(participants):
            user_doc = db.collection("users")\
                .document(user_id).get()
            stats_doc = db.collection("stats")\
                .document(user_id).get()

            if user_doc.exists:
                user_data = user_doc.to_dict()
                stats = stats_doc.to_dict() \
                    if stats_doc.exists else {}

                rankings.append({
                    "rank": i + 1,
                    "user_id": user_id,
                    "name": user_data.get("name", ""),
                    "level": user_data.get("level", ""),
                    "wins": stats.get("matches_won", 0),
                    "losses": stats.get("matches_lost", 0),
                    "win_rate": stats.get("win_rate", 0),
                    "points": stats.get("matches_won", 0) * 100
                })

        rankings.sort(
            key=lambda x: x["points"],
            reverse=True
        )
        for i, r in enumerate(rankings):
            r["rank"] = i + 1

        return {"success": True, "rankings": rankings}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))