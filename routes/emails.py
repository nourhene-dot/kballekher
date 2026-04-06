from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel, EmailStr
from config.firebase import get_db
from datetime import datetime
from typing import Optional
import smtplib
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication

router = APIRouter(prefix="/emails", tags=["Emails"])

# ==============================
# HELPER EMAIL
# ==============================

def send_email(
    to_email: str,
    subject: str,
    html_content: str,
    attachment_bytes: bytes = None,
    attachment_name: str = None
):
    """Envoyer email via SMTP Gmail"""
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_pass = os.getenv("SMTP_PASSWORD")
    from_email = os.getenv("FROM_EMAIL", smtp_user)

    if not smtp_user or not smtp_pass:
        print("⚠️ SMTP not configured")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"SUMMA Padel <{from_email}>"
    msg["To"] = to_email

    msg.attach(MIMEText(html_content, "html"))

    # Joindre PDF si fourni
    if attachment_bytes and attachment_name:
        part = MIMEApplication(
            attachment_bytes,
            Name=attachment_name
        )
        part["Content-Disposition"] = \
            f'attachment; filename="{attachment_name}"'
        msg.attach(part)

    try:
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(
                from_email, to_email, msg.as_string()
            )
        return True
    except Exception as e:
        print(f"Email error: {e}")
        return False

# ==============================
# TEMPLATES EMAIL
# ==============================

def template_booking_confirmation(
    player_name: str,
    court_name: str,
    date: str,
    start_time: str,
    end_time: str,
    total_price: float,
    booking_id: str
) -> str:
    return f"""
    <html>
    <body style="font-family: Arial; background: #f5f5f5; padding: 20px;">
      <div style="max-width:600px; margin:auto; background:white;
                  border-radius:12px; overflow:hidden;">

        <div style="background: linear-gradient(135deg, #f97316, #14b8a6);
                    padding:30px; text-align:center;">
          <h1 style="color:white; margin:0;">SUMMA Padel</h1>
          <p style="color:rgba(255,255,255,0.9);">
            Confirmation de réservation
          </p>
        </div>

        <div style="padding:30px;">
          <h2>Bonjour {player_name} 👋</h2>
          <p>Votre réservation est confirmée !</p>

          <div style="background:#f9fafb; border-radius:8px;
                      padding:20px; margin:20px 0;">
            <h3 style="color:#f97316; margin-top:0;">
              📋 Détails de la réservation
            </h3>
            <table style="width:100%; border-collapse:collapse;">
              <tr>
                <td style="padding:8px 0; color:#6b7280;">
                  Terrain
                </td>
                <td style="padding:8px 0; font-weight:bold;">
                  {court_name}
                </td>
              </tr>
              <tr>
                <td style="padding:8px 0; color:#6b7280;">Date</td>
                <td style="padding:8px 0; font-weight:bold;">
                  {date}
                </td>
              </tr>
              <tr>
                <td style="padding:8px 0; color:#6b7280;">Horaire</td>
                <td style="padding:8px 0; font-weight:bold;">
                  {start_time} - {end_time}
                </td>
              </tr>
              <tr>
                <td style="padding:8px 0; color:#6b7280;">
                  Prix total
                </td>
                <td style="padding:8px 0; font-weight:bold;
                           color:#16a34a;">
                  {total_price} TND
                </td>
              </tr>
              <tr>
                <td style="padding:8px 0; color:#6b7280;">
                  Référence
                </td>
                <td style="padding:8px 0; font-size:12px;
                           color:#9ca3af;">
                  {booking_id}
                </td>
              </tr>
            </table>
          </div>

          <div style="background:#fef3c7; border-radius:8px;
                      padding:15px; margin:20px 0;">
            <p style="margin:0; color:#92400e;">
              💡 <strong>Prochain pas :</strong>
              Depuis l'application, créez votre match
              pour cette réservation et invitez vos joueurs !
            </p>
          </div>

          <p style="color:#6b7280; font-size:14px;">
            Annulation gratuite jusqu'à 24h avant le match.
          </p>
        </div>

        <div style="background:#f9fafb; padding:20px;
                    text-align:center;">
          <p style="color:#9ca3af; font-size:12px; margin:0;">
            SUMMA Padel — Tunis, Tunisie
          </p>
        </div>
      </div>
    </body>
    </html>
    """

