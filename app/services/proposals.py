from datetime import date, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.models.all_models import (
    AIProposal,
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
    AIProposalCreate,
    DailyMetricCreate,
    GoalCreate,
    MealCreate,
    SleepSessionCreate,
    TrainingPlanCreate,
    WeightMetricCreate,
    WorkoutSessionCreate,
)
from app.services.time import local_now, local_today


class ProposalError(ValueError):
    pass


def create_proposal(db: Session, proposal: AIProposalCreate, thread_id: int | None = None) -> AIProposal:
    record = AIProposal(thread_id=thread_id, **proposal.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def create_proposals(db: Session, proposals: list[AIProposalCreate], thread_id: int | None = None) -> list[AIProposal]:
    records = [AIProposal(thread_id=thread_id, **proposal.model_dump()) for proposal in proposals]
    db.add_all(records)
    db.commit()
    for record in records:
        db.refresh(record)
    return records


def accept_proposal(db: Session, proposal_id: int) -> tuple[AIProposal, Any]:
    proposal = db.get(AIProposal, proposal_id)
    if proposal is None:
        raise ProposalError("Proposal not found")
    if proposal.status != "pending":
        raise ProposalError(f"Proposal is already {proposal.status}")

    target = _persist_payload(db, proposal.kind, proposal.payload)
    proposal.status = "accepted"
    proposal.accepted_at = utc_now()
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal, target


def reject_proposal(db: Session, proposal_id: int) -> AIProposal:
    proposal = db.get(AIProposal, proposal_id)
    if proposal is None:
        raise ProposalError("Proposal not found")
    if proposal.status != "pending":
        raise ProposalError(f"Proposal is already {proposal.status}")
    proposal.status = "rejected"
    proposal.rejected_at = utc_now()
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal


def _persist_payload(db: Session, kind: str, payload: dict[str, Any]) -> Any:
    if kind == "meal":
        data = MealCreate(**payload)
        record = Meal(
            logged_at=data.logged_at or local_now(),
            description=data.description,
            image_path=data.image_path,
            calories_kcal=data.calories_kcal,
            protein_g=data.protein_g,
            carbs_g=data.carbs_g,
            fat_g=data.fat_g,
            confidence=data.confidence,
            label_data=data.label_data,
            source=data.source,
        )
    elif kind == "weight_metric":
        data = WeightMetricCreate(**payload)
        record = WeightMetric(logged_at=data.logged_at or local_now(), weight_kg=data.weight_kg, source=data.source)
    elif kind == "daily_metric":
        data = DailyMetricCreate(**payload)
        record = DailyMetric(
            metric_date=data.metric_date or local_today(),
            steps=data.steps,
            calories_burned_kcal=data.calories_burned_kcal,
            calories_consumed_kcal=data.calories_consumed_kcal,
            notes=data.notes,
            source=data.source,
        )
    elif kind == "sleep_session":
        data = SleepSessionCreate(**payload)
        record = SleepSession(
            sleep_start=data.sleep_start or local_now(),
            sleep_end=data.sleep_end,
            duration_minutes=data.duration_minutes,
            quality_score=data.quality_score,
            notes=data.notes,
            source=data.source,
        )
    elif kind == "goal":
        data = GoalCreate(**payload)
        if data.is_active:
            db.query(Goal).filter(Goal.is_active.is_(True)).update({"is_active": False})
        record = Goal(
            title=data.title,
            description=data.description,
            target_weight_kg=data.target_weight_kg,
            training_days_per_week=data.training_days_per_week,
            priority=data.priority,
            constraints=data.constraints,
            is_active=data.is_active,
            source=payload.get("source", "chat"),
        )
    elif kind == "workout_session":
        data = WorkoutSessionCreate(**payload)
        record = _build_workout_session(data)
    elif kind == "coach_plan":
        data = TrainingPlanCreate(**payload)
        if data.is_active:
            db.query(TrainingPlan).filter(TrainingPlan.is_active.is_(True)).update({"is_active": False})
        record = TrainingPlan(
            title=data.title,
            goal=data.goal,
            days_per_week=data.days_per_week,
            plan_data=data.plan_data,
            source=data.source,
            is_active=data.is_active,
        )
    else:
        raise ProposalError(f"Unsupported proposal kind: {kind}")

    db.add(record)
    db.flush()
    return record


def _build_workout_session(data: WorkoutSessionCreate) -> WorkoutSession:
    session = WorkoutSession(
        performed_at=data.performed_at or local_now(),
        title=data.title,
        notes=data.notes,
        perceived_fatigue=data.perceived_fatigue,
        source=data.source,
    )
    for exercise_input in data.exercises:
        exercise = WorkoutExercise(
            name=exercise_input.name,
            muscle_group=exercise_input.muscle_group,
            notes=exercise_input.notes,
            order_index=exercise_input.order_index,
        )
        for set_input in exercise_input.sets:
            exercise.sets.append(
                WorkoutSet(
                    set_index=set_input.set_index,
                    reps=set_input.reps,
                    weight_kg=set_input.weight_kg,
                    rpe=set_input.rpe,
                    notes=set_input.notes,
                )
            )
        session.exercises.append(exercise)
    return session


def parse_date(value: str) -> date:
    return date.fromisoformat(value)


def parse_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value)
