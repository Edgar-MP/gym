import json
import re
import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings
from app.schemas.common import AIProposalCreate
from app.services.time import local_now, local_today


@dataclass(frozen=True)
class ChatAIResult:
    assistant_message: str
    proposals: list[AIProposalCreate]
    intent: str
    topic: str


class AIProvider(ABC):
    @abstractmethod
    def propose_from_chat(self, content: str) -> ChatAIResult:
        raise NotImplementedError

    @abstractmethod
    def propose_from_food_photo(self, image_path: Path, notes: str | None) -> tuple[str, AIProposalCreate]:
        raise NotImplementedError


def _first_number(text: str) -> float | None:
    match = re.search(r"(\d+(?:[.,]\d+)?)", text)
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


def _macro(text: str, names: list[str]) -> float | None:
    pattern = rf"(\d+(?:[.,]\d+)?)\s*(?:g|gr|gramos)?\s*(?:de\s+)?({'|'.join(names)})"
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


class MockAIProvider(AIProvider):
    def propose_from_chat(self, content: str) -> ChatAIResult:
        text = content.strip()
        lowered = _normalize(text)
        now = local_now()
        proposals: list[AIProposalCreate] = []
        topic = _detect_topic(lowered)
        intent = _detect_intent(lowered)

        if intent in {"question", "smalltalk", "plan_request"}:
            return ChatAIResult(
                assistant_message=_answer_without_proposal(text, lowered, intent, topic),
                proposals=[],
                intent=intent,
                topic=topic,
            )

        if topic == "training":
            proposals.append(
                AIProposalCreate(
                    kind="workout_session",
                    title="Registrar entreno",
                    payload={
                        "performed_at": now.isoformat(),
                        "title": "Entreno registrado desde chat",
                        "notes": text,
                        "source": "chat",
                        "exercises": [],
                    },
                    raw_response={"provider": "mock", "input": text},
                )
            )
        elif "peso" in lowered or "peso:" in lowered or "kg" in lowered:
            weight = _first_number(text)
            if weight:
                proposals.append(
                    AIProposalCreate(
                        kind="weight_metric",
                        title=f"Registrar peso: {weight} kg",
                        payload={"logged_at": now.isoformat(), "weight_kg": weight, "source": "chat"},
                        raw_response={"provider": "mock", "input": text},
                    )
                )
        elif "pasos" in lowered or "steps" in lowered:
            steps = _first_number(text)
            proposals.append(
                AIProposalCreate(
                    kind="daily_metric",
                    title="Registrar pasos diarios",
                    payload={
                        "metric_date": local_today().isoformat(),
                        "steps": int(steps or 0),
                        "notes": text,
                        "source": "chat",
                    },
                    raw_response={"provider": "mock", "input": text},
                )
            )
        elif "dormi" in lowered or "sueño" in lowered or "dormido" in lowered:
            hours = _first_number(text)
            duration = int(hours * 60) if hours else None
            proposals.append(
                AIProposalCreate(
                    kind="sleep_session",
                    title="Registrar sueño",
                    payload={
                        "sleep_start": now.isoformat(),
                        "duration_minutes": duration,
                        "notes": text,
                        "source": "chat",
                    },
                    raw_response={"provider": "mock", "input": text},
                )
            )
        elif "objetivo" in lowered or "meta" in lowered:
            proposals.append(
                AIProposalCreate(
                    kind="goal",
                    title="Actualizar objetivo",
                    payload={
                        "title": "Objetivo propuesto desde chat",
                        "description": text,
                        "priority": "strength_hypertrophy",
                        "is_active": True,
                        "source": "chat",
                    },
                    raw_response={"provider": "mock", "input": text},
                )
            )
        elif _looks_like_meal_log(lowered):
            kcal = _first_number(text) if "kcal" in lowered or "calor" in lowered else None
            proposals.append(
                AIProposalCreate(
                    kind="meal",
                    title="Registrar comida",
                    payload={
                        "logged_at": now.isoformat(),
                        "description": text,
                        "calories_kcal": kcal,
                        "protein_g": _macro(text, ["proteina", "proteinas", "protein"]),
                        "carbs_g": _macro(text, ["carbohidratos", "carbs", "hidratos"]),
                        "fat_g": _macro(text, ["grasas", "grasa", "fat"]),
                        "confidence": 0.45 if kcal else 0.25,
                        "label_data": {"raw_text": text},
                        "source": "chat",
                    },
                    raw_response={"provider": "mock", "input": text},
                )
            )
        else:
            return ChatAIResult(
                assistant_message=(
                    "Te entiendo, pero no veo claro si quieres registrar algo o solo comentarlo. "
                    "Puedes preguntarme sobre entreno/comida, o decirme 'registra...' para preparar una propuesta."
                ),
                proposals=[],
                intent="unclear",
                topic=topic,
            )

        assistant = "He preparado una propuesta para revisar antes de guardarla."
        result_intent = "goal_change" if proposals and proposals[0].kind == "goal" else "log"
        return ChatAIResult(assistant_message=assistant, proposals=proposals, intent=result_intent, topic=topic)

    def propose_from_food_photo(self, image_path: Path, notes: str | None) -> tuple[str, AIProposalCreate]:
        description = notes or "Comida estimada desde foto"
        proposal = AIProposalCreate(
            kind="meal",
            title="Estimar comida desde foto",
            payload={
                "logged_at": local_now().isoformat(),
                "description": description,
                "image_path": str(image_path),
                "calories_kcal": None,
                "protein_g": _macro(description, ["proteina", "proteinas", "protein"]),
                "carbs_g": _macro(description, ["carbohidratos", "carbs", "hidratos"]),
                "fat_g": _macro(description, ["grasas", "grasa", "fat"]),
                "confidence": 0.2,
                "label_data": {"notes": notes, "vision_provider": "mock"},
                "source": "photo_ai",
            },
            raw_response={"provider": "mock", "image_path": str(image_path), "notes": notes},
        )
        return "He guardado la foto como propuesta pendiente. El proveedor mock no estima kcal reales.", proposal


