from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from config.firebase import get_db
from datetime import datetime
from typing import Optional, List
import httpx
import os

router = APIRouter(prefix="/notifications", tags=["Notifications"])

# ==============================
# MODELS
# ==============================

class NotificationSend(BaseModel):
    user_id: str
    title: str
    body: str
    type: str  # booking, match, invitation, system
    data: Optional[dict] = None

class FCMNotification(BaseModel):
    token: str
    title: str
    body: str
    data: Optional[dict] = None

# ==============================
# HELPER
# ==============================

def verify_token(authorization: str) -> dict:
    import jwt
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
            detail="Invalid token"
        )

async def send_fcm_notification(
    fcm_token: str,
    title: str,
    body: str,
    data: dict = {}
):
    """Envoyer notification via Firebase Cloud Messaging"""
    fcm_server_key = os.getenv("FCM_SERVER_KEY")

    if not fcm_server_key:
        print("⚠️ FCM_SERVER_KEY not configured")
        return False

    headers = {
        "Authorization": f"key={fcm_server_key}",
        "Content-Type": "application/json"
    }

    payload = {
        "to": fcm_token,
        "notification": {
            "title": title,
            "body": body,
            "sound": "default"
        },
        "data": data,
        "priority": "high"
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://fcm.googleapis.com/fcm/send",
            json=payload,
            headers=headers
        )
        return response.status_code == 200

async def save_notification(
    db,
    user_id: str,
    title: str,
    body: str,
    notif_type: str,
    data: dict = {}
):
    """Sauvegarder notification dans Firestore"""
    db.collection("notifications").add({
        "user_id": user_id,
        "title": title,
        "body": body,
        "type": notif_type,
        "data": data,
        "read": False,
        "created_at": datetime.now()
    })

# ==============================
# ENREGISTRER TOKEN FCM
# ==============================

@router.post("/register-token")
async def register_fcm_token(
    token_data: dict,
    authorization: str = Header(...)
):
    """Enregistrer le token FCM d'un appareil"""
    try:
        payload = verify_token(authorization)
        db = get_db()

        db.collection("users")\
            .document(payload["uid"])\
            .update({
                "fcm_token": token_data["fcm_token"],
                "device_updated_at": datetime.now()
            })

        return {
            "success": True,
            "message": "FCM token registered"
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==============================
# ENVOYER NOTIFICATION
# ==============================

@router.post("/send")
async def send_notification(
    notif_data: NotificationSend,
    authorization: str = Header(...)
):
    """Envoyer une notification à un utilisateur"""
    try:
        verify_token(authorization)
        db = get_db()

        # Récupérer token FCM de l'utilisateur
        user_doc = db.collection("users")\
            .document(notif_data.user_id).get()

        if not user_doc.exists:
            raise HTTPException(
                status_code=404,
                detail="User not found"
            )

        user_data = user_doc.to_dict()
        fcm_token = user_data.get("fcm_token")

        # Sauvegarder dans Firestore
        await save_notification(
            db,
            notif_data.user_id,
            notif_data.title,
            notif_data.body,
            notif_data.type,
            notif_data.data or {}
        )

        # Envoyer via FCM si token disponible
        sent = False
        if fcm_token:
            sent = await send_fcm_notification(
                fcm_token,
                notif_data.title,
                notif_data.body,
                notif_data.data or {}
            )

        return {
            "success": True,
            "message": "Notification saved",
            "push_sent": sent
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==============================
# NOTIFICATIONS BOOKING
# ==============================

async def notify_booking_confirmed(db, booking_id: str):
    """Notification automatique après réservation"""
    booking = db.collection("bookings")\
        .document(booking_id).get()

    if not booking.exists:
        return

    booking_data = booking.to_dict()
    user_id = booking_data["user_id"]

    await save_notification(
        db,
        user_id,
        "✅ Réservation confirmée",
        f"Votre terrain est réservé le "
        f"{booking_data['date']} à "
        f"{booking_data['start_time']}",
        "booking",
        {"booking_id": booking_id}
    )

    # Envoyer FCM
    user_doc = db.collection("users").document(user_id).get()
    if user_doc.exists:
        fcm_token = user_doc.to_dict().get("fcm_token")
        if fcm_token:
            await send_fcm_notification(
                fcm_token,
                "✅ Réservation confirmée",
                f"Terrain réservé le {booking_data['date']} "
                f"à {booking_data['start_time']}",
                {"booking_id": booking_id, "type": "booking"}
            )

# ==============================
# NOTIFICATIONS MATCH
# ==============================

async def notify_match_invitation(
    db,
    from_user_id: str,
    to_user_id: str,
    match_id: str
):
    """Notification d'invitation à un match"""
    from_user = db.collection("users")\
        .document(from_user_id).get()
    from_name = from_user.to_dict().get("name", "Un joueur") \
        if from_user.exists else "Un joueur"

    await save_notification(
        db,
        to_user_id,
        "🎾 Invitation match",
        f"{from_name} vous invite à rejoindre un match",
        "match_invitation",
        {
            "match_id": match_id,
            "from_user": from_user_id
        }
    )

    to_user = db.collection("users").document(to_user_id).get()
    if to_user.exists:
        fcm_token = to_user.to_dict().get("fcm_token")
        if fcm_token:
            await send_fcm_notification(
                fcm_token,
                "🎾 Invitation match",
                f"{from_name} vous invite à rejoindre un match",
                {"match_id": match_id, "type": "match_invitation"}
            )

# ==============================
# GET USER NOTIFICATIONS
# ==============================

@router.get("/")
async def get_notifications(
    authorization: str = Header(...)
):
    try:
        payload = verify_token(authorization)
        db = get_db()

        notifs = db.collection("notifications")\
            .where("user_id", "==", payload["uid"])\
            .order_by("created_at", direction="DESCENDING")\
            .limit(50)\
            .stream()

        notifs_list = []
        for n in notifs:
            nd = n.to_dict()
            nd["id"] = n.id
            notifs_list.append(nd)

        return {
            "success": True,
            "notifications": notifs_list,
            "unread": sum(
                1 for n in notifs_list
                if not n.get("read", False)
            )
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==============================
# MARQUER COMME LU
# ==============================

@router.put("/{notif_id}/read")
async def mark_as_read(
    notif_id: str,
    authorization: str = Header(...)
):
    try:
        verify_token(authorization)
        db = get_db()

        db.collection("notifications")\
            .document(notif_id)\
            .update({
                "read": True,
                "read_at": datetime.now()
            })

        return {"success": True, "message": "Marked as read"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))