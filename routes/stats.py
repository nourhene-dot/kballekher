from fastapi import APIRouter, HTTPException
from config.firebase import get_db

router = APIRouter(prefix="/stats", tags=["Stats"])

@router.get("/user/{user_id}")
async def get_user_stats(user_id: str):
    try:
        db = get_db()
        doc = db.collection("stats").document(user_id).get()
        
        if not doc.exists:
            raise HTTPException(status_code=404, detail="Stats not found")
        
        return {
            "success": True,
            "stats": doc.to_dict()
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))