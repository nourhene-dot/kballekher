from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from config.firebase import get_db
from datetime import datetime
from typing import Optional

router = APIRouter(prefix="/goals", tags=["Goals"])

class GoalCreate(BaseModel):
    title: str
    category: str  # performance, fitness, social
    target_value: float
    current_value: float = 0
    unit: str
    deadline: str

class GoalUpdate(BaseModel):
    current_value: Optional[float] = None
    completed: Optional[bool] = None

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

# ── GET GOALS ──
@router.get("/")
async def get_goals(authorization: str = Header(...)):
    try:
        payload = verify_token(authorization)
        user_id = payload["uid"]
        db = get_db()

        snap = db.collection("goals")\
            .where("user_id", "==", user_id).stream()

        goals = []
        for g in snap:
            gd = g.to_dict()
            gd["id"] = g.id
            gd["progress_percent"] = min(
                int(gd.get("current_value", 0)
                    / gd.get("target_value", 1) * 100),
                100
            )
            goals.append(gd)

        active = [g for g in goals if not g.get("completed")]
        completed = [g for g in goals if g.get("completed")]

        avg_progress = sum(
            g["progress_percent"] for g in active
        ) / len(active) if active else 0

        return {
            "success": True,
            "goals": goals,
            "active_count": len(active),
            "completed_count": len(completed),
            "avg_progress": round(avg_progress)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── CREATE GOAL ──
@router.post("/")
async def create_goal(
    goal: GoalCreate,
    authorization: str = Header(...)
):
    try:
        payload = verify_token(authorization)
        user_id = payload["uid"]
        db = get_db()

        goal_doc = {
            "user_id": user_id,
            "title": goal.title,
            "category": goal.category,
            "target_value": goal.target_value,
            "current_value": goal.current_value,
            "unit": goal.unit,
            "deadline": goal.deadline,
            "completed": False,
            "created_at": datetime.now()
        }

        ref = db.collection("goals").document()
        ref.set(goal_doc)
        goal_doc["id"] = ref.id

        return {"success": True, "goal": goal_doc}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── UPDATE GOAL ──
@router.put("/{goal_id}")
async def update_goal(
    goal_id: str,
    update: GoalUpdate,
    authorization: str = Header(...)
):
    try:
        payload = verify_token(authorization)
        user_id = payload["uid"]
        db = get_db()

        doc = db.collection("goals").document(goal_id).get()
        if not doc.exists:
            raise HTTPException(
                status_code=404, detail="Goal not found"
            )

        if doc.to_dict().get("user_id") != user_id:
            raise HTTPException(
                status_code=403, detail="Not authorized"
            )

        updates = {"updated_at": datetime.now()}
        if update.current_value is not None:
            updates["current_value"] = update.current_value
        if update.completed is not None:
            updates["completed"] = update.completed
            if update.completed:
                updates["completed_at"] = datetime.now()

        db.collection("goals")\
            .document(goal_id).update(updates)

        return {"success": True, "message": "Goal updated"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── DELETE GOAL ──
@router.delete("/{goal_id}")
async def delete_goal(
    goal_id: str,
    authorization: str = Header(...)
):
    try:
        payload = verify_token(authorization)
        user_id = payload["uid"]
        db = get_db()

        doc = db.collection("goals").document(goal_id).get()
        if not doc.exists:
            raise HTTPException(
                status_code=404, detail="Goal not found"
            )

        if doc.to_dict().get("user_id") != user_id:
            raise HTTPException(
                status_code=403, detail="Not authorized"
            )

        db.collection("goals").document(goal_id).delete()
        return {"success": True, "message": "Goal deleted"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))