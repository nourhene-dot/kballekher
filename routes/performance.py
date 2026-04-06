from fastapi import APIRouter, HTTPException, Header
from fastapi.responses import Response
from config.firebase import get_db
from datetime import datetime
from typing import Optional
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer,
    Table, TableStyle, HRFlowable
)
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics import renderPDF
import io

router = APIRouter(prefix="/performance", tags=["Performance"])

# ==============================
# HELPER VERIFY TOKEN
# ==============================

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
        raise HTTPException(
            status_code=401,
            detail="Invalid token"
        )

# ==============================
# GÉNÉRER PDF RAPPORT
# ==============================

def generate_performance_pdf(
    user_data: dict,
    stats: dict,
    matches: list,
    period: str
) -> bytes:
    """Générer PDF de rapport de performance avec ReportLab"""

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2*cm,
        leftMargin=2*cm,
        topMargin=2*cm,
        bottomMargin=2*cm
    )

    styles = getSampleStyleSheet()
    elements = []

    # ── COULEURS ──
    orange = colors.HexColor("#f97316")
    teal = colors.HexColor("#14b8a6")
    dark = colors.HexColor("#1f2937")
    light_gray = colors.HexColor("#f3f4f6")
    green = colors.HexColor("#16a34a")
    red = colors.HexColor("#dc2626")

    # ── TITRE ──
    title_style = ParagraphStyle(
        "Title",
        parent=styles["Title"],
        fontSize=24,
        textColor=orange,
        spaceAfter=5
    )
    subtitle_style = ParagraphStyle(
        "Subtitle",
        parent=styles["Normal"],
        fontSize=12,
        textColor=colors.HexColor("#6b7280"),
        spaceAfter=20
    )

    elements.append(
        Paragraph("SUMMA Padel", title_style)
    )
    elements.append(
        Paragraph(
            f"Rapport de performance — {period}",
            subtitle_style
        )
    )
    elements.append(
        HRFlowable(
            width="100%",
            thickness=2,
            color=orange,
            spaceAfter=20
        )
    )

    # ── INFO JOUEUR ──
    player_style = ParagraphStyle(
        "Player",
        parent=styles["Normal"],
        fontSize=14,
        textColor=dark,
        spaceAfter=5
    )
    elements.append(
        Paragraph(
            f"<b>Joueur :</b> {user_data.get('name', 'N/A')}",
            player_style
        )
    )
    elements.append(
        Paragraph(
            f"<b>Niveau :</b> {user_data.get('level', 'N/A')}",
            player_style
        )
    )
    elements.append(
        Paragraph(
            f"<b>Généré le :</b> "
            f"{datetime.now().strftime('%d/%m/%Y à %H:%M')}",
            player_style
        )
    )
    elements.append(Spacer(1, 20))

    # ── STATS RÉSUMÉ ──
    section_style = ParagraphStyle(
        "Section",
        parent=styles["Heading2"],
        fontSize=16,
        textColor=teal,
        spaceAfter=10
    )
    elements.append(
        Paragraph("📊 Statistiques générales", section_style)
    )

    win_rate = stats.get("win_rate", 0) * 100
    stats_data = [
        ["Indicateur", "Valeur"],
        ["Matchs joués",
         str(stats.get("matches_played", 0))],
        ["Victoires",
         str(stats.get("matches_won", 0))],
        ["Défaites",
         str(stats.get("matches_lost", 0))],
        ["Taux de victoire",
         f"{win_rate:.1f}%"],
        ["Série de victoires",
         str(stats.get("win_streak", 0))],
        ["Temps de jeu total",
         f"{stats.get('total_play_time', 0):.1f}h"],
        ["Terrain préféré",
         str(stats.get("favorite_court", "N/A"))]
    ]

    stats_table = Table(
        stats_data,
        colWidths=[9*cm, 8*cm]
    )
    stats_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), orange),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 12),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, light_gray]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e5e7eb")),
        ("ROUNDEDCORNERS", [5]),
        ("ROWHEIGHT", (0, 0), (-1, -1), 30),
        ("FONTSIZE", (0, 1), (-1, -1), 11),
    ]))

    elements.append(stats_table)
    elements.append(Spacer(1, 25))

    # ── GRAPHIQUE VICTOIRES/DÉFAITES ──
    elements.append(
        Paragraph("📈 Évolution des performances", section_style)
    )

    if matches:
        drawing = Drawing(400, 200)
        bc = VerticalBarChart()
        bc.x = 40
        bc.y = 30
        bc.height = 150
        bc.width = 340

        # Grouper par mois
        monthly = {}
        for m in matches[-12:]:
            month = str(m.get("date", ""))[:7]
            if month not in monthly:
                monthly[month] = {"won": 0, "lost": 0}
            if m.get("status") == "completed":
                pass

        won = stats.get("matches_won", 0)
        lost = stats.get("matches_lost", 0)
        bc.data = [[won, lost]]
        bc.categoryAxis.categoryNames = ["Victoires", "Défaites"]
        bc.bars[0].fillColor = green
        drawing.add(bc)
        elements.append(drawing)
        elements.append(Spacer(1, 20))

    # ── HISTORIQUE MATCHS ──
    elements.append(
        Paragraph("🎾 Derniers matchs", section_style)
    )

    if matches:
        match_header = [
            "Date", "Type", "Score", "Résultat", "Durée"
        ]
        match_rows = [match_header]

        for m in matches[:10]:
            score = m.get("score", [])
            score_str = "–"
            if score:
                s = score[0]
                t1 = s.get("team1", [])
                t2 = s.get("team2", [])
                score_str = " ".join(
                    f"{a}-{b}" for a, b in zip(t1, t2)
                )

            result = "–"
            if m.get("winner"):
                result = "✓ Gagné" \
                    if m["winner"] == "team1" else "✗ Perdu"

            match_rows.append([
                str(m.get("date", "–")),
                str(m.get("type", "–")),
                score_str,
                result,
                f"{m.get('duration', 1)}h"
            ])

        match_table = Table(
            match_rows,
            colWidths=[3.5*cm, 3*cm, 4*cm, 3.5*cm, 2*cm]
        )
        match_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), teal),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, light_gray]),
            ("GRID", (0, 0), (-1, -1),
             0.5, colors.HexColor("#e5e7eb")),
            ("ROWHEIGHT", (0, 0), (-1, -1), 25),
        ]))
        elements.append(match_table)

    # ── RECOMMANDATIONS IA ──
    elements.append(Spacer(1, 25))
    elements.append(
        Paragraph("🤖 Recommandations", section_style)
    )

    recommendations = []
    if win_rate < 40:
        recommendations.append(
            "📌 Concentrez-vous sur les exercices de base "
            "(revers, service)"
        )
    elif win_rate < 60:
        recommendations.append(
            "📌 Travaillez votre consistance et "
            "réduisez les fautes directes"
        )
    else:
        recommendations.append(
            "📌 Excellent niveau ! Participez à des "
            "tournois pour progresser"
        )

    if stats.get("win_streak", 0) >= 3:
        recommendations.append(
            "🔥 Belle série en cours ! Maintenez "
            "votre rythme d'entraînement"
        )

    if stats.get("total_play_time", 0) < 10:
        recommendations.append(
            "⏱️ Augmentez votre temps de jeu pour "
            "progresser plus rapidement"
        )

    rec_style = ParagraphStyle(
        "Rec",
        parent=styles["Normal"],
        fontSize=11,
        textColor=dark,
        spaceAfter=8,
        leftIndent=10
    )
    for rec in recommendations:
        elements.append(Paragraph(rec, rec_style))

    # ── FOOTER ──
    elements.append(Spacer(1, 30))
    elements.append(
        HRFlowable(
            width="100%",
            thickness=1,
            color=colors.HexColor("#e5e7eb"),
            spaceAfter=10
        )
    )
    footer_style = ParagraphStyle(
        "Footer",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#9ca3af"),
        alignment=1
    )
    elements.append(
        Paragraph(
            "SUMMA Padel — Rapport généré automatiquement",
            footer_style
        )
    )

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()

