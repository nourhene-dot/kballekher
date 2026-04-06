from fastapi import APIRouter, HTTPException, status, Header
from pydantic import BaseModel
from config.firebase import get_db
from datetime import datetime
from typing import Optional
import jwt
import os

router = APIRouter(prefix="/bookings", tags=["Bookings"])

# ==============================
# 📌 MODELS
# ==============================

class BookingCreate(BaseModel):
    court_id: str
    date: str  # Format: "2025-04-01"
    start_time: str
    end_time: str
    duration: float = 1.0
    player_name: Optional[str] = None  # Pour réservation tiers
    player_phone: Optional[str] = None
    payment_method: str = "cash"
    notes: Optional[str] = None


class BookingUpdate(BaseModel):
    date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    notes: Optional[str] = None


# ==============================
# 📌 HELPER FUNCTIONS
# ==============================

def verify_token(authorization: str):
    """Extraire et vérifier le token JWT"""
    try:
        token = authorization.replace("Bearer ", "")
        payload = jwt.decode(token, os.getenv("JWT_SECRET", "secret"), algorithms=["HS256"])
        return payload
    except:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def check_user_slot_availability(db, user_id: str, date: str, time_slot: str) -> bool:
    """RÈGLE MÉTIER : 1 terrain max par user par créneau"""
    existing = db.collection("bookings")\
        .where("user_id", "==", user_id)\
        .where("date", "==", date)\
        .where("time_slot", "==", time_slot)\
        .where("status", "in", ["confirmed", "pending"]).get()
    
    return len(list(existing)) == 0


def check_court_availability(db, court_id: str, date: str, time_slot: str) -> bool:
    """RÈGLE MÉTIER : Vérifier disponibilité terrain"""
    existing = db.collection("bookings")\
        .where("court_id", "==", court_id)\
        .where("date", "==", date)\
        .where("time_slot", "==", time_slot)\
        .where("status", "in", ["confirmed", "pending"]).get()
    
    return len(list(existing)) == 0


# ==============================
# 📌 CREATE BOOKING
# ==============================

