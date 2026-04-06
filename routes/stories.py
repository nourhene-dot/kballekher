from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from config.firebase import get_db
from datetime import datetime, timedelta
from typing import Optional

router = APIRouter(prefix="/stories", tags=["Stories"])

class StoryCreate(BaseModel):
    caption: Optional[str] = None
    media_url: str
    media_type: str = "image"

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

# ── GET ACTIVE STORIES ──
@router.get("/")
async def get_stories(authorization: str = Header(...)):
    try:
        verify_token(authorization)
        db = get_db()

        snap = db.collection("stories")\
            .where("active", "==", True).stream()

        stories = []
        now = datetime.now()

        for s in snap:
            sd = s.to_dict()
            expires = sd.get("expires_at")

            if expires and hasattr(expires, "seconds"):
                exp_dt = datetime.fromtimestamp(
                    expires.seconds
                )
                if exp_dt < now:
                    db.collection("stories")\
                        .document(s.id)\
                        .update({"active": False})
                    continue

            sd["id"] = s.id

            user_doc = db.collection("users")\
                .document(sd.get("user_id", "")).get()
            if user_doc.exists:
                sd["user_name"] = \
                    user_doc.to_dict().get("name", "")

            stories.append(sd)

        return {"success": True, "stories": stories}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── CREATE STORY ──
@router.post("/")
async def create_story(
    story: StoryCreate,
    authorization: str = Header(...)
):
    try:
        payload = verify_token(authorization)
        user_id = payload["uid"]
        db = get_db()

        expires_at = datetime.now() + timedelta(hours=24)

        story_doc = {
            "user_id": user_id,
            "caption": story.caption,
            "media_url": story.media_url,
            "media_type": story.media_type,
            "active": True,
            "viewers": [],
            "views_count": 0,
            "created_at": datetime.now(),
            "expires_at": expires_at
        }

        ref = db.collection("stories").document()
        ref.set(story_doc)
        story_doc["id"] = ref.id

        return {"success": True, "story": story_doc}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── VIEW STORY ──
@router.post("/{story_id}/view")
async def view_story(
    story_id: str,
    authorization: str = Header(...)
):
    try:
        payload = verify_token(authorization)
        user_id = payload["uid"]
        db = get_db()

        doc = db.collection("stories").document(story_id).get()
        if not doc.exists:
            raise HTTPException(
                status_code=404, detail="Story not found"
            )

        sd = doc.to_dict()
        viewers = sd.get("viewers", [])

        if user_id not in viewers:
            viewers.append(user_id)
            db.collection("stories")\
                .document(story_id)\
                .update({
                    "viewers": viewers,
                    "views_count": len(viewers)
                })

        return {"success": True}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))