class OpenAICompatibleProvider(AIProvider):
    def __init__(self) -> None:
        if not settings.llm_base_url or not settings.llm_model:
            raise ValueError("LLM_BASE_URL and LLM_MODEL are required for openai-compatible provider")
        self.base_url = settings.llm_base_url.rstrip("/")
        self.api_key = settings.llm_api_key or ""

    def propose_from_chat(self, content: str) -> ChatAIResult:
        system = (
            "Eres un entrenador y nutricionista asistente. Devuelve JSON estricto con keys "
            "assistant_message, intent, topic y proposals. "
            "intent debe ser uno de: question, log, plan_request, goal_change, smalltalk, unclear. "
            "topic debe ser uno de: training, nutrition, sleep, activity, body, goal, general. "
            "proposals es una lista de objetos con kind, title y payload. "
            "Kinds permitidos: meal, workout_session, weight_metric, daily_metric, sleep_session, goal, coach_plan. "
            "Entiende español informal: prote/protes=proteína, que/cuanta/como pueden venir sin tilde. "
            "Si el usuario solo pregunta, conversa o pide consejo, responde y deja proposals vacío. "
            "Solo crea proposals cuando el usuario quiera registrar o cambiar algo. No guardes nada."
        )
        data = self._chat(settings.llm_model or "", system, content)
        return self._parse_response(data, content)

    def propose_from_food_photo(self, image_path: Path, notes: str | None) -> tuple[str, AIProposalCreate]:
        if not settings.vision_model:
            return MockAIProvider().propose_from_food_photo(image_path, notes)
        system = (
            "Estima una comida a partir de una foto y notas. Devuelve JSON estricto con assistant_message "
            "y una proposal kind=meal. Incluye kcal y macros solo si tienes confianza razonable."
        )
        user = f"Imagen local disponible en {image_path}. Notas del usuario: {notes or ''}"
        data = self._chat(settings.vision_model, system, user)
        result = self._parse_response(data, user)
        if not result.proposals:
            return MockAIProvider().propose_from_food_photo(image_path, notes)
        proposal = result.proposals[0]
        proposal.payload.setdefault("image_path", str(image_path))
        proposal.payload.setdefault("source", "photo_ai")
        return data.get("assistant_message", "He preparado una propuesta desde la foto."), proposal

    def _chat(self, model: str, system: str, user: str) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        with httpx.Client(timeout=settings.request_timeout_seconds) as client:
            response = client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "response_format": {"type": "json_object"},
                },
            )
            response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return json.loads(content)

    def _parse_response(self, data: dict[str, Any], original: str) -> ChatAIResult:
        proposals = [
            AIProposalCreate(
                kind=item["kind"],
                title=item.get("title") or item["kind"],
                payload=_normalize_model_payload(item["kind"], item.get("payload") or {}),
                raw_response={"provider": "openai-compatible", "input": original, "data": data},
            )
            for item in data.get("proposals", [])
        ]
        return ChatAIResult(
            assistant_message=data.get("assistant_message", "Te leo. ¿Quieres que registre algo o prefieres consejo?"),
            proposals=proposals,
            intent=data.get("intent") or ("log" if proposals else "question"),
            topic=data.get("topic") or "general",
        )


