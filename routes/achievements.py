from fastapi import APIRouter, HTTPException, Header
from config.firebase import get_db
from datetime import datetime

router = APIRouter(prefix="/achievements", tags=["Achievements"])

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

ACHIEVEMENTS_CONFIG = [
    {
        "id": "first_victory",
        "title": "First Victory",
        "description": "Win your first match",
        "icon": "trophy",
        "condition": lambda s: s.get("matches_won", 0) >= 1
    },
    {
        "id": "win_streak_5",
        "title": "Win Streak",
        "description": "Win 5 matches in a row",
        "icon": "flame",
        "condition": lambda s: s.get("win_streak", 0) >= 5
    },
    {
        "id": "rising_star",
        "title": "Rising Star",
        "description": "Reach top 20 in rankings",
        "icon": "star",
        "condition": lambda s: s.get("matches_played", 0) >= 20
    },
    {
        "id": "veteran",
        "title": "Veteran",
        "description": "Play 50 matches",
        "icon": "award",
        "condition": lambda s: s.get("matches_played", 0) >= 50
    },
    {
        "id": "dominant",
        "title": "Dominant",
        "description": "Achieve 70% win rate",
        "icon": "zap",
        "condition": lambda s: s.get("win_rate", 0) >= 0.7
    },
    {
        "id": "champion",
        "title": "Tournament Champion",
        "description": "Win an official tournament",
        "icon": "trophy",
        "condition": lambda s: s.get("tournaments_won", 0) >= 1
    }
]

@router.get("/{user_id}")
async def get_achievements(
    user_id: str,
    authorization: str = Header(...)
):
    try:
        verify_token(authorization)
        db = get_db()

        stats_doc = db.collection("stats")\
            .document(user_id).get()

        if not stats_doc.exists:
            raise HTTPException(
                status_code=404,
                detail="Stats not found"
            )

        stats = stats_doc.to_dict()

        # Récupérer achievements déjà sauvegardés
        saved_snap = db.collection("achievements")\
            .where("user_id", "==", user_id).stream()

        saved = {
            a.to_dict()["achievement_id"]: a.to_dict()
            for a in saved_snap
        }

        achievements = []
        newly_unlocked = []

        for config in ACHIEVEMENTS_CONFIG:
            is_unlocked = config["condition"](stats)
            already_saved = config["id"] in saved

            if is_unlocked and not already_saved:
                # Sauvegarder nouveau achievement
                db.collection("achievements").add({
                    "user_id": user_id,
                    "achievement_id": config["id"],
                    "unlocked_at": datetime.now()
                })
                newly_unlocked.append(config["title"])

            unlock_date = None
            if config["id"] in saved:
                unlock_date = str(
                    saved[config["id"]].get("unlocked_at", "")
                )[:10]

            achievements.append({
                "id": config["id"],
                "title": config["title"],
                "description": config["description"],
                "icon": config["icon"],
                "unlocked": is_unlocked,
                "unlocked_at": unlock_date,
                "progress": calculate_progress(
                    config["id"], stats
                )
            })

        unlocked_count = sum(
            1 for a in achievements if a["unlocked"]
        )

        return {
            "success": True,
            "achievements": achievements,
            "total": len(achievements),
            "unlocked": unlocked_count,
            "locked": len(achievements) - unlocked_count,
            "completion_percent": round(
                unlocked_count / len(achievements) * 100
            ),
            "newly_unlocked": newly_unlocked
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def calculate_progress(achievement_id: str, stats: dict) -> int:
    if achievement_id == "first_victory":
        return min(stats.get("matches_won", 0) * 100, 100)
    elif achievement_id == "win_streak_5":
        return min(stats.get("win_streak", 0) * 20, 100)
    elif achievement_id == "rising_star":
        return min(stats.get("matches_played", 0) * 5, 100)
    elif achievement_id == "veteran":
        return min(stats.get("matches_played", 0) * 2, 100)
    elif achievement_id == "dominant":
        return min(
            int(stats.get("win_rate", 0) / 0.7 * 100), 100
        )
    elif achievement_id == "champion":
        return min(
            stats.get("tournaments_won", 0) * 100, 100
        )
    return 0