from fastapi import APIRouter, HTTPException, status, Header
from pydantic import BaseModel, EmailStr
from config.firebase import get_db
from datetime import datetime, timedelta
from typing import Optional
import uuid
import jwt
import os
import hashlib

router = APIRouter(prefix="/auth", tags=["Authentication"])

# ==============================
# MODELS
# ==============================

class UserSignup(BaseModel):
    email: EmailStr
    password: str
    name: str
    # ✅ Rôle choisi à l'entrée : player ou coach
    role: str = "player"
    phone: Optional[str] = None
    level: Optional[str] = "beginner"
    location: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str
    # ✅ Rôle sélectionné sur l'écran d'accueil
    role: str

class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    level: Optional[str] = None
    location: Optional[str] = None
    bio: Optional[str] = None

# ==============================
# HELPERS
# ==============================

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def verify_password(password: str, hashed: str) -> bool:
    return hash_password(password) == hashed

def create_token(user_data: dict) -> str:
    payload = {
        "uid": user_data["uid"],
        "email": user_data["email"],
        "role": user_data["role"],
        "exp": datetime.utcnow() + timedelta(days=7)
    }
    return jwt.encode(
        payload,
        os.getenv("JWT_SECRET", "secret"),
        algorithm="HS256"
    )

def verify_token(authorization: str) -> dict:
    try:
        token = authorization.replace("Bearer ", "")
        return jwt.decode(
            token,
            os.getenv("JWT_SECRET", "secret"),
            algorithms=["HS256"]
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=401, detail="Token expired"
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=401, detail="Invalid token"
        )

# ==============================
# SIGNUP
# ==============================

