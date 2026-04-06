from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from config.firebase import get_db
from datetime import datetime
from typing import Optional, List

router = APIRouter(prefix="/messages", tags=["Messages"])

class MessageSend(BaseModel):
    receiver_id: str
    content: str
    type: str = "text"
    media_url: Optional[str] = None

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

# ── ENVOYER MESSAGE ──
@router.post("/")
async def send_message(
    msg: MessageSend,
    authorization: str = Header(...)
):
    try:
        payload = verify_token(authorization)
        sender_id = payload["uid"]
        db = get_db()

        message_doc = {
            "sender_id": sender_id,
            "receiver_id": msg.receiver_id,
            "content": msg.content,
            "type": msg.type,
            "media_url": msg.media_url,
            "read": False,
            "read_at": None,
            "sent_at": datetime.now()
        }

        ref = db.collection("messages").document()
        ref.set(message_doc)
        message_doc["id"] = ref.id

        return {"success": True, "message": message_doc}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── CONVERSATIONS ──
@router.get("/conversations")
async def get_conversations(authorization: str = Header(...)):
    try:
        payload = verify_token(authorization)
        user_id = payload["uid"]
        db = get_db()

        sent = db.collection("messages")\
            .where("sender_id", "==", user_id).stream()
        received = db.collection("messages")\
            .where("receiver_id", "==", user_id).stream()

        contacts = set()
        all_messages = []

        for m in sent:
            md = m.to_dict()
            md["id"] = m.id
            contacts.add(md["receiver_id"])
            all_messages.append(md)

        for m in received:
            md = m.to_dict()
            md["id"] = m.id
            contacts.add(md["sender_id"])
            all_messages.append(md)

        conversations = []
        for contact_id in contacts:
            contact_doc = db.collection("users")\
                .document(contact_id).get()
            if not contact_doc.exists:
                continue

            contact_data = contact_doc.to_dict()

            contact_msgs = [
                m for m in all_messages
                if m.get("sender_id") == contact_id
                or m.get("receiver_id") == contact_id
            ]

            contact_msgs.sort(
                key=lambda x: x.get("sent_at", datetime.min),
                reverse=True
            )

            unread = sum(
                1 for m in contact_msgs
                if m.get("receiver_id") == user_id
                and not m.get("read", False)
            )

            conversations.append({
                "contact_id": contact_id,
                "contact_name": contact_data.get("name", ""),
                "contact_level": contact_data.get("level", ""),
                "last_message": contact_msgs[0].get("content", "")
                    if contact_msgs else "",
                "last_time": contact_msgs[0].get("sent_at", "")
                    if contact_msgs else "",
                "unread_count": unread
                # ✅ Ajouter dans get_conversations
            conversations.sort(
                key=lambda x: x.get("last_time", datetime.min),
                reverse=True
            )
            })

        return {"success": True, "conversations": conversations}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── MESSAGES ENTRE DEUX USERS ──
@router.get("/{contact_id}")
async def get_messages(
    contact_id: str,
    authorization: str = Header(...)
):
    try:
        payload = verify_token(authorization)
        user_id = payload["uid"]
        db = get_db()

        sent = db.collection("messages")\
            .where("sender_id", "==", user_id)\
            .where("receiver_id", "==", contact_id).stream()

        received = db.collection("messages")\
            .where("sender_id", "==", contact_id)\
            .where("receiver_id", "==", user_id).stream()

        messages = []
        for m in list(sent) + list(received):
            md = m.to_dict()
            md["id"] = m.id
            messages.append(md)

        messages.sort(
            key=lambda x: x.get("sent_at", datetime.min)
        )

        # Marquer comme lus
        for m in messages:
            if m.get("receiver_id") == user_id \
                    and not m.get("read"):
                db.collection("messages")\
                    .document(m["id"])\
                    .update({
                        "read": True,
                        "read_at": datetime.now()
                    })

        return {"success": True, "messages": messages}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))