def template_password_reset(
    player_name: str,
    reset_link: str
) -> str:
    return f"""
    <html>
    <body style="font-family: Arial; background: #f5f5f5; padding: 20px;">
      <div style="max-width:600px; margin:auto; background:white;
                  border-radius:12px; overflow:hidden;">

        <div style="background: linear-gradient(135deg, #ef4444, #f97316);
                    padding:30px; text-align:center;">
          <h1 style="color:white; margin:0;">SUMMA Padel</h1>
          <p style="color:rgba(255,255,255,0.9);">
            Réinitialisation du mot de passe
          </p>
        </div>

        <div style="padding:30px;">
          <h2>Bonjour {player_name} 👋</h2>
          <p>
            Vous avez demandé à réinitialiser votre mot de passe.
          </p>

          <div style="text-align:center; margin:30px 0;">
            <a href="{reset_link}"
               style="background: linear-gradient(135deg, #f97316, #14b8a6);
                      color:white; padding:15px 40px;
                      border-radius:8px; text-decoration:none;
                      font-weight:bold; font-size:16px;">
              Réinitialiser mon mot de passe
            </a>
          </div>

          <div style="background:#fef2f2; border-radius:8px;
                      padding:15px; margin:20px 0;">
            <p style="margin:0; color:#991b1b; font-size:14px;">
              ⚠️ Ce lien expire dans <strong>1 heure</strong>.
              Si vous n'avez pas demandé cette action,
              ignorez cet email.
            </p>
          </div>
        </div>
      </div>
    </body>
    </html>
    """

def template_performance_report(
    player_name: str,
    stats: dict,
    period: str
) -> str:
    win_rate = stats.get("win_rate", 0) * 100
    return f"""
    <html>
    <body style="font-family: Arial; background: #f5f5f5; padding: 20px;">
      <div style="max-width:600px; margin:auto; background:white;
                  border-radius:12px; overflow:hidden;">

        <div style="background: linear-gradient(135deg, #8b5cf6, #3b82f6);
                    padding:30px; text-align:center;">
          <h1 style="color:white; margin:0;">SUMMA Padel</h1>
          <p style="color:rgba(255,255,255,0.9);">
            Rapport de performance — {period}
          </p>
        </div>

        <div style="padding:30px;">
          <h2>Bonjour {player_name} 🎾</h2>
          <p>Voici votre rapport de performance :</p>

          <div style="display:grid; grid-template-columns:1fr 1fr;
                      gap:15px; margin:20px 0;">
            <div style="background:#f0fdf4; border-radius:8px;
                        padding:20px; text-align:center;">
              <p style="font-size:32px; font-weight:bold;
                        color:#16a34a; margin:0;">
                {stats.get('matches_won', 0)}
              </p>
              <p style="color:#6b7280; margin:5px 0 0;">
                Victoires
              </p>
            </div>
            <div style="background:#fef2f2; border-radius:8px;
                        padding:20px; text-align:center;">
              <p style="font-size:32px; font-weight:bold;
                        color:#dc2626; margin:0;">
                {stats.get('matches_lost', 0)}
              </p>
              <p style="color:#6b7280; margin:5px 0 0;">
                Défaites
              </p>
            </div>
            <div style="background:#eff6ff; border-radius:8px;
                        padding:20px; text-align:center;">
              <p style="font-size:32px; font-weight:bold;
                        color:#2563eb; margin:0;">
                {win_rate:.1f}%
              </p>
              <p style="color:#6b7280; margin:5px 0 0;">
                Taux victoire
              </p>
            </div>
            <div style="background:#fdf4ff; border-radius:8px;
                        padding:20px; text-align:center;">
              <p style="font-size:32px; font-weight:bold;
                        color:#7c3aed; margin:0;">
                {stats.get('win_streak', 0)}
              </p>
              <p style="color:#6b7280; margin:5px 0 0;">
                Série victoires
              </p>
            </div>
          </div>

          <p style="color:#6b7280; font-size:14px; text-align:center;">
            📄 Votre rapport détaillé est joint en PDF à cet email.
          </p>
        </div>
      </div>
    </body>
    </html>
    """

