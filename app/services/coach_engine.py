from dataclasses import dataclass

from app.models.all_models import AthleteProfile


@dataclass(frozen=True)
class CoachProfile:
    goal: str
    level: str
    days_per_week: int
    equipment: str
    injuries: str | None = None
    preferences: dict | None = None

    @classmethod
    def from_model(cls, profile: AthleteProfile) -> "CoachProfile":
        return cls(
            goal=profile.goal,
            level=profile.level,
            days_per_week=profile.days_per_week,
            equipment=profile.equipment,
            injuries=profile.injuries,
            preferences=profile.preferences,
        )


class CoachEngine:
    def build_training_plan(self, profile: CoachProfile) -> dict:
        split = self._choose_split(profile)
        weekly_targets = self._weekly_targets(profile)
        progression = self._progression(profile)
        days = self._days_for_split(profile, split)
        return {
            "goal": profile.goal,
            "level": profile.level,
            "days_per_week": profile.days_per_week,
            "equipment": profile.equipment,
            "injuries": profile.injuries,
            "split": split,
            "weekly_targets": weekly_targets,
            "progression": progression,
            "notes": self._notes(profile),
            "days": days,
        }

    def _choose_split(self, profile: CoachProfile) -> str:
        if profile.days_per_week <= 3:
            return "full_body"
        if profile.days_per_week == 4:
            return "upper_lower"
        return "push_pull_legs"

    def _weekly_targets(self, profile: CoachProfile) -> dict:
        level = profile.level.lower()
        if "princip" in level:
            base = {"chest": 8, "back": 10, "quads": 8, "hamstrings": 6, "delts": 6, "arms": 4}
        elif "avanz" in level:
            base = {"chest": 14, "back": 18, "quads": 14, "hamstrings": 10, "delts": 12, "arms": 8}
        else:
            base = {"chest": 12, "back": 16, "quads": 12, "hamstrings": 8, "delts": 10, "arms": 6}
        if "recomp" in profile.goal.lower() or "recompos" in profile.goal.lower():
            base["steps_daily"] = 8000
            base["protein_g_per_kg"] = "1.8-2.2"
        return base

    def _progression(self, profile: CoachProfile) -> dict:
        increment = 1.25 if "princip" in profile.level.lower() else 2.5
        return {
            "method": "double_progression",
            "rule": "Cuando completes el rango alto de reps en todas las series con 1-2 RIR, sube carga.",
            "load_increment_kg": increment,
            "deload": "Reduce 30-40% el volumen si acumulas 2 semanas de bajada de rendimiento o fatiga alta.",
        }

    def _days_for_split(self, profile: CoachProfile, split: str) -> list[dict]:
        if split == "full_body":
            days = [
                ("Día 1 - Full body A", [("Sentadilla", "3x5-8"), ("Press banca", "3x5-8"), ("Remo", "3x8-10"), ("Curl femoral", "2x10-12")]),
                ("Día 2 - Full body B", [("Peso muerto rumano", "3x6-8"), ("Press militar", "3x6-8"), ("Jalón", "3x8-12"), ("Prensa", "2x10-12")]),
                ("Día 3 - Full body C", [("Prensa", "3x8-12"), ("Press inclinado", "3x8-10"), ("Remo sentado", "3x8-12"), ("Elevaciones laterales", "2x12-20")]),
            ][: profile.days_per_week]
        elif split == "upper_lower":
            days = [
                ("Día 1 - Upper fuerza", [("Press banca", "4x4-6"), ("Remo con barra", "4x5-8"), ("Press militar", "3x5-8"), ("Dominadas o jalón", "3x6-10")]),
                ("Día 2 - Lower fuerza", [("Sentadilla", "4x4-6"), ("Peso muerto rumano", "3x6-8"), ("Prensa", "3x8-12"), ("Gemelos", "3x10-15")]),
                ("Día 3 - Upper hipertrofia", [("Press inclinado", "3x8-12"), ("Remo sentado", "3x8-12"), ("Aperturas", "2x12-15"), ("Curl bíceps", "3x10-15")]),
                ("Día 4 - Lower hipertrofia", [("Hack squat o prensa", "3x10-15"), ("Curl femoral", "3x10-15"), ("Extensión cuádriceps", "3x12-15"), ("Core", "3x10-15")]),
            ]
        else:
            days = [
                ("Día 1 - Push fuerza", [("Press banca", "4x4-6"), ("Press militar", "3x5-8"), ("Press inclinado mancuernas", "3x8-10"), ("Tríceps polea", "3x10-15")]),
                ("Día 2 - Pull fuerza", [("Dominadas o jalón lastrado", "4x5-8"), ("Remo con barra", "4x5-8"), ("Remo pecho apoyado", "3x8-10"), ("Curl bíceps", "3x10-15")]),
                ("Día 3 - Pierna fuerza", [("Sentadilla", "4x4-6"), ("Peso muerto rumano", "3x6-8"), ("Prensa", "3x8-10"), ("Gemelos", "3x10-15")]),
                ("Día 4 - Push hipertrofia", [("Press inclinado", "3x8-12"), ("Press hombro máquina", "3x8-12"), ("Aperturas", "3x12-15"), ("Elevaciones laterales", "3x12-20")]),
                ("Día 5 - Pull hipertrofia", [("Jalón al pecho", "3x8-12"), ("Remo sentado", "3x8-12"), ("Face pull", "3x12-20"), ("Curl inclinado", "3x10-15")]),
                ("Día 6 - Pierna hipertrofia", [("Hack squat o prensa", "3x8-12"), ("Curl femoral", "3x10-15"), ("Extensión cuádriceps", "3x12-15"), ("Abdominales", "3x10-15")]),
            ][: profile.days_per_week]

        plan_days = [
            {"name": name, "exercises": [{"name": exercise, "target": target} for exercise, target in exercises]}
            for name, exercises in days
        ]
        if _exercise_style(profile) == "machines":
            return _machine_bias_days(plan_days)
        return plan_days

    def _notes(self, profile: CoachProfile) -> list[str]:
        notes = [
            "Mantén 1-2 RIR en la mayoría de series.",
            "Registra peso, reps y RPE en cada ejercicio principal.",
            "Ajusta cargas con progresión doble, no por sensaciones de un solo día.",
        ]
        if profile.injuries and not _means_no_injuries(profile.injuries):
            notes.append(f"Respeta esta limitación declarada: {profile.injuries}. Sustituye ejercicios que molesten.")
        if "recomp" in profile.goal.lower() or "recompos" in profile.goal.lower():
            notes.append("Para recomposición: proteína alta, pasos consistentes y déficit/superávit muy moderado.")
        style = _exercise_style(profile)
        if style == "machines":
            notes.append("Preferencia guardada: priorizar máquinas y poleas frente a mancuernas o barra cuando haya alternativa.")
        elif style == "free_weights":
            notes.append("Preferencia guardada: priorizar barra/peso libre cuando sea razonable.")
        elif style == "bodyweight":
            notes.append("Preferencia guardada: priorizar ejercicios de peso corporal cuando sea razonable.")
        avoid_equipment = (profile.preferences or {}).get("avoid_equipment") or []
        if avoid_equipment:
            readable = ", ".join(_equipment_label(item) for item in avoid_equipment)
            notes.append(f"Evitar material cuando sea posible: {readable}.")
        return notes


