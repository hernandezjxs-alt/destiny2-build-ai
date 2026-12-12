import base64
import hashlib
import hmac
import secrets
import time
import sqlite3
import zipfile
from urllib.parse import urlencode

import requests
import streamlit as st

from destiny_engine import (
    COMPONENTS,
    build_full_arsenal,
    get_manifest_database,
    power_upgrade_recommendations,
    weapon_recommendations,
)

from build_optimizer import (
    ENCOUNTER_LABELS,
    analyst_summary,
    power_analysis,
    recommend_loadouts,
    recommend_armor_set,
)

from ai_analyst import generate_ai_analysis

APP_URL = "https://destiny2-build-ai-6dwoz7gekw4tacyjyhufde.streamlit.app/"
BUNGIE_AUTHORIZE_URL = "https://www.bungie.net/en/oauth/authorize"
BUNGIE_TOKEN_URL = "https://www.bungie.net/platform/app/oauth/token/"
BUNGIE_API_ROOT = "https://www.bungie.net/Platform"
BUNGIE_NET_MEMBERSHIP_TYPE = 254
PLAYSTATION_MEMBERSHIP_TYPE = 2
STATE_TTL_SECONDS = 600


st.set_page_config(
    page_title="Destiny 2 Build AI",
    page_icon="🎯",
    layout="wide",
)


def get_bungie_config():
    required = ("BUNGIE_API_KEY", "BUNGIE_CLIENT_ID", "BUNGIE_CLIENT_SECRET")
    missing = [key for key in required if not st.secrets.get(key)]
    if missing:
        return None, missing
    return {
        "api_key": str(st.secrets["BUNGIE_API_KEY"]).strip(),
        "client_id": str(st.secrets["BUNGIE_CLIENT_ID"]).strip(),
        "client_secret": str(st.secrets["BUNGIE_CLIENT_SECRET"]).strip(),
    }, []


