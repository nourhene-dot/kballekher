from fastapi import APIRouter, HTTPException
from config.firebase import get_db

router = APIRouter(prefix="/courts", tags=["Courts"])

@router.get("/")
async def get_courts():
    try:
        db = get_db()
        courts = []
        
        for doc in db.collection("courts").stream():
            court = doc.to_dict()
            court["id"] = doc.id
            courts.append(court)
        
        return {
            "success": True,
            "courts": courts,
            "count": len(courts)
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{court_id}")
async def get_court(court_id: str):
    try:
        db = get_db()
        doc = db.collection("courts").document(court_id).get()
        
        if not doc.exists:
            raise HTTPException(status_code=404, detail="Court not found")
        
        court = doc.to_dict()
        court["id"] = doc.id
        
        return {
            "success": True,
            "court": court
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))