# ==============================
# GET PERFORMANCE DATA
# ==============================

@router.get("/{user_id}")
async def get_performance(
    user_id: str,
    authorization: str = Header(...)
):
    """Récupérer les données de performance d'un joueur"""
    try:
        verify_token(authorization)
        db = get_db()

        stats_doc = db.collection("stats")\
            .document(user_id).get()
        if not stats_doc.exists:
            raise HTTPException(
                status_code=404,
                detail="Stats not found"
            )

        stats = stats_doc.to_dict()

        # Récupérer les matchs
        matches_snap = db.collection("matches")\
            .where("players", "array_contains", user_id)\
            .where("status", "==", "completed")\
            .order_by("date", direction="DESCENDING")\
            .limit(20)\
            .stream()

        matches = []
        for m in matches_snap:
            md = m.to_dict()
            md["id"] = m.id
            matches.append(md)

        # Calculer progression mensuelle
        monthly_stats = {}
        for match in matches:
            month = str(match.get("date", ""))[:7]
            if month not in monthly_stats:
                monthly_stats[month] = {
                    "won": 0, "lost": 0, "played": 0
                }
            monthly_stats[month]["played"] += 1
            if match.get("winner") == "team1":
                monthly_stats[month]["won"] += 1
            else:
                monthly_stats[month]["lost"] += 1

        return {
            "success": True,
            "stats": stats,
            "matches": matches,
            "monthly_progression": monthly_stats,
            "performance_score": calculate_performance_score(
                stats
            )
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def calculate_performance_score(stats: dict) -> float:
    """Calculer un score de performance global sur 100"""
    win_rate = stats.get("win_rate", 0)
    matches_played = stats.get("matches_played", 0)
    win_streak = stats.get("win_streak", 0)

    score = (win_rate * 60) + \
            (min(matches_played / 50, 1) * 25) + \
            (min(win_streak / 10, 1) * 15)

    return round(min(score * 100, 100), 1)

# ==============================
# TÉLÉCHARGER PDF
# ==============================

@router.get("/{user_id}/pdf")
async def download_performance_pdf(
    user_id: str,
    authorization: str = Header(...)
):
    """Télécharger le rapport PDF de performance"""
    try:
        verify_token(authorization)
        db = get_db()

        user = db.collection("users").document(user_id).get()
        stats_doc = db.collection("stats")\
            .document(user_id).get()

        if not user.exists or not stats_doc.exists:
            raise HTTPException(
                status_code=404,
                detail="User or stats not found"
            )

        user_data = user.to_dict()
        stats = stats_doc.to_dict()

        # Récupérer matchs
        matches_snap = db.collection("matches")\
            .where("players", "array_contains", user_id)\
            .where("status", "==", "completed")\
            .order_by("date", direction="DESCENDING")\
            .limit(10)\
            .stream()

        matches = [m.to_dict() for m in matches_snap]
        period = datetime.now().strftime("%B %Y")

        pdf_bytes = generate_performance_pdf(
            user_data, stats, matches, period
        )

        filename = \
            f"rapport_performance_" \
            f"{user_data.get('name', 'joueur').replace(' ', '_')}" \
            f"_{period}.pdf"

        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition":
                    f'attachment; filename="{filename}"'
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))