def make_signed_state(client_secret: str) -> str:
    """Create a short-lived OAuth state and bind it to this Streamlit browser session."""
    issued_at = str(int(time.time()))
    nonce = secrets.token_urlsafe(32)
    payload = f"{issued_at}.{nonce}"
    signature = hmac.new(
        client_secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    state = f"{payload}.{signature}"
    # Streamlit session_state is isolated per browser session; this prevents
    # another user's callback or a replayed callback from being accepted here.
    st.session_state["bungie_oauth_state"] = state
    return state


def verify_signed_state(state: str, client_secret: str) -> bool:
    expected_state = st.session_state.pop("bungie_oauth_state", None)
    if not expected_state or not hmac.compare_digest(str(expected_state), str(state)):
        return False
    try:
        issued_at, nonce, supplied_signature = state.split(".", 2)
        payload = f"{issued_at}.{nonce}"
        age = int(time.time()) - int(issued_at)
        if age < -30 or age > STATE_TTL_SECONDS:
            return False
        expected_signature = hmac.new(
            client_secret.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected_signature, supplied_signature)
    except (ValueError, TypeError):
        return False


def build_authorization_url(config: dict) -> str:
    state = make_signed_state(config["client_secret"])
    params = {
        "client_id": config["client_id"],
        "response_type": "code",
        "state": state,
        "redirect_uri": APP_URL,
    }
    return f"{BUNGIE_AUTHORIZE_URL}?{urlencode(params)}"


def exchange_authorization_code(config: dict, code: str) -> dict:
    response = requests.post(
        BUNGIE_TOKEN_URL,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": APP_URL,
        },
        auth=(config["client_id"], config["client_secret"]),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("access_token"):
        raise ValueError("Bungie no devolvió un token de acceso.")
    return payload


def refresh_access_token(config: dict, refresh_token: str) -> dict:
    response = requests.post(
        BUNGIE_TOKEN_URL,
        data={
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        auth=(config["client_id"], config["client_secret"]),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("access_token"):
        raise ValueError("Bungie no pudo renovar la sesión.")
    return payload


def ensure_valid_token(config: dict) -> str | None:
    token_data = st.session_state.get("bungie_token")
    if not token_data:
        return None

    if time.time() < token_data.get("expires_at", 0):
        return token_data.get("access_token")

    refresh_token = token_data.get("refresh_token")
    if not refresh_token:
        st.session_state.pop("bungie_token", None)
        return None

    refreshed = refresh_access_token(config, refresh_token)
    st.session_state["bungie_token"] = {
        "access_token": refreshed["access_token"],
        "refresh_token": refreshed.get("refresh_token", refresh_token),
        "expires_at": time.time() + int(refreshed.get("expires_in", 3600)) - 60,
        "membership_id": refreshed.get(
            "membership_id", token_data.get("membership_id")
        ),
    }
    return st.session_state["bungie_token"]["access_token"]


def bungie_get(config: dict, access_token: str, path: str, params=None) -> dict:
    response = requests.get(
        f"{BUNGIE_API_ROOT}{path}",
        headers={
            "X-API-Key": config["api_key"],
            "Authorization": f"Bearer {access_token}",
            "X-Requested-With": "XMLHttpRequest",
            "User-Agent": "Destiny2-Build-AI/0.1 (+https://destiny2-build-ai-6dwoz7gekw4tacyjyhufde.streamlit.app/)",
        },
        params=params or {},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("ErrorCode") != 1:
        message = payload.get("Message") or payload.get("ErrorStatus") or "Error de Bungie API"
        raise ValueError(f"Bungie respondió: {message}")
    return payload.get("Response") or {}


def load_linked_profiles(config: dict, access_token: str, membership_id: str) -> dict:
    path = (
        f"/Destiny2/{BUNGIE_NET_MEMBERSHIP_TYPE}/Profile/"
        f"{membership_id}/LinkedProfiles/"
    )
    return bungie_get(config, access_token, path, {"getAllMemberships": "true"})

def select_destiny_membership(profiles: list[dict]) -> dict | None:
    """Choose the single canonical Destiny profile that represents PlayStation.

    With Cross Save enabled, the primary membership may be hosted on another
    platform. Prefer that primary profile when Bungie says it applies to PSN;
    never select an overridden/stale platform profile just because it is PSN.
    """
    eligible = [
        p for p in profiles
        if (
            p.get("membershipType") == PLAYSTATION_MEMBERSHIP_TYPE
            or PLAYSTATION_MEMBERSHIP_TYPE in (p.get("applicableMembershipTypes") or [])
        )
        and not p.get("isOverridden", False)
    ]
    primary = [p for p in eligible if p.get("isCrossSavePrimary")]
    if primary:
        return primary[0]
    native_psn = [
        p for p in eligible
        if p.get("membershipType") == PLAYSTATION_MEMBERSHIP_TYPE
    ]
    if native_psn:
        return native_psn[0]
    return eligible[0] if eligible else None


def load_destiny_characters(
    config: dict, access_token: str, membership_type: int, membership_id: str
) -> dict:
    path = f"/Destiny2/{membership_type}/Profile/{membership_id}/"
    return bungie_get(
        config,
        access_token,
        path,
        {"components": "100,200,201,205"},
    )


def format_character_rows(profile_response: dict) -> list[dict]:
    character_component = profile_response.get("characters") or {}
    characters = character_component.get("data") or {}
    class_names = {0: "Titán", 1: "Cazador", 2: "Hechicero"}
    race_names = {0: "Humano", 1: "Despertado", 2: "Exo"}
    rows = []
    for character_id, character in characters.items():
        class_type = character.get("classType")
        rows.append({
            "character_id": str(character_id),
            "Clase": class_names.get(class_type, f"Clase {class_type}"),
            "Luz": character.get("light", "—"),
            "Raza": race_names.get(character.get("raceType"), "—"),
            "Última vez": character.get("dateLastPlayed", "—"),
        })
    return rows

def load_character_equipment(
    config: dict, access_token: str, membership_type: int,
    membership_id: str, character_id: str
) -> dict:
    path = (
        f"/Destiny2/{membership_type}/Profile/{membership_id}/"
        f"Character/{character_id}/"
    )
    return bungie_get(
        config, access_token, path,
        {"components": "205,300,302,305,310"},
    )


def load_full_arsenal(
    config: dict, access_token: str, membership_type: int, membership_id: str
) -> dict:
    """Consulta en una sola llamada personajes, inventarios, equipamiento y Bóveda."""
    path = f"/Destiny2/{membership_type}/Profile/{membership_id}/"
    return bungie_get(
        config,
        access_token,
        path,
        {"components": COMPONENTS},
    )




def process_oauth_callback(config: dict):
    params = st.query_params
    code = params.get("code")
    returned_state = params.get("state")
    oauth_error = params.get("error")

    if oauth_error:
        st.session_state.pop("bungie_oauth_state", None)
        st.error("La autorización de Bungie fue cancelada o rechazada.")
        st.query_params.clear()
        return

    if not code and not returned_state:
        return

    if not code or not returned_state:
        st.error("Respuesta OAuth incompleta. Vuelve a iniciar la conexión.")
        st.query_params.clear()
        return

    if not verify_signed_state(str(returned_state), config["client_secret"]):
        st.error("No se pudo validar la solicitud de seguridad (state). Vuelve a intentarlo.")
        st.query_params.clear()
        return

    try:
        with st.spinner("Validando autorización con Bungie..."):
            token = exchange_authorization_code(config, str(code))
        st.session_state["bungie_token"] = {
            "access_token": token["access_token"],
            "refresh_token": token.get("refresh_token"),
            "expires_at": time.time() + int(token.get("expires_in", 3600)) - 60,
            "membership_id": token.get("membership_id"),
        }
        st.session_state["bungie_connected"] = True
        st.success("Autorización de Bungie completada.")
    except requests.RequestException:
        st.error("No se pudo completar el intercambio OAuth. Revisa Redirect URL y credenciales.")
    except (ValueError, KeyError):
        st.error("Bungie devolvió una respuesta OAuth que no pudimos validar.")
    finally:
        # El código OAuth es de un solo uso; quitarlo de la URL evita dejarlo visible.
        st.query_params.clear()


def main():
    st.title("🎯 Destiny 2 Build AI")
    st.caption("Analizador de arsenal · Titán, Cazador y Hechicero · Builds PvE")

    with st.sidebar:
        st.header("Configuración")
        st.write("**Plataforma:** PlayStation")
        st.write("**Personajes:** Titán · Cazador · Hechicero")
        st.write("**Objetivo:** Máximo DPS contra jefes (PvE)")
        st.write("**Autonomía:** aprobación obligatoria para equipar")
        st.divider()
        st.caption("Conexión segura mediante OAuth oficial de Bungie.")

    config, missing = get_bungie_config()
    if missing:
        st.error(
            "Faltan secretos de Bungie en Streamlit. Revisa los nombres "
            "BUNGIE_API_KEY, BUNGIE_CLIENT_ID y BUNGIE_CLIENT_SECRET."
        )
        st.stop()

    process_oauth_callback(config)

    st.subheader("Conexión con Bungie")
    access_token = None
    try:
        access_token = ensure_valid_token(config)
    except requests.RequestException:
        st.session_state.pop("bungie_token", None)
        st.warning("La sesión de Bungie expiró. Vuelve a conectar tu cuenta.")
    except ValueError:
        st.session_state.pop("bungie_token", None)
        st.warning("No se pudo renovar la sesión. Vuelve a conectar tu cuenta.")

    if not access_token:
        st.info("Conecta tu cuenta de Bungie para continuar. La aplicación nunca solicita tu contraseña de PlayStation.")
        st.link_button(
            "Conectar cuenta Bungie",
            build_authorization_url(config),
            type="primary",
            use_container_width=True,
        )
        st.caption(
            "Serás enviado al sitio oficial de Bungie para iniciar sesión y autorizar "
            "el acceso configurado en JJ2-DESTINY."
        )
    else:
        st.success("Cuenta Bungie autorizada en esta sesión.")
        token_data = st.session_state.get("bungie_token", {})
        membership_id = token_data.get("membership_id")
        if membership_id:
            st.caption("Cuenta Bungie vinculada correctamente.")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("Consultar perfiles vinculados", use_container_width=True):
                try:
                    if not membership_id:
                        raise ValueError("Bungie no entregó el identificador de membresía.")
                    with st.spinner("Consultando perfiles vinculados..."):
                        linked = load_linked_profiles(config, access_token, str(membership_id))
                    profiles = linked.get("profiles", [])
                    st.session_state["linked_profiles"] = profiles
                    st.success(f"Perfiles encontrados: {len(profiles)}")
                except requests.RequestException:
                    st.error("No se pudo consultar Bungie. Inténtalo nuevamente.")
                except ValueError as exc:
                    st.warning(str(exc))
        with col2:
            if st.button("Desconectar", use_container_width=True):
                # Clear every account-scoped value so a second player using
                # this same browser session cannot inherit the previous account's data.
                for key in (
                    "bungie_token",
                    "bungie_connected",
                    "bungie_oauth_state",
                    "linked_profiles",
                    "destiny_characters",
                    "destiny_character_profile",
                    "warlock_character_ids",
                    "full_arsenal",
                ):
                    st.session_state.pop(key, None)
                st.rerun()

        profiles = st.session_state.get("linked_profiles", [])
        if profiles:
            st.markdown("#### Perfiles de Destiny vinculados")
            rows = []
            platform_names = {
                1: "Xbox",
                2: "PlayStation",
                3: "Steam",
                4: "Battle.net",
                5: "Stadia",
                6: "Epic Games",
                10: "Demonio",
                254: "Bungie.net",
            }
            for profile in profiles:
                # GetLinkedProfiles devuelve DestinyProfileUserInfoCard:
                # membershipType, membershipId y displayName están en la raíz,
                # no dentro de una propiedad "id".
                membership_type = profile.get("membershipType")
                applicable_types = profile.get("applicableMembershipTypes") or []
                platform_label = platform_names.get(
                    membership_type, f"Tipo {membership_type}"
                )
                if PLAYSTATION_MEMBERSHIP_TYPE in applicable_types and membership_type != PLAYSTATION_MEMBERSHIP_TYPE:
                    platform_label += " (Cross Save incluye PlayStation)"
                rows.append({
                    "Plataforma": platform_label,
                    "Nombre": (
                        profile.get("bungieGlobalDisplayName")
                        or profile.get("displayName")
                        or profile.get("supplementalDisplayName")
                        or "Nombre no disponible"
                    ),
                    "ID de membresía": profile.get("membershipId") or "No disponible",
                    "Cross Save principal": bool(profile.get("isCrossSavePrimary")),
                })
            st.dataframe(rows, use_container_width=True, hide_index=True)
            psn_profiles = [
                p for p in profiles
                if (
                    p.get("membershipType") == PLAYSTATION_MEMBERSHIP_TYPE
                    or PLAYSTATION_MEMBERSHIP_TYPE in (p.get("applicableMembershipTypes") or [])
                )
            ]
            if psn_profiles:
                st.success(
                    "Se detectó una cuenta compatible con PlayStation. "
                    "El perfil principal de Cross Save se utilizará para consultar Destiny 2."
                )
            else:
                st.warning(
                    "Bungie devolvió perfiles, pero ninguno indica una vinculación con PlayStation. "
                    "Revisa Cross Save y las cuentas vinculadas en Bungie."
                )

            selected_profile = select_destiny_membership(profiles)
            if selected_profile:
                st.markdown("#### Personajes de Destiny 2")
                if st.button("Consultar mis personajes", type="primary", use_container_width=True):
                    try:
                        selected_type = int(selected_profile.get("membershipType"))
                        selected_id = str(selected_profile.get("membershipId"))
                        if not selected_id or selected_id == "None":
                            raise ValueError("Bungie no entregó un ID de membresía válido.")
                        with st.spinner("Recuperando personajes desde Bungie..."):
                            destiny_data = load_destiny_characters(
                                config, access_token, selected_type, selected_id
                            )
                        st.session_state["destiny_characters"] = format_character_rows(destiny_data)
                        st.session_state["destiny_character_profile"] = {
                            "membership_type": selected_type,
                            "membership_id": selected_id,
                        }
                    except requests.RequestException:
                        st.error("No se pudieron recuperar los personajes. Revisa los permisos de privacidad de tu perfil en Bungie.")
                    except (ValueError, TypeError):
                        st.error("No se pudo identificar el perfil de Destiny para consultar personajes.")

            character_rows = st.session_state.get("destiny_characters", [])
            if character_rows:
                st.dataframe(
                    [{k: v for k, v in row.items() if k != "character_id"} for row in character_rows],
                    use_container_width=True,
                    hide_index=True,
                )
                st.success(f"Encontré {len(character_rows)} personaje(s) en tu cuenta.")
                profile_ref = st.session_state.get("destiny_character_profile", {})
                profile_ref = st.session_state.get("destiny_character_profile", {})
                if st.button(
                    "Consultar arsenal completo (3 personajes + Bóveda)",
                    key="load_full_arsenal",
                    type="primary",
                    use_container_width=True,
                ):
                    try:
                        with st.spinner("Consultando arsenal y preparando el Manifest de Destiny 2..."):
                            full_data = load_full_arsenal(
                                config, access_token,
                                int(profile_ref["membership_type"]),
                                str(profile_ref["membership_id"]),
                            )
                            manifest_data = bungie_get(config, access_token, "/Destiny2/Manifest/")
                            manifest_db_path = get_manifest_database(config["api_key"], manifest_data)
                            arsenal = build_full_arsenal(full_data, manifest_db_path)
                        st.session_state["full_arsenal"] = arsenal
                        st.success("Arsenal y definiciones de objetos actualizados.")
                    except requests.RequestException:
                        st.error(
                            "No se pudo consultar el arsenal. Comprueba que el permiso "
                            "ReadDestinyInventoryAndVault esté habilitado y que la privacidad "
                            "del inventario permita la consulta."
                        )
                    except (KeyError, ValueError, TypeError, AttributeError, sqlite3.Error) as exc:
                        st.error("No pudimos interpretar la respuesta del arsenal de Bungie.")
                        # Safe diagnostic: exception type/message only; never show tokens or headers.
                        st.caption(f"Diagnóstico técnico: {type(exc).__name__}: {str(exc)[:240]}")
                        st.info(
                            "Se conservaron los datos de personajes. Verifica que el perfil "
                            "principal de Cross Save sea el que contiene tus personajes de PlayStation."
                        )

                arsenal = st.session_state.get("full_arsenal")
                if arsenal:
                    m1, m2, m3 = st.columns(3)
                    m1.metric("Personajes", len(arsenal["characters"]))
                    m2.metric("Objetos en Bóveda", arsenal["vault_total"])
                    m3.metric("Objetos totales", arsenal["total_items"])

                    character_options = {
                        f"{data['class_name']} · Luz {data['light']}": cid
                        for cid, data in arsenal["characters"].items()
                    }
                    selected_label = st.selectbox(
                        "Personaje para analizar y optimizar",
                        list(character_options.keys()),
                        key="analysis_character_selector",
                    )
                    selected_character_id = character_options[selected_label]
                    selected_character = arsenal["characters"][selected_character_id]

                    st.markdown(f"### Centro de análisis · {selected_character['class_name']}")
                    encounter_labels = {
                        "Ventana corta / daño explosivo": "burst",
                        "Fase larga / daño sostenido": "sustained",
                        "Jefe con punto crítico / precisión": "precision",
                    }
                    encounter_label = st.selectbox(
                        "Perfil del encuentro",
                        list(encounter_labels.keys()),
                        index=1,
                        key="encounter_profile",
                        help="Ajusta la ponderación de ventajas. No simula el daño real del jefe.",
                    )
                    encounter_key = encounter_labels[encounter_label]
                    power_report = power_analysis(arsenal, selected_character_id)
                    builds = recommend_loadouts(
                        arsenal, selected_character_id, encounter=encounter_key, top_n=5
                    )

                    st.markdown("#### Progresión de Poder")
                    if power_report.get("available"):
                        p1, p2, p3 = st.columns(3)
                        p1.metric("Poder de equipo estimado", power_report["gear_max_estimate"])
                        p2.metric(
                            "Equipo actualmente equipado",
                            power_report["equipped_gear_estimate"]
                            if power_report["equipped_gear_estimate"] is not None else "—",
                        )
                        p3.metric(
                            "Mejora potencial",
                            f"+{power_report['potential_gain']}"
                            if power_report["potential_gain"] is not None and power_report["potential_gain"] > 0
                            else "—",
                        )
                        st.dataframe(
                            [
                                {k: v for k, v in row.items()}
                                for row in power_report["slots"]
                            ],
                            use_container_width=True,
                            hide_index=True,
                        )
                        st.caption(
                            power_report["method"]
                            + " No incluye el bonus del artefacto ni reemplaza el valor oficial de Bungie."
                        )
                    else:
                        st.warning(power_report.get("reason", "No hay datos suficientes para estimar el Poder."))
                        if power_report.get("slots"):
                            st.dataframe(power_report["slots"], use_container_width=True, hide_index=True)

                    st.markdown("#### Builds de armas recomendadas")
                    st.caption(
                        f"Perfil evaluado: {ENCOUNTER_LABELS[encounter_key]}. "
                        "Puntuación heurística explicable; no es DPS medido ni garantiza el mejor resultado."
                    )
                    if builds:
                        for index, build in enumerate(builds, start=1):
                            with st.expander(
                                f"Build {index} · Puntuación {build['Puntuación orientativa']}",
                                expanded=index == 1,
                            ):
                                st.dataframe(build["Armas"], use_container_width=True, hide_index=True)
                                st.write(
                                    "**Sinergias detectadas:** "
                                    + (", ".join(build["Sinergias detectadas"]) or "Sin ventajas reconocidas")
                                )
                    else:
                        st.info(
                            "No hay suficientes armas identificadas para formar una combinación de "
                            "munición principal, especial y pesada."
                        )

                    st.markdown("#### Optimizador de estadísticas de armadura")
                    priority_stats = st.multiselect(
                        "Estadísticas prioritarias",
                        ["Resiliencia", "Disciplina", "Recuperación", "Intelecto", "Fuerza", "Movilidad"],
                        default=["Resiliencia", "Disciplina"],
                        key="armor_priority_stats",
                        help="El optimizador buscará un set de cinco piezas entre tu inventario y la Bóveda.",
                    )
                    armor_build = recommend_armor_set(
                        arsenal, selected_character_id, priority_stats
                    )
                    if armor_build.get("available"):
                        st.dataframe(armor_build["pieces"], use_container_width=True, hide_index=True)
                        st.write(
                            "**Totales base:** "
                            + " · ".join(
                                f"{name}: {value} (tier {armor_build['tiers'][name]})"
                                for name, value in armor_build["totals"].items()
                            )
                        )
                        st.caption(armor_build["note"])
                    else:
                        st.info(armor_build.get("reason", "No hay piezas suficientes para optimizar la armadura."))

                    st.markdown("#### Analista de equipo")
                    for note in analyst_summary(power_report, builds, selected_character):
                        st.write(f"• {note}")

                    st.markdown("#### Comparador de piezas para subir Luz")
                    st.markdown("**Mejoras de nivel de Luz disponibles con tu equipo**")
                    power_upgrades = power_upgrade_recommendations(arsenal, selected_character_id)
                    if power_upgrades:
                        st.dataframe(
                            power_upgrades,
                            use_container_width=True,
                            hide_index=True,
                            column_config={"Icono": st.column_config.ImageColumn("Icono", width="small")},
                        )
                        st.caption(
                            "Estas son piezas de mayor poder que ya posees en el inventario o la Bóveda. "
                            "La aplicación solo recomienda; no mueve ni equipa objetos."
                        )
                    else:
                        st.info(
                            "No se detectaron piezas con más poder en el inventario o la Bóveda, "
                            "o Bungie no devolvió el poder individual de esos objetos."
                        )

                    st.markdown("**Armas recomendadas para DPS de este personaje**")
                    character_recommendations = weapon_recommendations(arsenal, selected_character_id)
                    if character_recommendations:
                        st.dataframe(
                            character_recommendations,
                            use_container_width=True,
                            hide_index=True,
                            column_config={"Icono": st.column_config.ImageColumn("Icono", width="small")},
                        )
                    else:
                        st.info("No se encontraron armas especiales o pesadas con datos para evaluar.")

                    with st.expander("Analista IA generativa (opcional)", expanded=False):
                        st.caption(
                            "Compatible con proveedores que expongan la API OpenAI Chat Completions. "
                            "Solo se ejecuta cuando solicitas el análisis; si no hay credenciales, "
                            "la aplicación conserva el analista local."
                        )
                        ai_key = f"{selected_character_id}:{encounter_key}"
                        if st.button("Generar análisis con IA", key="run_ai_analyst"):
                            ai_context = {
                                "personaje": {
                                    "clase": selected_character["class_name"],
                                    "luz": selected_character["light"],
                                },
                                "perfil_encuentro": ENCOUNTER_LABELS[encounter_key],
                                "poder": power_report,
                                "builds_armas": builds,
                                "set_armadura": armor_build,
                                "mejoras_poder": power_upgrades,
                                "armas_candidatas": character_recommendations[:10],
                            }
                            with st.spinner("Analizando datos del personaje..."):
                                ai_text, ai_status = generate_ai_analysis(ai_context)
                            st.session_state["ai_analysis_key"] = ai_key
                            st.session_state["ai_analysis_text"] = ai_text
                            st.session_state["ai_analysis_status"] = ai_status
                        if st.session_state.get("ai_analysis_key") == ai_key:
                            st.caption(st.session_state.get("ai_analysis_status", ""))
                            if st.session_state.get("ai_analysis_text"):
                                st.markdown(st.session_state["ai_analysis_text"])

                    for character_id, character_data in arsenal["characters"].items():
                        with st.expander(
                            f"{character_data['class_name']} · Luz {character_data['light']} "
                            f"· {character_data['total']} objetos",
                            expanded=character_data["class_name"] == "Hechicero",
                        ):
                            st.markdown("**Equipamiento actual**")
                            if character_data["equipped"]:
                                st.dataframe(
                                    [{k: v for k, v in row.items() if not k.startswith("_")} for row in character_data["equipped"]],
                                    use_container_width=True,
                                    hide_index=True,
                                    column_config={"Icono": st.column_config.ImageColumn("Icono", width="small")},
                                )
                            else:
                                st.info("Bungie no devolvió objetos equipados para este personaje.")
                                diag = character_data.get("diagnostics", {})
                                st.caption(
                                    "Diagnóstico seguro: componente presente="
                                    f"{diag.get('equipment_component_present')}; "
                                    f"objetos recibidos={diag.get('equipment_items_received', 0)}."
                                )
                            st.markdown("**Inventario del personaje**")
                            if character_data["inventory"]:
                                st.dataframe(
                                    [{k: v for k, v in row.items() if not k.startswith("_")} for row in character_data["inventory"]],
                                    use_container_width=True,
                                    hide_index=True,
                                    column_config={"Icono": st.column_config.ImageColumn("Icono", width="small")},
                                )
                            else:
                                st.info("No hay objetos no equipados disponibles para mostrar.")
                                diag = character_data.get("diagnostics", {})
                                st.caption(
                                    "Diagnóstico seguro: componente presente="
                                    f"{diag.get('inventory_component_present')}; "
                                    f"objetos recibidos={diag.get('inventory_items_received', 0)}."
                                )
                            armor_rows = [row for row in character_data["equipped"] if row.get("Tipo") == "Armadura"]
                            if armor_rows:
                                totals = {}
                                for armor in armor_rows:
                                    for stat in str(armor.get("Estadísticas") or "").split(" | "):
                                        if ": " not in stat:
                                            continue
                                        stat_name, stat_value = stat.rsplit(": ", 1)
                                        try:
                                            totals[stat_name] = totals.get(stat_name, 0) + int(stat_value)
                                        except ValueError:
                                            pass
                                if totals:
                                    st.markdown("**Estadísticas base de armadura equipada**")
                                    st.dataframe(
                                        [{"Estadística": name, "Total": value} for name, value in sorted(totals.items())],
                                        use_container_width=True,
                                        hide_index=True,
                                    )
                    with st.expander(
                        f"Bóveda · {arsenal['vault_total']} objetos",
                        expanded=True,
                    ):
                        if arsenal["vault"]:
                            st.dataframe(
                                [{k: v for k, v in row.items() if not k.startswith("_")} for row in arsenal["vault"]],
                                use_container_width=True,
                                hide_index=True,
                                column_config={"Icono": st.column_config.ImageColumn("Icono", width="small")},
                            )
                        else:
                            st.info("La Bóveda no devolvió objetos.")

                    st.caption(
                        "El ranking de armas es heurístico, no una simulación exacta de daño. "
                        "El DPS real depende del jefe, fase, buffs, debuffs, mods, subclase y rotación."
                    )
            elif "destiny_characters" in st.session_state:
                st.warning("Bungie no devolvió personajes para este perfil.")

    st.divider()
    st.subheader("Estado del proyecto")
    c1, c2, c3 = st.columns(3)
    c1.metric("OAuth", "Bungie API")
    c2.metric("Análisis", "3 clases")
    c3.metric("Builds", "Heurístico explicable")

    st.markdown("### Seguridad y alcance")
    st.write(
        "La aplicación consulta perfiles, personajes, inventarios, equipamiento y Bóveda; "
        "enriquece los objetos con el Manifest y calcula un ranking heurístico inicial de armas. "
        "No mueve ni equipa objetos. Las credenciales y tokens no se muestran ni se escriben en el repositorio."
    )
    st.caption(
        "La sesión OAuth se mantiene en la sesión activa de Streamlit. "
        "Si la sesión del navegador o el proceso de la app se reinicia, puede ser "
        "necesario volver a conectar. La persistencia segura de tokens se abordará "
        "con almacenamiento privado antes de habilitar sesiones duraderas."
    )


if __name__ == "__main__":
    main()
