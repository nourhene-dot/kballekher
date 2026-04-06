from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import os
from dotenv import load_dotenv

from routes.auth import router as auth_router
from routes.courts import router as courts_router
from routes.stats import router as stats_router
from routes.bookings import router as bookings_router
from routes.admin import router as admin_router
from routes.notifications import router as notifications_router
from routes.emails import router as emails_router
from routes.performance import router as performance_router
from routes.matches import router as matches_router
from routes.messages import router as messages_router
from routes.tournaments import router as tournaments_router
from routes.achievements import router as achievements_router
from routes.goals import router as goals_router
from routes.videos import router as videos_router
from routes.stories import router as stories_router

load_dotenv()

app = FastAPI(
    title="SUMMA Padel API",
    description="API pour gestion de padel - SUMMA",
    version="1.0.0"
)

origins = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:5173,http://localhost:8080,"
    "https://kballekher.vercel.app"
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(courts_router)
app.include_router(stats_router)
app.include_router(bookings_router)
app.include_router(admin_router)
app.include_router(matches_router) 
app.include_router(notifications_router)
app.include_router(emails_router)
app.include_router(performance_router)  
app.include_router(messages_router)
app.include_router(tournaments_router)
app.include_router(achievements_router)
app.include_router(goals_router)
app.include_router(videos_router)
app.include_router(stories_router)
@app.get("/")
def root():
    return {
        "message": "SUMMA Padel API is running",
        "version": "1.0.0",
        "docs": "/docs",
        "endpoints": {
            "auth": "/auth",
            "courts": "/courts",
            "bookings": "/bookings",
            "matches": "/matches",
            "stats": "/stats",
            "admin": "/admin"
        }
    }
@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "firebase": "connected"
    }