@router.post("/signup", status_code=status.HTTP_201_CREATED)
async def signup(user_data: UserSignup):
    try:
        # ✅ Vérifier rôle valide
        # Admin ne peut pas s'inscrire via l'app
        if user_data.role not in ["player", "coach"]:
            raise HTTPException(
                status_code=400,
                detail="Role must be 'player' or 'coach'. "
                       "Admin accounts are created manually."
            )

        db = get_db()

        # Vérifier email unique
        existing = list(
            db.collection("users")
            .where("email", "==", user_data.email)
            .limit(1).stream()
        )
        if existing:
            raise HTTPException(
                status_code=400,
                detail="Email already exists"
            )

        user_id = str(uuid.uuid4())

        user_doc = {
            "uid": user_id,
            "id": user_id,
            "email": user_data.email,
            "password_hash": hash_password(user_data.password),
            "name": user_data.name,
            "role": user_data.role,
            "phone": user_data.phone,
            "level": user_data.level,
            "location": user_data.location,
            "bio": None,
            "active": True,
            "created_at": datetime.now(),
            "last_login": datetime.now()
        }

        db.collection("users").document(user_id).set(user_doc)

        # ✅ Créer stats pour joueur ET coach
        db.collection("stats").document(user_id).set({
            "user_id": user_id,
            "matches_played": 0,
            "matches_won": 0,
            "matches_lost": 0,
            "win_rate": 0.0,
            "win_streak": 0,
            "favorite_court": None,
            "total_play_time": 0,
            "last_updated": datetime.now()
        })

        # ✅ Si coach → créer collection students vide
        if user_data.role == "coach":
            db.collection("coach_students")\
                .document(user_id)\
                .set({"coach_id": user_id})

        user_response = {
            k: v for k, v in user_doc.items()
            if k != "password_hash"
        }

        return {
            "success": True,
            "user": user_response,
            "token": create_token(user_doc)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==============================
# LOGIN
# ==============================

@router.post("/login")
async def login(credentials: UserLogin):
    try:
        # ✅ Vérifier rôle sélectionné valide
        if credentials.role not in ["player", "coach", "admin"]:
            raise HTTPException(
                status_code=400,
                detail="Invalid role selected"
            )

        db = get_db()

        users = list(
            db.collection("users")
            .where("email", "==", credentials.email)
            .limit(1).stream()
        )

        if not users:
            raise HTTPException(
                status_code=401,
                detail="Email ou mot de passe incorrect"
            )

        user_data = users[0].to_dict()

        # ✅ Vérifier que le rôle correspond
        if user_data.get("role") != credentials.role:
            raise HTTPException(
                status_code=403,
                detail=f"Ce compte n'est pas un compte "
                       f"{credentials.role}. "
                       f"Veuillez sélectionner le bon rôle."
            )

        # Vérifier mot de passe
        if not verify_password(
            credentials.password,
            user_data.get("password_hash", "")
        ):
            raise HTTPException(
                status_code=401,
                detail="Email ou mot de passe incorrect"
            )

        # Vérifier compte actif
        if not user_data.get("active", True):
            raise HTTPException(
                status_code=403,
                detail="Account disabled"
            )

        # Mettre à jour last_login
        db.collection("users")\
            .document(user_data["uid"])\
            .update({"last_login": datetime.now()})

        user_response = {
            k: v for k, v in user_data.items()
            if k != "password_hash"
        }

        return {
            "success": True,
            "user": user_response,
            "token": create_token(user_data)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==============================
# GET PROFILE
# ==============================

@router.get("/me")
async def get_me(authorization: str = Header(...)):
    try:
        payload = verify_token(authorization)
        db = get_db()

        user_doc = db.collection("users")\
            .document(payload["uid"]).get()

        if not user_doc.exists:
            raise HTTPException(
                status_code=404,
                detail="User not found"
            )

        user_data = user_doc.to_dict()

        # Récupérer stats
        stats_doc = db.collection("stats")\
            .document(payload["uid"]).get()
        stats = stats_doc.to_dict() if stats_doc.exists else {}

        user_response = {
            k: v for k, v in user_data.items()
            if k != "password_hash"
        }
        user_response["stats"] = stats

        return {"success": True, "user": user_response}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==============================
# UPDATE PROFILE
# ==============================

@router.put("/profile")
async def update_profile(
    updates: ProfileUpdate,
    authorization: str = Header(...)
):
    try:
        payload = verify_token(authorization)
        db = get_db()

        safe_updates = {
            k: v for k, v in updates.dict().items()
            if v is not None
        }
        safe_updates["updated_at"] = datetime.now()

        db.collection("users")\
            .document(payload["uid"])\
            .update(safe_updates)

        return {
            "success": True,
            "message": "Profile updated"
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==============================
# FIND PARTNERS (dans auth car lié aux users)
# ==============================

@router.get("/find-partners")
async def find_partners(
    authorization: str = Header(...),
    level: Optional[str] = None,
    search: Optional[str] = None
):
    """
    Recherche de partenaires de jeu
    Accessible uniquement aux joueurs
    """
    try:
        payload = verify_token(authorization)
        current_user_id = payload["uid"]

        # ✅ Seuls les joueurs peuvent chercher des partenaires
        if payload.get("role") != "player":
            raise HTTPException(
                status_code=403,
                detail="Only players can find partners"
            )

        db = get_db()

        query = db.collection("users")\
            .where("role", "==", "player")\
            .where("active", "==", True)

        if level:
            query = query.where("level", "==", level)

        snap = query.stream()
        players = []

        for p in snap:
            pd = p.to_dict()

            # Exclure l'utilisateur courant
            if pd.get("uid") == current_user_id:
                continue

            # Filtre par nom si recherche
            if search and search.lower() not in \
                    pd.get("name", "").lower():
                continue

            # Récupérer stats
            stats_doc = db.collection("stats")\
                .document(p.id).get()
            stats = stats_doc.to_dict() \
                if stats_doc.exists else {}

            players.append({
                "id": p.id,
                "name": pd.get("name", ""),
                "level": pd.get("level", "beginner"),
                "location": pd.get("location", ""),
                "win_rate": round(
                    stats.get("win_rate", 0) * 100, 1
                ),
                "matches_played": stats.get(
                    "matches_played", 0
                ),
                "win_streak": stats.get("win_streak", 0)
            })

        return {
            "success": True,
            "players": players,
            "count": len(players)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))