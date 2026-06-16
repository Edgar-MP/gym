import unicodedata

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models.all_models import AthleteProfile, ChatMessage, Goal, WeightMetric
from app.schemas.common import AIProposalCreate
from app.services.ai_provider import ChatAIResult, get_ai_provider
from app.services.coach_engine import CoachEngine, CoachProfile
from app.services.coach import build_today_recommendation


def handle_chat_message(db: Session, content: str, thread_id: int | None = None) -> ChatAIResult:
    normalized = _normalize(content)

    preference_update = _extract_training_preference_update(normalized)
    if preference_update is not None:
        profile = _active_profile(db)
        if profile is not None:
            _update_profile_preferences(profile, preference_update, db)
        wants_plan = _has_any(normalized, ["haz la rutina", "dame la propuesta", "teniendo eso en cuenta", "ajusta", "cambia"])
        if profile is not None and wants_plan:
            db.refresh(profile)
            return _build_training_plan_result(CoachProfile.from_model(profile))
        style = preference_update.get("exercise_style")
        style_text = f" estilo preferido: {style}." if style else ""
        return ChatAIResult(
            assistant_message=(
                f"Guardado en tu perfil de entrenamiento.{style_text} "
                "Si quieres, dime 'haz la rutina teniendo eso en cuenta' y te preparo una propuesta actualizada."
            ),
            proposals=[],
            intent="preference_update",
            topic="training",
        )

    if _is_training_plan_request(normalized):
        recommendation = build_today_recommendation(db)
        exercises = ", ".join(
            f"{item['name']} ({item['target']})" for item in recommendation.suggested_workout.get("exercises", [])
        )
        message = (
            f"Hoy te toca {recommendation.focus}. {recommendation.recommendation} "
            f"Propuesta: {exercises}."
        )
        return ChatAIResult(assistant_message=message, proposals=[], intent="plan_request", topic="training")

    if _is_routine_request(normalized):
        profile = _active_profile(db)
        if profile is None:
            return _ask_for_profile()
        return _build_training_plan_result(CoachProfile.from_model(profile))

    if _is_replan_request(normalized):
        profile = _active_profile(db)
        if profile is not None:
            return _build_training_plan_result(CoachProfile.from_model(profile))

    if thread_id is not None and _last_assistant_asked_for_routine_details(db, thread_id):
        profile_data = _extract_profile_details(normalized)
        if profile_data is not None:
            profile = _create_profile(db, profile_data)
            return _build_training_plan_result(CoachProfile.from_model(profile))
        return _ask_for_profile()

    if _is_protein_question(normalized):
        return ChatAIResult(
            assistant_message=_protein_recommendation_message(db),
            proposals=[],
            intent="question",
            topic="nutrition",
        )

    provider = get_ai_provider()
    return provider.propose_from_chat(content)


def _protein_recommendation_message(db: Session) -> str:
    latest_weight = db.query(WeightMetric).order_by(desc(WeightMetric.logged_at)).first()
    active_goal = db.query(Goal).filter(Goal.is_active.is_(True)).order_by(desc(Goal.created_at)).first()

    if latest_weight is None:
        return (
            "Para fuerza/hipertrofia usa como referencia 1.6-2.2 g de proteína por kg de peso al día. "
            "Si me registras tu peso, te calculo el rango exacto para hoy."
        )

    low_multiplier = 1.8 if active_goal and active_goal.priority == "strength_hypertrophy" else 1.6
    high_multiplier = 2.2
    low = round(latest_weight.weight_kg * low_multiplier)
    high = round(latest_weight.weight_kg * high_multiplier)
    goal_context = " Para tu objetivo de fuerza/hipertrofia, iría hacia la parte alta del rango." if low_multiplier == 1.8 else ""
    return (
        f"Con tu último peso registrado ({latest_weight.weight_kg:.1f} kg), hoy apuntaría a {low}-{high} g "
        f"de proteína.{goal_context} Reparte esa cantidad en 3-5 comidas si te resulta cómodo."
    )


