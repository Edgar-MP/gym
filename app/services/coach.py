from datetime import timedelta

from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.models.all_models import DailyMetric, Goal, SleepSession, WeightMetric, WorkoutSession
from app.schemas.common import CoachTodayResponse
from app.services.time import local_today, start_of_local_day


def build_today_recommendation(db: Session) -> CoachTodayResponse:
    active_goal = db.query(Goal).filter(Goal.is_active.is_(True)).order_by(desc(Goal.created_at)).first()
    today = local_today()
    last_week_start = start_of_local_day(today - timedelta(days=7))

    recent_workouts = (
        db.query(WorkoutSession)
        .filter(WorkoutSession.performed_at >= last_week_start)
        .order_by(desc(WorkoutSession.performed_at))
        .all()
    )
    latest_sleep = db.query(SleepSession).order_by(desc(SleepSession.sleep_start)).first()
    latest_weight = db.query(WeightMetric).order_by(desc(WeightMetric.logged_at)).first()
    today_metric = db.query(DailyMetric).filter(DailyMetric.metric_date == today).first()
    weekly_count = len(recent_workouts)

    rationale: list[str] = []
    if active_goal:
        rationale.append(f"Objetivo activo: {active_goal.title}.")
    else:
        rationale.append("No hay objetivo activo; se usa fuerza/hipertrofia como prioridad por defecto.")

    if latest_sleep and latest_sleep.duration_minutes:
        hours = latest_sleep.duration_minutes / 60
        rationale.append(f"Último sueño registrado: {hours:.1f} h.")
    else:
        rationale.append("No hay sueño reciente suficiente para ajustar fatiga.")

    if latest_weight:
        rationale.append(f"Último peso registrado: {latest_weight.weight_kg:.1f} kg.")

    if today_metric and today_metric.steps is not None:
        rationale.append(f"Pasos de hoy registrados: {today_metric.steps}.")

    focus = _choose_focus(weekly_count, latest_sleep.duration_minutes if latest_sleep else None)
    workout = _suggested_workout(focus)
    recommendation = (
        f"Haz una sesión de {focus}. Mantén 1-2 repeticiones en recámara en los básicos y registra peso, reps y RPE."
    )
    if weekly_count >= 4:
        recommendation = "Prioriza recuperación activa o una sesión ligera técnica; ya llevas bastante volumen esta semana."

    return CoachTodayResponse(
        recommendation=recommendation,
        focus=focus,
        rationale=rationale,
        suggested_workout=workout,
    )


def _choose_focus(weekly_count: int, sleep_minutes: int | None) -> str:
    if sleep_minutes is not None and sleep_minutes < 360:
        return "recuperación activa y movilidad"
    if weekly_count == 0:
        return "torso fuerza"
    if weekly_count == 1:
        return "pierna hipertrofia"
    if weekly_count == 2:
        return "empuje hipertrofia"
    if weekly_count == 3:
        return "tirón hipertrofia"
    return "recuperación activa"


def _suggested_workout(focus: str) -> dict:
    templates = {
        "torso fuerza": [
            ("Press banca", "4x4-6"),
            ("Remo con barra", "4x5-8"),
            ("Press militar", "3x5-8"),
            ("Dominadas o jalón", "3x6-10"),
        ],
        "pierna hipertrofia": [
            ("Sentadilla", "3x6-10"),
            ("Peso muerto rumano", "3x8-10"),
            ("Prensa", "3x10-15"),
            ("Curl femoral", "3x10-15"),
        ],
        "empuje hipertrofia": [
            ("Press inclinado", "3x8-12"),
            ("Press hombro máquina", "3x8-12"),
            ("Aperturas", "2x12-15"),
            ("Tríceps polea", "3x10-15"),
        ],
        "tirón hipertrofia": [
            ("Jalón al pecho", "3x8-12"),
            ("Remo sentado", "3x8-12"),
            ("Face pull", "2x12-20"),
            ("Curl bíceps", "3x10-15"),
        ],
    }
    exercises = templates.get(focus, [("Caminar", "30-45 min"), ("Movilidad", "10-15 min")])
    return {"focus": focus, "exercises": [{"name": name, "target": target} for name, target in exercises]}