# ==============================
# EMAIL CONFIRMATION BOOKING
# ==============================

@router.post("/booking-confirmation/{booking_id}")
async def send_booking_confirmation(
    booking_id: str,
    authorization: str = Header(...)
):
    try:
        from routes.auth import verify_token
        verify_token(authorization)
        db = get_db()

        booking = db.collection("bookings")\
            .document(booking_id).get()
        if not booking.exists:
            raise HTTPException(
                status_code=404, detail="Booking not found"
            )

        booking_data = booking.to_dict()
        user_id = booking_data["user_id"]

        user = db.collection("users").document(user_id).get()
        if not user.exists:
            raise HTTPException(
                status_code=404, detail="User not found"
            )

        user_data = user.to_dict()

        # Récupérer nom du terrain
        court = db.collection("courts")\
            .document(booking_data["court_id"]).get()
        court_name = court.to_dict().get("name", "Terrain") \
            if court.exists else "Terrain"

        html = template_booking_confirmation(
            player_name=user_data["name"],
            court_name=court_name,
            date=booking_data["date"],
            start_time=booking_data["start_time"],
            end_time=booking_data["end_time"],
            total_price=booking_data["total_price"],
            booking_id=booking_id
        )

        sent = send_email(
            user_data["email"],
            "✅ Confirmation de réservation — SUMMA Padel",
            html
        )

        return {
            "success": True,
            "email_sent": sent
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==============================
# EMAIL RESET PASSWORD
# ==============================

@router.post("/reset-password")
async def send_reset_password(email_data: dict):
    try:
        db = get_db()

        users = list(
            db.collection("users")
            .where("email", "==", email_data["email"])
            .limit(1).stream()
        )

        if not users:
            # Sécurité : ne pas révéler si email existe
            return {
                "success": True,
                "message": "Email sent if account exists"
            }

        user_data = users[0].to_dict()

        # Créer token reset
        import jwt, secrets
        reset_token = secrets.token_urlsafe(32)

        # Sauvegarder token dans Firestore
        db.collection("password_resets").add({
            "user_id": user_data["uid"],
            "token": reset_token,
            "email": email_data["email"],
            "created_at": datetime.now(),
            "used": False
        })

        frontend_url = os.getenv(
            "FRONTEND_URL",
            "http://localhost:5173"
        )
        reset_link = \
            f"{frontend_url}/reset-password?token={reset_token}"

        html = template_password_reset(
            player_name=user_data["name"],
            reset_link=reset_link
        )

        sent = send_email(
            email_data["email"],
            "🔑 Réinitialisation mot de passe — SUMMA Padel",
            html
        )

        return {
            "success": True,
            "email_sent": sent
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==============================
# EMAIL RAPPORT PERFORMANCE
# ==============================

@router.post("/performance-report/{user_id}")
async def send_performance_report(
    user_id: str,
    authorization: str = Header(...)
):
    try:
        from routes.auth import verify_token
        from routes.performance import generate_performance_pdf
        verify_token(authorization)
        db = get_db()

        user = db.collection("users").document(user_id).get()
        stats_doc = db.collection("stats").document(user_id).get()

        if not user.exists or not stats_doc.exists:
            raise HTTPException(
                status_code=404,
                detail="User or stats not found"
            )

        user_data = user.to_dict()
        stats = stats_doc.to_dict()

        period = datetime.now().strftime("%B %Y")

        # Générer PDF
        pdf_bytes = generate_performance_pdf(
            user_data, stats, period
        )

        html = template_performance_report(
            user_data["name"], stats, period
        )

        sent = send_email(
            user_data["email"],
            f"📊 Rapport de performance {period} — SUMMA Padel",
            html,
            attachment_bytes=pdf_bytes,
            attachment_name=f"rapport_{period}.pdf"
        )

        return {
            "success": True,
            "email_sent": sent
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))