def _means_no_injuries(value: str) -> bool:
    lowered = value.lower()
    return "sin lesion" in lowered or "sin lesiones" in lowered or "sin molest" in lowered or "ning" in lowered


def _exercise_style(profile: CoachProfile) -> str | None:
    preferences = profile.preferences or {}
    return preferences.get("exercise_style")


def _machine_bias_days(days: list[dict]) -> list[dict]:
    substitutions = {
        "Press banca": "Press pecho en máquina",
        "Press militar": "Press hombro en máquina",
        "Press inclinado mancuernas": "Press inclinado en máquina",
        "Press inclinado": "Press inclinado en máquina",
        "Dominadas o jalón lastrado": "Jalón al pecho en máquina",
        "Dominadas o jalón": "Jalón al pecho en máquina",
        "Dominadas": "Jalón al pecho en máquina",
        "Remo con barra": "Remo en máquina",
        "Remo pecho apoyado": "Remo pecho apoyado en máquina",
        "Remo sentado": "Remo sentado en máquina",
        "Sentadilla": "Hack squat o sentadilla en multipower",
        "Peso muerto rumano": "Curl femoral tumbado + hiperextensiones",
        "Press hombro máquina": "Press hombro en máquina",
        "Aperturas": "Pec deck",
        "Curl bíceps": "Curl bíceps en máquina o polea",
        "Curl inclinado": "Curl bíceps en polea",
        "Elevaciones laterales": "Elevaciones laterales en máquina o polea",
    }
    biased_days: list[dict] = []
    for day in days:
        biased_days.append(
            {
                **day,
                "exercises": [
                    {**exercise, "name": substitutions.get(exercise["name"], exercise["name"])}
                    for exercise in day["exercises"]
                ],
            }
        )
    return biased_days


def _equipment_label(value: str) -> str:
    labels = {"dumbbells": "mancuernas", "barbell": "barra"}
    return labels.get(value, value)
