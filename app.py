import base64
import hashlib
import hmac
import secrets
import time
from urllib.parse import urlencode

import requests
import streamlit as st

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
    issued_at = str(int(time.time()))
    nonce = secrets.token_urlsafe(24)
    payload = f"{issued_at}.{nonce}"
    signature = hmac.new(
        client_secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}.{signature}"


def verify_signed_state(state: str, client_secret: str) -> bool:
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
    # Prefer the actual PlayStation membership; otherwise use the Cross Save
    # primary profile only when Bungie marks PlayStation as an applicable platform.
    psn = [
        p for p in profiles
        if p.get("membershipType") == PLAYSTATION_MEMBERSHIP_TYPE
    ]
    if psn:
        return next((p for p in psn if p.get("isCrossSavePrimary")), psn[0])

    cross_save = [
        p for p in profiles
        if PLAYSTATION_MEMBERSHIP_TYPE in (p.get("applicableMembershipTypes") or [])
    ]
    return next((p for p in cross_save if p.get("isCrossSavePrimary")), None)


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


def format_equipment_rows(equipment_response: dict) -> list[dict]:
    component = equipment_response.get("equipment") or {}
    data = component.get("data") or {}
    # Bungie entrega CharacterEquipmentComponent.data como un objeto
    # que contiene la lista "items", no como una lista directamente.
    if isinstance(data, dict):
        items = data.get("items") or []
    elif isinstance(data, list):
        items = data
    else:
        items = []

    rows = []
    for item in items:
        if not isinstance(item, dict):
            continue
        primary_stat = item.get("primaryStat") or {}
        rows.append({
            "Objeto hash": item.get("itemHash"),
            "Tipo de ranura": item.get("bucketHash"),
            "Equipado": bool(item.get("isEquipped")),
            "Poder": primary_stat.get("value") if isinstance(primary_stat, dict) else None,
            "Instancia": item.get("itemInstanceId"),
        })
    return rows


def process_oauth_callback(config: dict):
    params = st.query_params
    code = params.get("code")
    returned_state = params.get("state")
    oauth_error = params.get("error")

    if oauth_error:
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
    st.caption("Optimizador de builds · Hechicero · DPS contra jefes PvE")

    with st.sidebar:
        st.header("Configuración")
        st.write("**Plataforma:** PlayStation")
        st.write("**Personaje:** Hechicero")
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
            st.caption(f"Cuenta Bungie vinculada: ID {membership_id}")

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
                st.session_state.pop("bungie_token", None)
                st.session_state.pop("bungie_connected", None)
                st.session_state.pop("linked_profiles", None)
                st.session_state.pop("destiny_characters", None)
                st.session_state.pop("warlock_character_ids", None)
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
                warlocks = [row for row in character_rows if row["Clase"] == "Hechicero"]
                if warlocks:
                    st.success(f"Encontré {len(warlocks)} Hechicero(s).")
                    st.session_state["warlock_character_ids"] = [row["character_id"] for row in warlocks]
                    profile_ref = st.session_state.get("destiny_character_profile", {})
                    for index, warlock in enumerate(warlocks, start=1):
                        st.markdown(f"#### Equipamiento del Hechicero {index}")
                        if st.button(
                            f"Consultar equipamiento — Hechicero {index}",
                            key=f"load_gear_{warlock['character_id']}",
                            use_container_width=True,
                        ):
                            try:
                                with st.spinner("Consultando armas y armadura..."):
                                    gear = load_character_equipment(
                                        config, access_token,
                                        int(profile_ref["membership_type"]),
                                        str(profile_ref["membership_id"]),
                                        warlock["character_id"],
                                    )
                                st.session_state[f"gear_{warlock['character_id']}"] = format_equipment_rows(gear)
                            except requests.RequestException:
                                st.error("No se pudo consultar el equipamiento. Verifica que el permiso de inventario esté habilitado en Bungie.")
                            except (KeyError, ValueError, TypeError):
                                st.error("No se pudo identificar el personaje para consultar su equipamiento.")
                        gear_rows = st.session_state.get(f"gear_{warlock['character_id']}", [])
                        if gear_rows:
                            st.dataframe(gear_rows, use_container_width=True, hide_index=True)
                else:
                    st.warning("No aparece ningún Hechicero en los personajes devueltos por Bungie.")
            elif "destiny_characters" in st.session_state:
                st.warning("Bungie no devolvió personajes para este perfil.")

    st.divider()
    st.subheader("Estado del proyecto")
    c1, c2, c3 = st.columns(3)
    c1.metric("OAuth", "Disponible")
    c2.metric("Perfiles", "Pendiente de consulta")
    c3.metric("Optimizador DPS", "En desarrollo")

    st.markdown("### Seguridad y alcance")
    st.write(
        "Esta versión solo inicia sesión y consulta perfiles vinculados. "
        "No mueve ni equipa objetos. Las credenciales y tokens no se muestran "
        "ni se escriben en el repositorio."
    )
    st.caption(
        "La sesión OAuth se mantiene en la sesión activa de Streamlit. "
        "Si la sesión del navegador o el proceso de la app se reinicia, puede ser "
        "necesario volver a conectar. La persistencia segura de tokens se abordará "
        "con almacenamiento privado antes de habilitar sesiones duraderas."
    )


if __name__ == "__main__":
    main()
