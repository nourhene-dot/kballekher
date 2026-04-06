from fastapi import APIRouter, HTTPException, Header
from config.firebase import get_db
from typing import Optional

router = APIRouter(prefix="/videos", tags=["Videos"])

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

# ── GET VIDEOS ──
@router.get("/")
async def get_videos(
    category: Optional[str] = None,
    level: Optional[str] = None
):
    try:
        db = get_db()
        query = db.collection("videos")

        if category:
            query = query.where("category", "==", category)
        if level:
            query = query.where("level", "==", level)

        snap = query.stream()
        videos = []
        for v in snap:
            vd = v.to_dict()
            vd["id"] = v.id
            videos.append(vd)

        return {
            "success": True,
            "videos": videos,
            "count": len(videos)
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── SAVE VIDEO ──
@router.post("/{video_id}/save")
async def save_video(
    video_id: str,
    authorization: str = Header(...)
):
    try:
        payload = verify_token(authorization)
        user_id = payload["uid"]
        db = get_db()

        db.collection("saved_videos").add({
            "user_id": user_id,
            "video_id": video_id,
            "saved_at": __import__("datetime").datetime.now()
        })

        return {"success": True, "message": "Video saved"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))