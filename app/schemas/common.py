from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class GoalCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str | None = None
    target_weight_kg: float | None = None
    training_days_per_week: int | None = Field(default=None, ge=1, le=7)
    priority: str = "strength_hypertrophy"
    constraints: dict[str, Any] | None = None
    is_active: bool = True


class GoalRead(GoalCreate, ORMModel):
    id: int
    source: str
    created_at: datetime
    updated_at: datetime


class AthleteProfileCreate(BaseModel):
    goal: str = Field(min_length=1, max_length=120)
    level: str = Field(min_length=1, max_length=80)
    days_per_week: int = Field(ge=1, le=7)
    equipment: str = Field(min_length=1, max_length=160)
    injuries: str | None = None
    preferences: dict[str, Any] | None = None
    is_active: bool = True
    source: str = "chat"


class AthleteProfileRead(AthleteProfileCreate, ORMModel):
    id: int
    created_at: datetime
    updated_at: datetime


class MealCreate(BaseModel):
    logged_at: datetime | None = None
    description: str = Field(min_length=1)
    image_path: str | None = None
    calories_kcal: float | None = Field(default=None, ge=0)
    protein_g: float | None = Field(default=None, ge=0)
    carbs_g: float | None = Field(default=None, ge=0)
    fat_g: float | None = Field(default=None, ge=0)
    confidence: float | None = Field(default=None, ge=0, le=1)
    label_data: dict[str, Any] | None = None
    source: str = "manual"


class MealRead(MealCreate, ORMModel):
    id: int
    logged_at: datetime
    created_at: datetime
    updated_at: datetime


class WorkoutSetInput(BaseModel):
    set_index: int = Field(ge=1)
    reps: int | None = Field(default=None, ge=0)
    weight_kg: float | None = Field(default=None, ge=0)
    rpe: float | None = Field(default=None, ge=0, le=10)
    notes: str | None = None


class WorkoutSetRead(WorkoutSetInput, ORMModel):
    id: int
    created_at: datetime
    updated_at: datetime


class WorkoutExerciseInput(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    muscle_group: str | None = None
    notes: str | None = None
    order_index: int = 0
    sets: list[WorkoutSetInput] = Field(default_factory=list)


class WorkoutExerciseRead(ORMModel):
    id: int
    name: str
    muscle_group: str | None
    notes: str | None
    order_index: int
    sets: list[WorkoutSetRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class WorkoutSessionCreate(BaseModel):
    performed_at: datetime | None = None
    title: str = Field(min_length=1, max_length=180)
    notes: str | None = None
    perceived_fatigue: float | None = Field(default=None, ge=0, le=10)
    source: str = "manual"
    exercises: list[WorkoutExerciseInput] = Field(default_factory=list)


class WorkoutSessionRead(ORMModel):
    id: int
    performed_at: datetime
    title: str
    notes: str | None
    perceived_fatigue: float | None
    source: str
    exercises: list[WorkoutExerciseRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class TrainingPlanCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    goal: str = Field(min_length=1, max_length=120)
    days_per_week: int = Field(ge=1, le=7)
    plan_data: dict[str, Any]
    source: str = "chat"
    is_active: bool = True


class TrainingPlanRead(TrainingPlanCreate, ORMModel):
    id: int
    created_at: datetime
    updated_at: datetime


class WeightMetricCreate(BaseModel):
    logged_at: datetime | None = None
    weight_kg: float = Field(gt=0)
    source: str = "manual"


class WeightMetricRead(WeightMetricCreate, ORMModel):
    id: int
    logged_at: datetime
    created_at: datetime
    updated_at: datetime


class DailyMetricCreate(BaseModel):
    metric_date: date | None = None
    steps: int | None = Field(default=None, ge=0)
    calories_burned_kcal: float | None = Field(default=None, ge=0)
    calories_consumed_kcal: float | None = Field(default=None, ge=0)
    notes: str | None = None
    source: str = "manual"


class DailyMetricRead(DailyMetricCreate, ORMModel):
    id: int
    metric_date: date
    created_at: datetime
    updated_at: datetime


class SleepSessionCreate(BaseModel):
    sleep_start: datetime | None = None
    sleep_end: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=0)
    quality_score: float | None = Field(default=None, ge=0, le=100)
    notes: str | None = None
    source: str = "manual"


class SleepSessionRead(SleepSessionCreate, ORMModel):
    id: int
    sleep_start: datetime
    created_at: datetime
    updated_at: datetime


ProposalKind = Literal[
    "meal",
    "workout_session",
    "weight_metric",
    "daily_metric",
    "sleep_session",
    "goal",
    "coach_plan",
]


class AIProposalCreate(BaseModel):
    kind: ProposalKind
    title: str
    payload: dict[str, Any]
    raw_response: dict[str, Any] | None = None
    requires_confirmation: bool = True


class AIProposalRead(AIProposalCreate, ORMModel):
    id: int
    thread_id: int | None
    status: str
    accepted_at: datetime | None
    rejected_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ChatMessageRequest(BaseModel):
    content: str = Field(min_length=1)
    thread_id: int | None = None


class ChatMessageResponse(BaseModel):
    thread_id: int
    assistant_message: str
    intent: str
    topic: str
    proposals: list[AIProposalRead]


class CoachTodayResponse(BaseModel):
    recommendation: str
    focus: str
    rationale: list[str]
    suggested_workout: dict[str, Any]
