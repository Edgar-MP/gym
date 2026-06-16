from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.all_models import (
    AIProposal,
    AthleteProfile,
    ChatMessage,
    ChatThread,
    DailyMetric,
    Goal,
    Meal,
    SleepSession,
    TrainingPlan,
    WeightMetric,
    WorkoutExercise,
    WorkoutSession,
    WorkoutSet,
)
from app.schemas.common import (
    AIProposalRead,
    AthleteProfileCreate,
    AthleteProfileRead,
    ChatMessageRequest,
    ChatMessageResponse,
    CoachTodayResponse,
    DailyMetricCreate,
    DailyMetricRead,
    GoalCreate,
    GoalRead,
    MealCreate,
    MealRead,
    SleepSessionCreate,
    SleepSessionRead,
    TrainingPlanRead,
    WeightMetricCreate,
    WeightMetricRead,
    WorkoutSessionCreate,
    WorkoutSessionRead,
)
from app.services.ai_provider import get_ai_provider
from app.services.chat_orchestrator import handle_chat_message
from app.services.coach import build_today_recommendation
from app.services.proposals import ProposalError, accept_proposal, create_proposal, create_proposals, reject_proposal
from app.services.time import local_now, local_today

router = APIRouter()


@router.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.environment,
        "llm_provider": settings.llm_provider,
    }


@router.post("/chat/messages", response_model=ChatMessageResponse)
def send_chat_message(request: ChatMessageRequest, db: Session = Depends(get_db)) -> ChatMessageResponse:
    thread = _get_or_create_thread(db, request.thread_id)
    db.add(ChatMessage(thread_id=thread.id, role="user", content=request.content))

    ai_result = handle_chat_message(db, request.content, thread_id=thread.id)
    db.add(
        ChatMessage(
            thread_id=thread.id,
            role="assistant",
            content=ai_result.assistant_message,
            metadata_json={"intent": ai_result.intent, "topic": ai_result.topic},
        )
    )
    db.flush()
    db.commit()

    proposals = create_proposals(db, ai_result.proposals, thread_id=thread.id)
    return ChatMessageResponse(
        thread_id=thread.id,
        assistant_message=ai_result.assistant_message,
        intent=ai_result.intent,
        topic=ai_result.topic,
        proposals=proposals,
    )