def get_ai_provider() -> AIProvider:
    if settings.llm_provider == "openai-compatible":
        return OpenAICompatibleProvider()
    return MockAIProvider()


def _detect_topic(lowered: str) -> str:
    if _has_any(lowered, ["entreno", "entrenamiento", "gym", "rutina", "serie", "reps", "press", "sentadilla"]):
        return "training"
    if _has_any(lowered, ["comida", "comido", "cenado", "desayuno", "kcal", "calor", "proteina", "prote", "protes", "macro"]):
        return "nutrition"
    if _has_any(lowered, ["sueno", "dormi", "dormido", "cama"]):
        return "sleep"
    if _has_any(lowered, ["pasos", "steps", "cardio", "andar", "caminar"]):
        return "activity"
    if _has_any(lowered, ["peso", "kg", "grasa", "cintura"]):
        return "body"
    if _has_any(lowered, ["objetivo", "meta"]):
        return "goal"
    return "general"


def _detect_intent(lowered: str) -> str:
    if _has_any(lowered, ["hola", "buenas", "que tal"]) and len(lowered.split()) <= 4:
        return "smalltalk"
    if _has_any(lowered, ["objetivo", "meta"]) and _has_any(lowered, ["cambia", "cambiar", "quiero", "pon", "actualiza"]):
        return "goal_change"
    if _has_any(lowered, ["que hago hoy", "entreno de hoy", "toca hoy", "me toca", "plan para hoy"]):
        return "plan_request"
    if "?" in lowered or _has_any(lowered, ["que ", "cuanta", "cuanto", "como ", "deberia", "puedo"]):
        return "question"
    if _has_any(lowered, ["registra", "apunta", "guarda", "he comido", "he cenado", "he desayunado", "he hecho", "entrené", "entrene", "hoy peso", "dormí", "dormi"]):
        return "log"
    if _looks_like_meal_log(lowered) or _has_any(lowered, ["pasos", "kg", "kcal"]):
        return "log"
    return "unclear"