@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_booking(
    booking_data: BookingCreate,
    authorization: str = Header(...)
):
    """
    Créer une réservation avec validation des règles métier
    
    RÈGLES MÉTIER :
    - 1 terrain max par utilisateur par créneau
    - Type "coach_session" uniquement pour coachs
    - Terrain doit être disponible
    - Possibilité de réserver pour un tiers (player_name/phone)
    """
    try:
        # Vérifier token
        user_payload = verify_token(authorization)
        user_id = user_payload["uid"]
        user_role = user_payload["role"]
        
        db = get_db()
        
        # ✅ Vérifier que le terrain existe
        court = db.collection("courts").document(booking_data.court_id).get()
        if not court.exists:
            raise HTTPException(status_code=404, detail="Court not found")
        
        court_data = court.to_dict()
        
        if not court_data.get("available", False):
            raise HTTPException(status_code=400, detail="Court not available")
        
        # ✅ RÈGLE 1 : Vérifier que l'user n'a pas déjà un terrain sur ce créneau
        if not check_user_slot_availability(db, user_id, booking_data.date, booking_data.time_slot):
            raise HTTPException(
                status_code=400,
                detail="You already have a booking for this time slot"
            )
        
        # ✅ RÈGLE 2 : Vérifier disponibilité du terrain
        if not check_court_availability(db, booking_data.court_id, booking_data.date, booking_data.time_slot):
            raise HTTPException(
                status_code=400,
                detail="Court not available for this time slot"
            )
        
        # ✅ RÈGLE 3 : Vérifier type de réservation
        if booking_data.booking_type not in ["match", "coach_session"]:
            raise HTTPException(
                status_code=400,
                detail="Booking type must be 'match' or 'coach_session'"
            )
        
        # ✅ RÈGLE 4 : coach_session uniquement pour coachs
        if booking_data.booking_type == "coach_session" and user_role != "coach":
            raise HTTPException(
                status_code=403,
                detail="Only coaches can create coach_session bookings"
            )
        
        # ✅ Créer la réservation
        booking_doc = {
            "user_id": user_id,
            "court_id": booking_data.court_id,
            "court_name": court_data.get("name"),
            "date": booking_data.date,
            "start_time": booking_data.start_time,
            "end_time": booking_data.end_time, 
            "booking_type": booking_data.booking_type,
            "duration": booking_data.duration,
            "status": "confirmed",
            "total_price": court_data.get("price_per_hour", 0)
                  * booking_data.duration,
            "payment_method": booking_data.payment_method,
            "player_name": booking_data.player_name,  # Réservation tiers
            "player_phone": booking_data.player_phone,
            "notes": booking_data.notes,
            "created_at": datetime.now(),
            "updated_at": datetime.now()
        }
        
        booking_ref = db.collection("bookings").document()
        booking_ref.set(booking_doc)
        
        booking_doc["id"] = booking_ref.id
        
        return {
            "success": True,
            "message": "Booking created successfully",
            "booking": booking_doc
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==============================
# 📌 GET USER BOOKINGS
# ==============================

@router.get("/")
async def get_user_bookings(
    authorization: str = Header(...),
    status_filter: Optional[str] = None
):
    """Récupérer toutes les réservations de l'utilisateur connecté"""
    try:
        user_payload = verify_token(authorization)
        user_id = user_payload["uid"]
        
        db = get_db()
        
        query = db.collection("bookings").where("user_id", "==", user_id)
        
        if status_filter:
            query = query.where("status", "==", status_filter)
        
        bookings = query.order_by("date").order_by("time_slot").get()
        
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


# ==============================
# 📌 GET BOOKING BY ID
# ==============================

@router.get("/{booking_id}")
async def get_booking(
    booking_id: str,
    authorization: str = Header(...)
):
    """Récupérer les détails d'une réservation"""
    try:
        verify_token(authorization)
        
        db = get_db()
        booking = db.collection("bookings").document(booking_id).get()
        
        if not booking.exists:
            raise HTTPException(status_code=404, detail="Booking not found")
        
        booking_data = booking.to_dict()
        booking_data["id"] = booking.id
        
        return {
            "success": True,
            "booking": booking_data
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==============================
# 📌 UPDATE BOOKING
# ==============================

@router.put("/{booking_id}")
async def update_booking(
    booking_id: str,
    booking_update: BookingUpdate,
    authorization: str = Header(...)
):
    """Modifier une réservation"""
    try:
        user_payload = verify_token(authorization)
        user_id = user_payload["uid"]
        
        db = get_db()
        
        booking = db.collection("bookings").document(booking_id).get()
        if not booking.exists:
            raise HTTPException(status_code=404, detail="Booking not found")
        
        booking_data = booking.to_dict()
        
        # Vérifier propriété
        if booking_data["user_id"] != user_id:
            raise HTTPException(status_code=403, detail="Not authorized")
        
        updates = {"updated_at": datetime.now()}
        
        if booking_update.date:
            new_time_slot = booking_update.time_slot or booking_data["time_slot"]
            
            if not check_court_availability(db, booking_data["court_id"], booking_update.date, new_time_slot):
                raise HTTPException(status_code=400, detail="Court not available for new time slot")
            
            updates["date"] = booking_update.date
        
        if booking_update.time_slot:
            updates["time_slot"] = booking_update.time_slot
        
        if booking_update.notes:
            updates["notes"] = booking_update.notes
        
        db.collection("bookings").document(booking_id).update(updates)
        
        return {
            "success": True,
            "message": "Booking updated successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==============================
# 📌 CANCEL BOOKING
# ==============================

@router.delete("/{booking_id}")
async def cancel_booking(
    booking_id: str,
    authorization: str = Header(...)
):
    """Annuler une réservation"""
    try:
        user_payload = verify_token(authorization)
        user_id = user_payload["uid"]
        
        db = get_db()
        
        booking = db.collection("bookings").document(booking_id).get()
        if not booking.exists:
            raise HTTPException(status_code=404, detail="Booking not found")
        
        booking_data = booking.to_dict()
        
        if booking_data["user_id"] != user_id:
            raise HTTPException(status_code=403, detail="Not authorized")
        
        # Changer status au lieu de supprimer
        db.collection("bookings").document(booking_id).update({
            "status": "cancelled",
            "cancelled_at": datetime.now()
        })
        
        return {
            "success": True,
            "message": "Booking cancelled successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==============================
# 📌 CHECK COURT AVAILABILITY
# ==============================

@router.get("/court/{court_id}/availability")
async def check_court_slots(court_id: str, date: str):
    """Vérifier les créneaux disponibles pour un terrain"""
    try:
        db = get_db()
        
        court = db.collection("courts").document(court_id).get()
        if not court.exists:
            raise HTTPException(status_code=404, detail="Court not found")
        
        bookings = db.collection("bookings")\
            .where("court_id", "==", court_id)\
            .where("date", "==", date)\
            .where("status", "in", ["confirmed", "pending"]).get()
        
        booked_slots = [booking.to_dict()["time_slot"] for booking in bookings]
        
        # Créneaux 8h-22h par tranches de 1h
        all_slots = [f"{h:02d}:00-{h+1:02d}:00" for h in range(8, 22)]
        
        available_slots = [slot for slot in all_slots if slot not in booked_slots]
        
        return {
            "success": True,
            "court_id": court_id,
            "date": date,
            "available_slots": available_slots,
            "booked_slots": booked_slots
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))