def _is_training_plan_request(normalized: str) -> bool:
    has_training = _has_any(normalized, ["entreno", "entrenamiento", "gym", "rutina"])
    has_today_request = _has_any(
        normalized,
        ["toca hoy", "me toca", "que hago hoy", "entreno hoy", "entreno me toca", "plan para hoy"],
    )
    return has_training and has_today_request


def _is_routine_request(normalized: str) -> bool:
    return _has_any(normalized, ["rutina", "plan semanal", "planning semanal", "programa"]) and not _is_training_plan_request(normalized)


def _is_replan_request(normalized: str) -> bool:
    return _has_any(normalized, ["haz la rutina", "dame la propuesta", "teniendo eso en cuenta", "tenlo en cuenta", "ajusta la rutina"])


def _extract_profile_details(normalized: str) -> dict | None:
    days = _extract_days(normalized)
    goal = _extract_goal(normalized)
    level = _extract_level(normalized)
    equipment = _extract_equipment(normalized)
    injuries = _extract_injuries(normalized)
    if days is None or goal is None or level is None or equipment is None:
        return None
    return {"days_per_week": days, "goal": goal, "level": level, "equipment": equipment, "injuries": injuries}


def _extract_days(normalized: str) -> int | None:
    for day in range(1, 8):
        if f"{day} dias" in normalized or f"{day} dia" in normalized or f"{day}x" in normalized:
            return day
    words = {
        "uno": 1,
        "dos": 2,
        "tres": 3,
        "cuatro": 4,
        "cinco": 5,
        "seis": 6,
        "siete": 7,
    }
    for word, value in words.items():
        if f"{word} dias" in normalized or f"{word} dia" in normalized:
            return value
    return None


def _extract_goal(normalized: str) -> str | None:
    if _has_any(normalized, ["recomponer", "recomposicion", "recomp"]):
        return "recomposición"
    if _has_any(normalized, ["hipertrofia", "musculo", "masa"]):
        return "hipertrofia"
    if _has_any(normalized, ["fuerza"]):
        return "fuerza"
    if _has_any(normalized, ["perder grasa", "definir", "definicion"]):
        return "pérdida de grasa"
    return None


def _extract_level(normalized: str) -> str | None:
    if _has_any(normalized, ["principiante", "novato"]):
        return "principiante"
    if _has_any(normalized, ["intermedio"]):
        return "intermedio"
    if _has_any(normalized, ["avanzado"]):
        return "avanzado"
    return None


def _extract_equipment(normalized: str) -> str | None:
    if _has_any(normalized, ["gimnasio completo", "gym completo", "gimnasio", "gym"]):
        return "gimnasio completo"
    if _has_any(normalized, ["casa", "mancuernas"]):
        return "casa/mancuernas"
    if _has_any(normalized, ["calistenia"]):
        return "calistenia"
    return None


def _extract_injuries(normalized: str) -> str | None:
    if _has_any(normalized, ["sin lesiones", "sin molestias", "ninguna lesion", "ninguna molestia"]):
        return "sin lesiones"
    markers = ["lesion", "molestia", "dolor"]
    if _has_any(normalized, markers):
        return normalized
    return None


def _active_profile(db: Session) -> AthleteProfile | None:
    return db.query(AthleteProfile).filter(AthleteProfile.is_active.is_(True)).order_by(desc(AthleteProfile.created_at)).first()


def _update_profile_preferences(profile: AthleteProfile, updates: dict, db: Session) -> None:
    preferences = dict(profile.preferences or {})
    for key, value in updates.items():
        if key == "notes":
            existing = list(preferences.get("notes") or [])
            preferences["notes"] = existing + [note for note in value if note not in existing]
        elif key.startswith("avoid_"):
            existing = list(preferences.get(key) or [])
            incoming = value if isinstance(value, list) else [value]
            preferences[key] = existing + [item for item in incoming if item not in existing]
        else:
            preferences[key] = value
    profile.preferences = preferences
    db.add(profile)
    db.commit()