def _answer_without_proposal(text: str, lowered: str, intent: str, topic: str) -> str:
    if intent == "smalltalk":
        return "Aquí estoy. Puedes preguntarme sobre entreno, comida, sueño, pasos o peso; si quieres registrar algo, lo prepararé como propuesta."
    if intent == "plan_request":
        return (
            "Para hoy priorizaría una sesión de fuerza/hipertrofia ajustada a tu recuperación. "
            "Si no entrenaste ayer fuerte: torso fuerza con press banca, remo, press militar y jalón. "
            "Si vienes cargado: técnica ligera, movilidad y pasos. Usa el botón 'Entreno de hoy' para una recomendación con tus registros."
        )
    if topic == "training":
        return (
            "Sobre entreno: dime si buscas registrar una sesión, planificar la de hoy o resolver una duda concreta. "
            "Como regla base, progresa cuando completes el rango de reps con 1-2 RIR y evita subir peso si el RPE se dispara."
        )
    if topic == "nutrition":
        return (
            "Sobre comida: puedo ayudarte a estimar kcal/macros o registrar una comida. "
            "Si solo quieres consejo, dime tu objetivo; si quieres guardarlo, escribe algo como 'registra comida...' o sube una foto."
        )
    if topic == "sleep":
        return "Sobre sueño: puedo registrar horas/calidad o ayudarte a ajustar el entreno si has dormido poco."
    if topic == "activity":
        return "Sobre actividad: puedo registrar pasos/cardio o usarlo para ajustar recuperación y gasto diario."
    if topic == "body":
        return "Sobre peso/composición: puedo registrar tu peso o revisar tendencia cuando haya varios datos."
    if topic == "goal":
        return "Puedo hablar del objetivo y proponer cambios, pero cualquier modificación importante quedará como propuesta pendiente."
    return (
        "Puedo hablar contigo libremente. Si preguntas, responderé sin guardar nada; si detecto que quieres registrar o cambiar algo, "
        "crearé una propuesta para que la aceptes."
    )


def _looks_like_meal_log(lowered: str) -> bool:
    return _has_any(
        lowered,
        [
            "he comido",
            "he cenado",
            "he desayunado",
            "comida",
            "desayuno",
            "cena",
            "almuerzo",
            "kcal",
            "calorias",
            "proteina",
            "prote",
            "protes",
            "carbohidratos",
            "grasas",
        ],
    )


def _has_any(text: str, needles: list[str]) -> bool:
    return any(needle in text for needle in needles)


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


def _normalize_model_payload(kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(payload)
    normalized.setdefault("source", "chat")

    if kind == "weight_metric":
        if "weight_kg" not in normalized and "weight" in normalized:
            normalized["weight_kg"] = normalized.pop("weight")
        if "logged_at" not in normalized and "date" in normalized:
            normalized["logged_at"] = normalized.pop("date")
    elif kind == "daily_metric":
        if "metric_date" not in normalized and "date" in normalized:
            normalized["metric_date"] = normalized.pop("date")
    elif kind == "meal":
        if "description" not in normalized:
            normalized["description"] = normalized.get("name") or normalized.get("meal") or "Comida registrada desde chat"
        if "calories_kcal" not in normalized and "calories" in normalized:
            normalized["calories_kcal"] = normalized.pop("calories")
        if "protein_g" not in normalized and "protein" in normalized:
            normalized["protein_g"] = normalized.pop("protein")
        if "carbs_g" not in normalized and "carbs" in normalized:
            normalized["carbs_g"] = normalized.pop("carbs")
        if "fat_g" not in normalized and "fat" in normalized:
            normalized["fat_g"] = normalized.pop("fat")
    elif kind in {"workout_session", "coach_plan"}:
        normalized.setdefault("title", normalized.get("name") or "Entreno registrado desde chat")
        if "performed_at" not in normalized and "date" in normalized:
            normalized["performed_at"] = normalized.pop("date")
        normalized.setdefault("exercises", [])
    elif kind == "sleep_session":
        if "sleep_start" not in normalized and "date" in normalized:
            normalized["sleep_start"] = normalized.pop("date")
    elif kind == "goal":
        normalized.setdefault("title", normalized.get("name") or "Objetivo propuesto desde chat")
        normalized.setdefault("priority", "strength_hypertrophy")
        normalized.setdefault("is_active", True)

    return normalized
