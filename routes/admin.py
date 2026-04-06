from fastapi import APIRouter, HTTPException, status, Header
from pydantic import BaseModel
from config.firebase import get_db
from datetime import datetime
from typing import Optional
import jwt
import os

router = APIRouter(prefix="/admin", tags=["Admin"])

# ==============================
# 📌 MODELS
# ==============================

class CourtCreate(BaseModel):
    name: str
    type: str  # indoor, outdoor
    surface: str  # cement, grass, artificial
    price_per_hour: float
    location: str
    capacity: int = 4
    available: bool = True


class CourtUpdate(BaseModel):
    name: Optional[str] = None
    type: Optional[str] = None
    surface: Optional[str] = None
    price_per_hour: Optional[float] = None
    location: Optional[str] = None
    capacity: Optional[int] = None
    available: Optional[bool] = None


# ==============================
# 📌 HELPER
# ==============================

def verify_admin(authorization: str):
    """Vérifier que l'utilisateur est admin"""
    try:
        token = authorization.replace("Bearer ", "")
        payload = jwt.decode(token, os.getenv("JWT_SECRET", "secret"), algorithms=["HS256"])
        
        if payload.get("role") != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        return payload
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


# ==============================
# 📌 CREATE COURT
# ==============================

@router.post("/courts", status_code=status.HTTP_201_CREATED)
async def create_court(
    court_data: CourtCreate,
    authorization: str = Header(...)
):
    """Créer un nouveau terrain (admin only)"""
    try:
        verify_admin(authorization)
        
        db = get_db()
        
        court_doc = {
            **court_data.dict(),
            "created_at": datetime.now(),
            "updated_at": datetime.now()
        }
        
        court_ref = db.collection("courts").document()
        court_ref.set(court_doc)
        
        court_doc["id"] = court_ref.id
        
        return {
            "success": True,
            "message": "Court created successfully",
            "court": court_doc
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==============================
# 📌 UPDATE COURT
# ==============================

@router.put("/courts/{court_id}")
async def update_court(
    court_id: str,
    court_update: CourtUpdate,
    authorization: str = Header(...)
):
    """Modifier un terrain (admin only)"""
    try:
        verify_admin(authorization)
        
        db = get_db()
        
        court = db.collection("courts").document(court_id).get()
        if not court.exists:
            raise HTTPException(status_code=404, detail="Court not found")
        
        updates = {
            k: v for k, v in court_update.dict().items() if v is not None
        }
        updates["updated_at"] = datetime.now()
        
        db.collection("courts").document(court_id).update(updates)
        
        return {
            "success": True,
            "message": "Court updated successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==============================
# 📌 DELETE COURT
# ==============================

@router.delete("/courts/{court_id}")
async def delete_court(
    court_id: str,
    authorization: str = Header(...)
):
    """Supprimer un terrain (admin only)"""
    try:
        verify_admin(authorization)
        
        db = get_db()
        
        court = db.collection("courts").document(court_id).get()
        if not court.exists:
            raise HTTPException(status_code=404, detail="Court not found")
        
        db.collection("courts").document(court_id).delete()
        
        return {
            "success": True,
            "message": "Court deleted successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==============================
# 📌 GET ALL BOOKINGS
# ==============================

@router.get("/bookings")
async def get_all_bookings(
    authorization: str = Header(...),
    status_filter: Optional[str] = None
):
    """Récupérer toutes les réservations (admin only)"""
    try:
        verify_admin(authorization)
        
        db = get_db()
        
        query = db.collection("bookings")
        
        if status_filter:
            query = query.where("status", "==", status_filter)
        
        bookings = query.order_by("date").order_by("start_time").get()
        
        bookings_list = []
        for booking in bookings:
            booking_data = booking.to_dict()
            booking_data["id"] = booking.id
            bookings_list.append(booking_data)
        
        return {
            "success": True,
            "bookings": bookings_list,
            "count": len(bookings_list)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    






@router.get("/stats")
async def get_global_stats(authorization: str = Header(...)):
    verify_admin(authorization)
    db = get_db()

    users = list(db.collection("users").stream())
    bookings = list(db.collection("bookings").stream())
    matches = list(db.collection("matches").stream())
    courts = list(db.collection("courts").stream())

    total_revenue = sum(
        b.to_dict().get("total_price", 0)
        for b in bookings
        if b.to_dict().get("status") == "confirmed"
    )

    return {
        "success": True,
        "stats": {
            "total_users": len(users),
            "total_bookings": len(bookings),
            "total_matches": len(matches),
            "total_courts": len(courts),
            "total_revenue": total_revenue,
            "active_users": sum(
                1 for u in users
                if u.to_dict().get("active", True)
            )
        }
    }


# ==============================
# 📌 GET ALL USERS
# ==============================

@router.get("/users")
async def get_all_users(authorization: str = Header(...)):
    """Récupérer tous les utilisateurs (admin only)"""
    try:
        verify_admin(authorization)
        
        db = get_db()
        
        users = db.collection("users").stream()
        
        users_list = []
        for user in users:
            user_data = user.to_dict()
            user_data["id"] = user.id
            users_list.append(user_data)
        
        return {
            "success": True,
            "users": users_list,
            "count": len(users_list)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    