def _create_profile(db: Session, profile_data: dict) -> AthleteProfile:
    db.query(AthleteProfile).filter(AthleteProfile.is_active.is_(True)).update({"is_active": False})
    profile = AthleteProfile(
        goal=profile_data["goal"],
        level=profile_data["level"],
        days_per_week=profile_data["days_per_week"],
        equipment=profile_data["equipment"],
        injuries=profile_data["injuries"],
        preferences={},
        is_active=True,
        source="chat",
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def _ask_for_profile() -> ChatAIResult:
    return ChatAIResult(
        assistant_message=(
            "Para hacerte una rutina como entrenador necesito estos datos en una frase: días por semana, objetivo, "
            "nivel, equipamiento y lesiones/molestias. Ejemplo: '6 días, recomposición, intermedio, gimnasio completo, sin lesiones'."
        ),
        proposals=[],
        intent="question",
        topic="training",
    )


def _last_assistant_asked_for_routine_details(db: Session, thread_id: int) -> bool:
    message = (
        db.query(ChatMessage)
        .filter(ChatMessage.thread_id == thread_id, ChatMessage.role == "assistant")
        .order_by(desc(ChatMessage.created_at))
        .first()
    )
    if message is None:
        return False
    normalized = _normalize(message.content)
    return "dias por semana" in normalized and "objetivo" in normalized and "nivel" in normalized and "equipamiento" in normalized


def _extract_training_preference_update(normalized: str) -> dict | None:
    is_preference = _has_any(normalized, ["prefiero", "prioriza", "mejor", "evita", "no quiero", "teniendo eso en cuenta", "ten en cuenta"])
    is_complaint = _has_any(normalized, ["no estas teniendo en cuenta", "no lo estas teniendo en cuenta"])
    if not is_preference and not is_complaint:
        return None

    updates: dict = {"notes": [normalized]}
    if _has_any(normalized, ["maquina", "maquinas", "polea", "poleas"]):
        updates["exercise_style"] = "machines"
    elif _has_any(normalized, ["barra", "peso libre", "libres"]):
        updates["exercise_style"] = "free_weights"
    elif _has_any(normalized, ["calistenia", "peso corporal"]):
        updates["exercise_style"] = "bodyweight"

    avoid_equipment = []
    if _has_any(normalized, ["no mancuernas", "sin mancuernas", "evita mancuernas", "a usar mancuernas"]):
        avoid_equipment.append("dumbbells")
    if _has_any(normalized, ["no barra", "sin barra", "evita barra"]):
        avoid_equipment.append("barbell")
    if avoid_equipment:
        updates["avoid_equipment"] = avoid_equipment

    return updates if len(updates) > 1 else None


def _build_training_plan_result(profile: CoachProfile) -> ChatAIResult:
    plan_data = CoachEngine().build_training_plan(profile)
    title = f"Rutina {profile.days_per_week} días - {profile.goal.capitalize()}"
    proposal = AIProposalCreate(
        kind="coach_plan",
        title=title,
        payload={
            "title": title,
            "goal": profile.goal,
            "days_per_week": profile.days_per_week,
            "plan_data": plan_data,
            "source": "chat",
            "is_active": True,
        },
        raw_response={"provider": "orchestrator", "plan_data": plan_data},
    )
    return ChatAIResult(
        assistant_message=_format_training_plan_message(plan_data),
        proposals=[proposal],
        intent="plan_request",
        topic="training",
    )


def _format_training_plan_message(plan_data: dict) -> str:
    lines = [
        f"Te propongo una rutina de {plan_data['days_per_week']} días para {plan_data['goal']} "
        f"({plan_data['level']}, {plan_data['equipment']}, split {plan_data['split']}):"
    ]
    for day in plan_data["days"]:
        exercises = "; ".join(f"{item['name']} {item['target']}" for item in day["exercises"])
        lines.append(f"{day['name']}: {exercises}.")
    lines.append("La dejo como propuesta para que la revises y la aceptes si te encaja.")
    return "\n".join(lines)


def _is_protein_question(normalized: str) -> bool:
    has_protein = _has_any(normalized, ["prote", "protes", "proteina", "protein"])
    has_question = "?" in normalized or _has_any(normalized, ["cuanta", "cuanto", "deberia", "necesito", "comer hoy"])
    return has_protein and has_question


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


def _has_any(text: str, needles: list[str]) -> bool:
    return any(needle in text for needle in needles)
