"""Optional generative analyst using any OpenAI-compatible API.

Secrets are read only from Streamlit Secrets. No credential is logged or shown.
The application continues to work with its deterministic analyst when unset.
"""
from __future__ import annotations

import json
import requests
import streamlit as st


def _ai_config() -> dict | None:
    key = st.secrets.get("AI_API_KEY")
    base_url = st.secrets.get("AI_BASE_URL")
    model = st.secrets.get("AI_MODEL")
    if not (key and base_url and model):
        return None
    return {
        "key": str(key).strip(),
        "base_url": str(base_url).strip().rstrip("/"),
        "model": str(model).strip(),
    }


def generate_ai_analysis(context: dict) -> tuple[str | None, str]:
    """Return model text and a safe status; never expose secrets or raw responses."""
    config = _ai_config()
    if not config:
        return None, (
            "Analista generativo no configurado. La app sigue utilizando el analista "
            "determinista local. Para habilitar un proveedor compatible, configura "
            "AI_API_KEY, AI_BASE_URL y AI_MODEL en Streamlit Secrets."
        )

    system_prompt = (
        "Eres un analista técnico de Destiny 2. Responde en español. "
        "Usa exclusivamente los datos entregados. No inventes daño, perks, cooldowns, "
        "límites de Poder ni mecánicas. Distingue hechos, heurísticas y datos ausentes. "
        "No afirmes que una build es óptima ni simules DPS si no hay mediciones. "
        "Nunca recomiendes transferir o equipar automáticamente; exige aprobación."
    )
    user_prompt = (
        "Analiza el personaje y los resultados del optimizador. Explica las mejores "
        "oportunidades, riesgos y datos que faltan. Prioriza acciones que el jugador "
        "pueda revisar manualmente. Datos JSON:\n"
        + json.dumps(context, ensure_ascii=False, default=str)[:18000]
    )
    try:
        response = requests.post(
            config["base_url"] + "/chat/completions",
            headers={
                "Authorization": f"Bearer {config['key']}",
                "Content-Type": "application/json",
            },
            json={
                "model": config["model"],
                "temperature": 0.2,
                "max_tokens": 900,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=(10, 45),
        )
        response.raise_for_status()
        payload = response.json()
        text = payload["choices"][0]["message"]["content"]
        if isinstance(text, list):
            text = "\n".join(
                str(part.get("text", "")) for part in text if isinstance(part, dict)
            )
        text = str(text).strip()
        if not text:
            return None, "El proveedor respondió sin contenido. Se conserva el análisis local."
        return text[:12000], "Análisis generativo completado."
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None, (
            "No se pudo obtener respuesta del proveedor de IA. No se muestran detalles "
            "de conexión ni credenciales; se conserva el análisis local."
        )
