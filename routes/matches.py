from fastapi import APIRouter, HTTPException, status, Header
from pydantic import BaseModel
from config.firebase import get_db
from datetime import datetime
from typing import Optional, List
import uuid

router = APIRouter(prefix="/matches", tags=["Matches"])

# ==============================
# MODELS
# ==============================

class MatchCreate(BaseModel):
    booking_id: str          # ← OBLIGATOIRE selon règle métier
    players: List[str]       # liste des user_id
    type: str = "doubles"    # singles ou doubles

class ScoreUpdate(BaseModel):
    team1: List[int]         # scores par set ex: [6, 4, 6]
    team2: List[int]         # scores par set ex: [3, 6, 3]
    mvp: Optional[str] = None

class MatchInvite(BaseModel):
    player_id: str

# ==============================
# HELPER
# ==============================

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
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

def update_stats_after_match(
    db, user_id: str,
    won: bool,
    duration: float,
    court_id: str
):
    """Mettre à jour les stats après un match"""
    stats_ref = db.collection("stats").document(user_id)
    stats_doc = stats_ref.get()

    if not stats_doc.exists:
        stats_ref.set({
            "user_id": user_id,
            "matches_played": 0,
            "matches_won": 0,
            "matches_lost": 0,
            "win_rate": 0.0,
            "win_streak": 0,
            "total_play_time": 0,
            "favorite_court": court_id,
            "last_updated": datetime.now()
        })
        stats_doc = stats_ref.get()

    stats = stats_doc.to_dict()
    new_played = stats["matches_played"] + 1
    new_won = stats["matches_won"] + (1 if won else 0)
    new_lost = stats["matches_lost"] + (0 if won else 1)
    new_streak = (stats.get("win_streak", 0) + 1) if won else 0
    new_play_time = stats.get("total_play_time", 0) + duration

    stats_ref.update({
        "matches_played": new_played,
        "matches_won": new_won,
        "matches_lost": new_lost,
        "win_rate": round(new_won / new_played, 2),
        "win_streak": new_streak,
        "total_play_time": new_play_time,
        "favorite_court": court_id,
        "last_updated": datetime.now()
    })

# ==============================
# CREATE MATCH
# ==============================

