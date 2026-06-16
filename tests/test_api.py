from pathlib import Path

from app.services.ai_provider import _normalize_model_payload


def test_chat_creates_pending_weight_proposal(client):
    response = client.post("/chat/messages", json={"content": "Hoy peso 82.4 kg"})

    assert response.status_code == 200
    body = response.json()
    assert body["thread_id"]
    assert len(body["proposals"]) == 1
    proposal = body["proposals"][0]
    assert proposal["kind"] == "weight_metric"
    assert proposal["status"] == "pending"
    assert proposal["payload"]["weight_kg"] == 82.4


def test_training_question_does_not_create_proposal(client):
    response = client.post("/chat/messages", json={"content": "¿Cómo puedo subir mi press banca?"})

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "question"
    assert body["topic"] == "training"
    assert body["proposals"] == []


def test_routine_request_asks_for_days_and_goal(client):
    response = client.post("/chat/messages", json={"content": "Que rutina hago?"})

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "question"
    assert body["topic"] == "training"
    assert body["proposals"] == []
    assert "días por semana" in body["assistant_message"]
    assert "objetivo" in body["assistant_message"]
    assert "nivel" in body["assistant_message"]
    assert "equipamiento" in body["assistant_message"]


def test_routine_details_create_complete_coach_plan(client):
    first = client.post("/chat/messages", json={"content": "Que rutina hago?"}).json()

    response = client.post(
        "/chat/messages",
        json={
            "content": "6 días, recomposición, intermedio, gimnasio completo, sin lesiones",
            "thread_id": first["thread_id"],
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "plan_request"
    assert body["topic"] == "training"
    assert len(body["proposals"]) == 1
    proposal = body["proposals"][0]
    assert proposal["kind"] == "coach_plan"
    assert proposal["payload"]["days_per_week"] == 6
    assert proposal["payload"]["goal"] == "recomposición"
    assert proposal["payload"]["plan_data"]["level"] == "intermedio"
    assert proposal["payload"]["plan_data"]["equipment"] == "gimnasio completo"
    assert proposal["payload"]["plan_data"]["weekly_targets"]["protein_g_per_kg"] == "1.8-2.2"
    assert len(proposal["payload"]["plan_data"]["days"]) == 6
    assert proposal["payload"]["plan_data"]["days"][0]["exercises"]
    assert not any("Respeta esta limitación" in note for note in proposal["payload"]["plan_data"]["notes"])


def test_accept_coach_plan_persists_training_plan(client):
    first = client.post("/chat/messages", json={"content": "Que rutina hago?"}).json()
    created = client.post(
        "/chat/messages",
        json={
            "content": "6 días, recomposición, intermedio, gimnasio completo, sin lesiones",
            "thread_id": first["thread_id"],
        },
    ).json()
    proposal_id = created["proposals"][0]["id"]

    accepted = client.post(f"/ai/proposals/{proposal_id}/accept")
    plans = client.get("/training-plans")

    assert accepted.status_code == 200
    assert plans.status_code == 200
    assert plans.json()[0]["days_per_week"] == 6
    assert plans.json()[0]["goal"] == "recomposición"


def test_incomplete_routine_details_do_not_create_plan(client):
    first = client.post("/chat/messages", json={"content": "Que rutina hago?"}).json()

    response = client.post(
        "/chat/messages",
        json={"content": "6 días, mi objetivo es recomponer", "thread_id": first["thread_id"]},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["proposals"] == []
    assert body["topic"] == "training"


def test_machine_preference_updates_profile_and_replans(client):
    first = client.post("/chat/messages", json={"content": "Que rutina hago?"}).json()
    client.post(
        "/chat/messages",
        json={
            "content": "6 días, recomposición, intermedio, gimnasio completo, sin lesiones",
            "thread_id": first["thread_id"],
        },
    )

    preference = client.post(
        "/chat/messages",
        json={"content": "Prefiero usar maquinas a usar mancuernas", "thread_id": first["thread_id"]},
    )
    replan = client.post(
        "/chat/messages",
        json={"content": "tan solo haz la rutina teniendo eso en cuenta", "thread_id": first["thread_id"]},
    )
    profile = client.get("/athlete-profile")

    assert preference.status_code == 200
    assert preference.json()["intent"] == "preference_update"
    assert profile.status_code == 200
    assert profile.json()["preferences"]["exercise_style"] == "machines"
    assert "dumbbells" in profile.json()["preferences"]["avoid_equipment"]
    body = replan.json()
    assert body["intent"] == "plan_request"
    plan = body["proposals"][0]["payload"]["plan_data"]
    exercise_names = [exercise["name"] for day in plan["days"] for exercise in day["exercises"]]
    assert "Press inclinado mancuernas" not in exercise_names
    assert "Remo con barra" not in exercise_names
    assert "Press inclinado en máquina" in exercise_names
    assert "Remo en máquina" in exercise_names
    assert any("priorizar máquinas" in note for note in plan["notes"])


def test_chat_training_today_uses_coach_without_proposal(client):
    response = client.post("/chat/messages", json={"content": "Hola! Que entreno me toca hoy?"})

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "plan_request"
    assert body["topic"] == "training"
    assert body["proposals"] == []
    assert "Hoy te toca" in body["assistant_message"]
    assert "Usa el botón" not in body["assistant_message"]


def test_nutrition_question_does_not_create_meal(client):
    response = client.post("/chat/messages", json={"content": "¿Cuánta proteína debería comer al día?"})

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "question"
    assert body["topic"] == "nutrition"
    assert body["proposals"] == []


def test_protein_question_without_weight_asks_for_weight(client):
    response = client.post("/chat/messages", json={"content": "Cuanta prote debería comer hoy?"})

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "question"
    assert body["topic"] == "nutrition"
    assert body["proposals"] == []
    assert "1.6-2.2 g" in body["assistant_message"]
    assert "registras tu peso" in body["assistant_message"]


def test_protein_question_with_weight_returns_grams(client):
    client.post("/metrics/weight", json={"weight_kg": 82})

    response = client.post("/chat/messages", json={"content": "Cuanta prote debería comer hoy?"})

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "question"
    assert body["topic"] == "nutrition"
    assert body["proposals"] == []
    assert "82.0 kg" in body["assistant_message"]
    assert "131-180 g" in body["assistant_message"]


def test_training_log_with_kg_creates_workout_not_weight(client):
    response = client.post("/chat/messages", json={"content": "He hecho press banca 4x6 con 60 kg"})

    assert response.status_code == 200
    proposal = response.json()["proposals"][0]
    assert proposal["kind"] == "workout_session"
    assert proposal["payload"]["notes"] == "He hecho press banca 4x6 con 60 kg"


def test_goal_change_keeps_goal_intent(client):
    response = client.post("/chat/messages", json={"content": "Quiero cambiar mi objetivo a ganar fuerza"})

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "goal_change"
    assert body["topic"] == "goal"
    assert body["proposals"][0]["kind"] == "goal"


def test_accept_proposal_persists_weight_metric(client):
    created = client.post("/chat/messages", json={"content": "Peso 81.8 kg"}).json()
    proposal_id = created["proposals"][0]["id"]

    accepted = client.post(f"/ai/proposals/{proposal_id}/accept")
    weights = client.get("/metrics/weight")

    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    assert weights.status_code == 200
    assert weights.json()[0]["weight_kg"] == 81.8


def test_normalizes_groq_style_weight_payload():
    payload = _normalize_model_payload("weight_metric", {"weight": 82.5, "date": "2026-06-16"})

    assert payload["weight_kg"] == 82.5
    assert payload["logged_at"] == "2026-06-16"
    assert payload["source"] == "chat"


def test_meal_photo_creates_pending_meal_proposal(client):
    image_bytes = b"\x89PNG\r\n\x1a\nfake"
    response = client.post(
        "/meals/photo",
        files={"file": ("meal.png", image_bytes, "image/png")},
        data={"notes": "Etiqueta: 30g proteina, 60g carbohidratos, 15g grasas"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["kind"] == "meal"
    assert body["status"] == "pending"
    assert body["payload"]["protein_g"] == 30
    assert Path(body["payload"]["image_path"]).exists()


def test_coach_today_returns_strength_plan(client):
    response = client.get("/coach/today")

    assert response.status_code == 200
    body = response.json()
    assert body["focus"]
    assert body["suggested_workout"]["exercises"]