@router.post("/meals/photo", response_model=AIProposalRead)
async def upload_meal_photo(
    file: UploadFile = File(...),
    notes: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> AIProposal:
    upload_path = _save_upload(file)
    provider = get_ai_provider()
    _, proposal = provider.propose_from_food_photo(upload_path, notes)
    return create_proposal(db, proposal)


@router.get("/ai/proposals", response_model=list[AIProposalRead])
def list_proposals(status: str = "pending", db: Session = Depends(get_db)) -> list[AIProposal]:
    return db.query(AIProposal).filter(AIProposal.status == status).order_by(desc(AIProposal.created_at)).all()


@router.post("/ai/proposals/{proposal_id}/accept", response_model=AIProposalRead)
def accept_ai_proposal(proposal_id: int, db: Session = Depends(get_db)) -> AIProposal:
    try:
        proposal, _ = accept_proposal(db, proposal_id)
        return proposal
    except ProposalError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/ai/proposals/{proposal_id}/reject", response_model=AIProposalRead)
def reject_ai_proposal(proposal_id: int, db: Session = Depends(get_db)) -> AIProposal:
    try:
        return reject_proposal(db, proposal_id)
    except ProposalError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/coach/today", response_model=CoachTodayResponse)
def coach_today(db: Session = Depends(get_db)) -> CoachTodayResponse:
    return build_today_recommendation(db)


@router.get("/goals", response_model=list[GoalRead])
def list_goals(db: Session = Depends(get_db)) -> list[Goal]:
    return db.query(Goal).order_by(desc(Goal.is_active), desc(Goal.created_at)).all()


@router.get("/athlete-profile", response_model=AthleteProfileRead | None)
def get_athlete_profile(db: Session = Depends(get_db)) -> AthleteProfile | None:
    return db.query(AthleteProfile).filter(AthleteProfile.is_active.is_(True)).order_by(desc(AthleteProfile.created_at)).first()


@router.post("/athlete-profile", response_model=AthleteProfileRead)
def create_athlete_profile(data: AthleteProfileCreate, db: Session = Depends(get_db)) -> AthleteProfile:
    if data.is_active:
        db.query(AthleteProfile).filter(AthleteProfile.is_active.is_(True)).update({"is_active": False})
    profile = AthleteProfile(**data.model_dump())
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@router.post("/goals", response_model=GoalRead)
def create_goal(data: GoalCreate, db: Session = Depends(get_db)) -> Goal:
    if data.is_active:
        db.query(Goal).filter(Goal.is_active.is_(True)).update({"is_active": False})
    goal = Goal(**data.model_dump(), source="manual")
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return goal


@router.get("/meals", response_model=list[MealRead])
def list_meals(limit: int = 50, db: Session = Depends(get_db)) -> list[Meal]:
    return db.query(Meal).order_by(desc(Meal.logged_at)).limit(limit).all()


@router.post("/meals", response_model=MealRead)
def create_meal(data: MealCreate, db: Session = Depends(get_db)) -> Meal:
    meal = Meal(**data.model_dump(exclude={"logged_at"}), logged_at=data.logged_at or local_now())
    db.add(meal)
    db.commit()
    db.refresh(meal)
    return meal


@router.get("/workouts/sessions", response_model=list[WorkoutSessionRead])
def list_workouts(limit: int = 30, db: Session = Depends(get_db)) -> list[WorkoutSession]:
    return db.query(WorkoutSession).order_by(desc(WorkoutSession.performed_at)).limit(limit).all()


@router.get("/training-plans", response_model=list[TrainingPlanRead])
def list_training_plans(limit: int = 20, db: Session = Depends(get_db)) -> list[TrainingPlan]:
    return db.query(TrainingPlan).order_by(desc(TrainingPlan.is_active), desc(TrainingPlan.created_at)).limit(limit).all()


@router.post("/workouts/sessions", response_model=WorkoutSessionRead)
def create_workout(data: WorkoutSessionCreate, db: Session = Depends(get_db)) -> WorkoutSession:
    session = WorkoutSession(
        performed_at=data.performed_at or local_now(),
        title=data.title,
        notes=data.notes,
        perceived_fatigue=data.perceived_fatigue,
        source=data.source,
    )
    for exercise_data in data.exercises:
        exercise = WorkoutExercise(
            name=exercise_data.name,
            muscle_group=exercise_data.muscle_group,
            notes=exercise_data.notes,
            order_index=exercise_data.order_index,
        )
        for set_data in exercise_data.sets:
            exercise.sets.append(WorkoutSet(**set_data.model_dump()))
        session.exercises.append(exercise)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@router.get("/metrics/weight", response_model=list[WeightMetricRead])
def list_weights(limit: int = 100, db: Session = Depends(get_db)) -> list[WeightMetric]:
    return db.query(WeightMetric).order_by(desc(WeightMetric.logged_at)).limit(limit).all()


@router.post("/metrics/weight", response_model=WeightMetricRead)
def create_weight(data: WeightMetricCreate, db: Session = Depends(get_db)) -> WeightMetric:
    record = WeightMetric(logged_at=data.logged_at or local_now(), weight_kg=data.weight_kg, source=data.source)
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/metrics/daily", response_model=list[DailyMetricRead])
def list_daily_metrics(limit: int = 60, db: Session = Depends(get_db)) -> list[DailyMetric]:
    return db.query(DailyMetric).order_by(desc(DailyMetric.metric_date)).limit(limit).all()


@router.post("/metrics/daily", response_model=DailyMetricRead)
def create_daily_metric(data: DailyMetricCreate, db: Session = Depends(get_db)) -> DailyMetric:
    record = DailyMetric(
        metric_date=data.metric_date or local_today(),
        steps=data.steps,
        calories_burned_kcal=data.calories_burned_kcal,
        calories_consumed_kcal=data.calories_consumed_kcal,
        notes=data.notes,
        source=data.source,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/sleep", response_model=list[SleepSessionRead])
def list_sleep(limit: int = 60, db: Session = Depends(get_db)) -> list[SleepSession]:
    return db.query(SleepSession).order_by(desc(SleepSession.sleep_start)).limit(limit).all()


@router.post("/sleep", response_model=SleepSessionRead)
def create_sleep(data: SleepSessionCreate, db: Session = Depends(get_db)) -> SleepSession:
    record = SleepSession(
        sleep_start=data.sleep_start or local_now(),
        sleep_end=data.sleep_end,
        duration_minutes=data.duration_minutes,
        quality_score=data.quality_score,
        notes=data.notes,
        source=data.source,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def _get_or_create_thread(db: Session, thread_id: int | None) -> ChatThread:
    if thread_id:
        thread = db.get(ChatThread, thread_id)
        if thread is None:
            raise HTTPException(status_code=404, detail="Thread not found")
        return thread
    thread = ChatThread(title="Daily coach")
    db.add(thread)
    db.flush()
    return thread


def _save_upload(file: UploadFile) -> Path:
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image uploads are supported")
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "").suffix or ".jpg"
    target = settings.upload_dir / f"{uuid4().hex}{suffix}"
    with target.open("wb") as destination:
        while chunk := file.file.read(1024 * 1024):
            destination.write(chunk)
    return target