@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_match(
    match_data: MatchCreate,
    authorization: str = Header(...)
):
    """
    Créer un match — OBLIGATOIREMENT lié à une réservation
    Règle : booking_id obligatoire
    """
    try:
        payload = verify_token(authorization)
        user_id = payload["uid"]
        db = get_db()

        # ✅ Vérifier que la réservation existe
        booking = db.collection("bookings")\
            .document(match_data.booking_id).get()

        if not booking.exists:
            raise HTTPException(
                status_code=404,
                detail="Réservation introuvable. "
                       "Un match doit être lié à une réservation."
            )

        booking_data = booking.to_dict()

        # Vérifier que la réservation est confirmée
        if booking_data.get("status") != "confirmed":
            raise HTTPException(
                status_code=400,
                detail="La réservation doit être confirmée "
                       "avant de créer un match"
            )

        # Vérifier qu'aucun match n'existe déjà pour cette réservation
        existing_match = list(
            db.collection("matches")
            .where("booking_id", "==", match_data.booking_id)
            .limit(1).stream()
        )
        if existing_match:
            raise HTTPException(
                status_code=400,
                detail="Un match existe déjà pour cette réservation"
            )

        # Valider type
        if match_data.type not in ["singles", "doubles"]:
            raise HTTPException(
                status_code=400,
                detail="Type must be 'singles' or 'doubles'"
            )

        # Créer le match avec héritage des données de réservation
        match_doc = {
            "match_id": str(uuid.uuid4()),
            "booking_id": match_data.booking_id,  # ← clé étrangère
            "court_id": booking_data["court_id"],  # hérité
            "date": booking_data["date"],           # hérité
            "time": booking_data.get(
                "start_time",
                booking_data.get("time_slot", "")
            ),                                      # hérité
            "duration": booking_data.get(
                "duration_hours",
                booking_data.get("duration", 1)
            ),
            "type": match_data.type,
            "players": match_data.players or [user_id],
            "score": [],
            "mvp": None,
            "status": "pending",
            "created_at": datetime.now()
        }

        match_ref = db.collection("matches").document()
        match_ref.set(match_doc)
        match_doc["id"] = match_ref.id

        return {
            "success": True,
            "message": "Match créé avec succès",
            "match": match_doc
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==============================
# GET USER MATCHES
# ==============================

@router.get("/")
async def get_user_matches(
    authorization: str = Header(...),
    status_filter: Optional[str] = None
):
    try:
        payload = verify_token(authorization)
        user_id = payload["uid"]
        db = get_db()

        query = db.collection("matches")\
            .where("players", "array_contains", user_id)

        if status_filter:
            query = query.where("status", "==", status_filter)

        matches = query.order_by("date").get()

        matches_list = []
        for match in matches:
            m = match.to_dict()
            m["id"] = match.id
            matches_list.append(m)

        return {
            "success": True,
            "matches": matches_list,
            "count": len(matches_list)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==============================
# UPDATE SCORE
# ==============================

@router.put("/{match_id}/score")
async def update_score(
    match_id: str,
    score_data: ScoreUpdate,
    authorization: str = Header(...)
):
    """Enregistrer le score d'un match et mettre à jour les stats"""
    try:
        payload = verify_token(authorization)
        db = get_db()

        match = db.collection("matches").document(match_id).get()
        if not match.exists:
            raise HTTPException(
                status_code=404,
                detail="Match not found"
            )

        match_data = match.to_dict()

        # Vérifier que l'user est dans le match
        if payload["uid"] not in match_data.get("players", []):
            raise HTTPException(
                status_code=403,
                detail="Not authorized"
            )

        # Calculer gagnant
        team1_sets = sum(
            1 for t1, t2
            in zip(score_data.team1, score_data.team2)
            if t1 > t2
        )
        team2_sets = len(score_data.team1) - team1_sets
        team1_won = team1_sets > team2_sets

        # Mettre à jour le match
        db.collection("matches").document(match_id).update({
            "score": [{
                "team1": score_data.team1,
                "team2": score_data.team2
            }],
            "mvp": score_data.mvp,
            "status": "completed",
            "winner": "team1" if team1_won else "team2",
            "updated_at": datetime.now()
        })

        # Mettre à jour stats de tous les joueurs
        players = match_data.get("players", [])
        court_id = match_data.get("court_id", "")
        duration = match_data.get("duration", 1)
        half = len(players) // 2

        for i, player_id in enumerate(players):
            won = (i < half) == team1_won
            update_stats_after_match(
                db, player_id, won, duration, court_id
            )

        return {
            "success": True,
            "message": "Score enregistré et statistiques mises à jour"
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==============================
# INVITE PLAYER
# ==============================

@router.post("/{match_id}/invite")
async def invite_player(
    match_id: str,
    invite_data: MatchInvite,
    authorization: str = Header(...)
):
    try:
        payload = verify_token(authorization)
        db = get_db()

        match = db.collection("matches").document(match_id).get()
        if not match.exists:
            raise HTTPException(
                status_code=404, detail="Match not found"
            )

        match_data = match.to_dict()

        # Vérifier que le joueur n'est pas déjà dans le match
        if invite_data.player_id in match_data.get("players", []):
            raise HTTPException(
                status_code=400,
                detail="Player already in match"
            )

        # Créer notification d'invitation
        db.collection("notifications").add({
            "type": "match_invitation",
            "from_user": payload["uid"],
            "to_user": invite_data.player_id,
            "match_id": match_id,
            "status": "pending",
            "created_at": datetime.now()
        })

        return {
            "success": True,
            "message": "Invitation envoyée"
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))