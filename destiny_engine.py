"""Destiny 2 inventory enrichment and PvE weapon analysis.

Manifest data is downloaded from Bungie's published mobile content database.
All operations in this module are read-only.
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
import zipfile
from pathlib import Path

import requests
import streamlit as st

BUNGIE_ORIGIN = "https://www.bungie.net"

COMPONENTS = "100,102,200,201,202,205,206,300,301,302,304,305,308,310"

DPS_PERK_WEIGHTS = {
    "bait and switch": 10,
    "reconstruction": 8,
    "envious assassin": 8,
    "fourth time's the charm": 8,
    "fourth times the charm": 8,
    "triple tap": 7,
    "rewind rounds": 8,
    "explosive light": 8,
    "firing line": 7,
    "vorpal weapon": 6,
    "focused fury": 7,
    "precision instrument": 7,
    "cascade point": 7,
    "clown cartridge": 6,
    "auto-loading holster": 6,
    "field prep": 5,
    "surrounded": 6,
    "frenzy": 5,
    "kinetic tremors": 5,
    "reservoir burst": 4,
    "rapid hit": 4,
    "boss spec": 3,
    "adept big ones": 4,
}

def _manifest_db_url(manifest: dict) -> tuple[str, str]:
    paths = manifest.get("mobileWorldContentPaths") or {}
    language = "es"
    relative = paths.get(language) or paths.get("es") or next(iter(paths.values()), None)
    if not relative:
        raise ValueError("Bungie no publicó la ruta del Manifest móvil.")
    version = str(manifest.get("version") or "unknown")
    return BUNGIE_ORIGIN + relative, version


@st.cache_resource(show_spinner=False)
def download_manifest_database(manifest_url: str, version: str, api_key: str) -> str:
    """Download and safely extract the versioned SQLite Manifest once per app process."""
    response = requests.get(
        manifest_url,
        headers={"X-API-Key": api_key},
        timeout=(20, 240),
        stream=True,
    )
    response.raise_for_status()
    folder = Path(tempfile.gettempdir()) / f"destiny2_manifest_{version}"
    folder.mkdir(parents=True, exist_ok=True)
    db_candidates = list(folder.glob("*.content")) + list(folder.glob("*.db"))
    if db_candidates and all(p.stat().st_size > 0 for p in db_candidates):
        return str(db_candidates[0])

    archive_path = folder / "manifest.zip"
    with archive_path.open("wb") as handle:
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            if chunk:
                handle.write(chunk)

    with zipfile.ZipFile(archive_path) as archive:
        candidates = [
            name for name in archive.namelist()
            if name.lower().endswith((".content", ".db", ".sqlite"))
            and "/" not in name and "\\" not in name
        ]
        if not candidates:
            raise ValueError("El ZIP del Manifest no contiene una base SQLite reconocible.")
        member = candidates[0]
        destination = folder / Path(member).name
        with archive.open(member) as src, destination.open("wb") as dst:
            while True:
                chunk = src.read(1024 * 1024)
                if not chunk:
                    break
                dst.write(chunk)
    try:
        archive_path.unlink(missing_ok=True)
    except OSError:
        pass
    return str(destination)


def get_manifest_database(api_key: str, manifest: dict) -> str:
    url, version = _manifest_db_url(manifest)
    return download_manifest_database(url, version, api_key)


def _fetch_definitions(db_path: str, table: str, hashes: set[int]) -> dict[int, dict]:
    if not hashes:
        return {}
    # Table names are internal constants, never user input.
    allowed = {
        "DestinyInventoryItemDefinition",
        "DestinyStatDefinition",
        "DestinyInventoryBucketDefinition",
    }
    if table not in allowed:
        return {}
    result: dict[int, dict] = {}
    connection = sqlite3.connect(db_path)
    try:
        cursor = connection.cursor()
        values = list(hashes)
        for start in range(0, len(values), 400):
            batch = values[start:start + 400]
            placeholders = ",".join("?" for _ in batch)
            query = f"SELECT id, json FROM {table} WHERE id IN ({placeholders})"
            for row_id, raw in cursor.execute(query, batch):
                try:
                    result[int(row_id)] = json.loads(raw)
                except (TypeError, ValueError):
                    continue
    finally:
        connection.close()
    return result


def _as_dict(value) -> dict:
    """Return a mapping only when Bungie's JSON value is actually an object."""
    return value if isinstance(value, dict) else {}


def _component_data(item_components: dict, component_name: str) -> dict:
    component = _as_dict(item_components).get(component_name)
    return _as_dict(_as_dict(component).get("data"))


def _primary_power(item: dict):
    primary = _as_dict(item).get("primaryStat")
    if isinstance(primary, dict):
        return primary.get("value")
    return primary if isinstance(primary, (int, float)) else None


def _stat_value(value):
    if isinstance(value, dict):
        return value.get("value")
    return value if isinstance(value, (int, float)) else None


def _item_instance_details(item_components: dict, instance_id: str) -> dict:
    details = {}
    for component_name in ("instances", "stats", "perks", "sockets", "reusablePlugs", "plugStates"):
        component_data = _component_data(item_components, component_name)
        if instance_id in component_data:
            details[component_name] = component_data[instance_id]
    return details


def _definition_name(definition: dict | None) -> str:
    definition = _as_dict(definition)
    props = _as_dict(definition.get("displayProperties"))
    return props.get("name") or definition.get("itemTypeDisplayName") or ""


def _icon_url(definition: dict | None) -> str:
    definition = _as_dict(definition)
    icon = _as_dict(definition.get("displayProperties")).get("icon") or ""
    if icon.startswith("/"):
        return BUNGIE_ORIGIN + icon
    return icon


def _collect_hashes(profile_response: dict) -> tuple[set[int], set[int], set[int]]:
    item_hashes: set[int] = set()
    stat_hashes: set[int] = set()
    bucket_hashes: set[int] = set()
    components = profile_response.get("itemComponents") or {}
    stats_by_instance = _component_data(components, "stats")
    sockets_by_instance = _component_data(components, "sockets")
    perks_by_instance = _component_data(components, "perks")

    def add_item(item: dict):
        try:
            item_hashes.add(int(item.get("itemHash")))
        except (TypeError, ValueError):
            pass
        try:
            bucket_hashes.add(int(item.get("bucketHash")))
        except (TypeError, ValueError):
            pass
        instance_id = str(item.get("itemInstanceId") or "")
        instance_stats = _as_dict(stats_by_instance.get(instance_id))
        stats = _as_dict(instance_stats.get("stats"))
        for stat_hash in stats:
            try:
                stat_hashes.add(int(stat_hash))
            except (TypeError, ValueError):
                pass
        socket_component = _as_dict(sockets_by_instance.get(instance_id))
        sockets = socket_component.get("sockets") or []
        for socket in sockets:
            if not isinstance(socket, dict):
                continue
            try:
                plug_hash = int(socket.get("plugHash") or 0)
                if plug_hash:
                    item_hashes.add(plug_hash)
            except (TypeError, ValueError):
                pass
        perk_component = _as_dict(perks_by_instance.get(instance_id))
        perks = perk_component.get("perks") or []
        for perk in perks:
            if not isinstance(perk, dict):
                continue
            try:
                perk_hash = int(perk.get("perkHash") or 0)
                if perk_hash:
                    item_hashes.add(perk_hash)
            except (TypeError, ValueError):
                pass

    # Use the same tolerant component reader used by the renderer. Bungie
    # components can be absent for privacy reasons or contain empty data.
    for item in _items(profile_response.get("profileInventory")):
        add_item(item)
    for component_name in ("characterInventories", "characterEquipment"):
        component_map = _character_component_map(profile_response.get(component_name))
        for character_component in component_map.values():
            for item in _items(character_component):
                add_item(item)
    return item_hashes, stat_hashes, bucket_hashes


def _extract_item_rows(
    items: list[dict],
    item_components: dict,
    item_defs: dict[int, dict],
    stat_defs: dict[int, dict],
    bucket_defs: dict[int, dict],
) -> list[dict]:
    rows = []
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            item_hash = int(item.get("itemHash"))
        except (TypeError, ValueError):
            continue
        definition = item_defs.get(item_hash) or {}
        instance_id = str(item.get("itemInstanceId") or "")
        details = _item_instance_details(item_components, instance_id)
        stats_data = _as_dict(_as_dict(details.get("stats")).get("stats"))
        stat_values = []
        for stat_hash, stat_value in stats_data.items():
            try:
                stat_definition = stat_defs.get(int(stat_hash)) or {}
                stat_name = _definition_name(stat_definition) or f"Stat {stat_hash}"
                stat_values.append((stat_name, _stat_value(stat_value)))
            except (TypeError, ValueError):
                continue
        stat_values.sort(key=lambda pair: pair[0])
        socket_rows = []
        for socket in _as_dict(details.get("sockets")).get("sockets") or []:
            if not isinstance(socket, dict):
                continue
            plug_hash = socket.get("plugHash")
            try:
                plug_definition = item_defs.get(int(plug_hash)) or {}
            except (TypeError, ValueError):
                plug_definition = {}
            plug_name = _definition_name(plug_definition)
            if plug_name:
                socket_rows.append(plug_name)
        for perk in _as_dict(details.get("perks")).get("perks") or []:
            if not isinstance(perk, dict):
                continue
            try:
                perk_definition = item_defs.get(int(perk.get("perkHash"))) or {}
            except (TypeError, ValueError):
                perk_definition = {}
            perk_name = _definition_name(perk_definition)
            if perk_name and perk_name not in socket_rows:
                socket_rows.append(perk_name)

        bucket_hash = item.get("bucketHash")
        try:
            bucket_definition = bucket_defs.get(int(bucket_hash)) or {}
        except (TypeError, ValueError):
            bucket_definition = {}
        bucket_name = _definition_name(bucket_definition) or "Otra ranura"
        display = _as_dict(definition.get("displayProperties"))
        equipping_block = _as_dict(definition.get("equippingBlock"))
        power = _primary_power(item)
        rows.append({
            "Nombre": display.get("name") or definition.get("itemTypeDisplayName") or f"Objeto {item_hash}",
            "Icono": _icon_url(definition),
            "Descripción": display.get("description") or "",
            "Tipo": definition.get("itemTypeDisplayName") or "",
            "Arquetipo": definition.get("itemSubType") or "",
            "Ranura": bucket_name,
            "Munición": {1: "Principal", 2: "Especial", 3: "Pesada"}.get(equipping_block.get("ammoType"), "—"),
            "Elemento": {1: "Cinético", 2: "Arco", 3: "Solar", 4: "Vacío", 6: "Estasis", 7: "Filamento", 8: "Prisma"}.get(definition.get("defaultDamageType"), "—"),
            "Poder": power,
            "Equipado": bool(item.get("isEquipped")),
            "Ventajas": " · ".join(socket_rows),
            "Estadísticas": " | ".join(f"{name}: {value}" for name, value in stat_values),
            "Objeto hash": item_hash,
            "Instancia": instance_id or "—",
            "_perk_names": socket_rows,
            "_ammo_type": equipping_block.get("ammoType"),
            "_item_type": definition.get("itemType"),
            "_damage_type": definition.get("defaultDamageType"),
            "_bucket_hash": item.get("bucketHash"),
            "_power": power,
            "_class_type": definition.get("classType"),
        })
    return rows


def _items(component: dict) -> list[dict]:
    """Read inventory items from either a single-component or per-character response."""
    component = _as_dict(component)
    data = component.get("data", component)
    if isinstance(data, dict):
        values = data.get("items") or []
    elif isinstance(data, list):
        values = data
    else:
        values = []
    return [item for item in values if isinstance(item, dict)]


def _character_component_map(component: dict) -> dict:
    """Unwrap Bungie's DictionaryComponentResponse.data keyed by characterId."""
    component = _as_dict(component)
    data = component.get("data", component)
    return _as_dict(data)


def _score_weapon(row: dict) -> tuple[int, list[str]]:
    names = [str(name).casefold() for name in row.get("_perk_names", [])]
    score = 0
    reasons = []
    for perk, weight in DPS_PERK_WEIGHTS.items():
        if any(perk in name for name in names):
            score += weight
            reasons.append(perk.title())
    ammo = row.get("_ammo_type")
    if ammo == 3:
        score += 8
        reasons.append("Arma de munición pesada")
    elif ammo == 2:
        score += 4
        reasons.append("Arma de munición especial")
    if row.get("_item_type") == 3:
        score += 2
    return score, reasons


def build_full_arsenal(profile_response: dict, manifest_db_path: str) -> dict:
    item_components = profile_response.get("itemComponents") or {}
    item_hashes, stat_hashes, bucket_hashes = _collect_hashes(profile_response)
    item_defs = _fetch_definitions(manifest_db_path, "DestinyInventoryItemDefinition", item_hashes)
    stat_defs = _fetch_definitions(manifest_db_path, "DestinyStatDefinition", stat_hashes)
    bucket_defs = _fetch_definitions(manifest_db_path, "DestinyInventoryBucketDefinition", bucket_hashes)

    characters_data = (profile_response.get("characters") or {}).get("data") or {}
    character_inventories = _character_component_map(profile_response.get("characterInventories"))
    character_equipment = _character_component_map(profile_response.get("characterEquipment"))
    class_names = {0: "Titán", 1: "Cazador", 2: "Hechicero"}
    result = {"characters": {}, "vault": [], "vault_total": 0, "total_items": 0}

    for character_id, character in characters_data.items():
        if not isinstance(character, dict):
            continue
        inventory_component = character_inventories.get(str(character_id))
        equipment_component = character_equipment.get(str(character_id))
        inventory_items = _items(inventory_component)
        equipment_items = _items(equipment_component)
        class_name = class_names.get(character.get("classType"), "Personaje")
        equipped = _extract_item_rows(equipment_items, item_components, item_defs, stat_defs, bucket_defs)
        inventory = _extract_item_rows(inventory_items, item_components, item_defs, stat_defs, bucket_defs)
        result["characters"][str(character_id)] = {
            "class_name": class_name,
            "light": character.get("light", "—"),
            "equipped": equipped,
            "inventory": inventory,
            "total": len(equipped) + len(inventory),
            "diagnostics": {
                "equipment_component_present": equipment_component is not None,
                "inventory_component_present": inventory_component is not None,
                "equipment_items_received": len(equipment_items),
                "inventory_items_received": len(inventory_items),
            },
            "subclass": next((r for r in equipped if "subclass" in str(r.get("Tipo", "")).casefold() or "subclass" in str(r.get("Ranura", "")).casefold()), None),
        }

    vault_items = _items(profile_response.get("profileInventory"))
    result["vault"] = _extract_item_rows(vault_items, item_components, item_defs, stat_defs, bucket_defs)
    result["vault_total"] = len(result["vault"])
    result["diagnostics"] = {
        "vault_items_received": len(vault_items),
        "characters_with_equipment": sum(
            1 for data in result["characters"].values()
            if data["diagnostics"]["equipment_items_received"] > 0
        ),
        "characters_with_inventory": sum(
            1 for data in result["characters"].values()
            if data["diagnostics"]["inventory_items_received"] > 0
        ),
    }
    result["total_items"] = result["vault_total"] + sum(c["total"] for c in result["characters"].values())
    result["manifest_version"] = "loaded"
    return result


def weapon_recommendations(arsenal: dict, character_id: str | None = None) -> list[dict]:
    candidates = []
    sources = []
    for cid, character in (arsenal.get("characters") or {}).items():
        if character_id and cid != str(character_id):
            continue
        sources.append((character.get("class_name", "Personaje"), character.get("equipped", []), "Equipado"))
        sources.append((character.get("class_name", "Personaje"), character.get("inventory", []), "Inventario"))
    sources.append(("Bóveda", arsenal.get("vault", []), "Bóveda"))
    seen = set()
    for owner, rows, location in sources:
        for row in rows:
            if row.get("_ammo_type") not in (2, 3):
                continue
            identity = row.get("Instancia")
            if identity in seen:
                continue
            seen.add(identity)
            score, reasons = _score_weapon(row)
            candidates.append({
                "Arma": row.get("Nombre"),
                "Tipo": row.get("Tipo"),
                "Munición": row.get("Munición"),
                "Ventajas": row.get("Ventajas"),
                "Puntuación orientativa": score,
                "Ubicación": f"{owner} · {location}",
                "Motivos": ", ".join(reasons) if reasons else "Sin ventajas DPS reconocidas por el evaluador",
                "Icono": row.get("Icono"),
            })
    candidates.sort(key=lambda item: item["Puntuación orientativa"], reverse=True)
    return candidates[:20]


def power_upgrade_recommendations(arsenal: dict, character_id: str) -> list[dict]:
    """Compare each character's equipped item with higher-power owned alternatives."""
    character = (arsenal.get("characters") or {}).get(str(character_id))
    if not character:
        return []
    class_name = character.get("class_name", "Personaje")
    class_type = {"Titán": 0, "Cazador": 1, "Hechicero": 2}.get(class_name)
    equipped = character.get("equipped", [])
    candidates = []
    for row in character.get("inventory", []):
        candidates.append((row, f"{class_name} · Inventario"))
    for row in arsenal.get("vault", []):
        item_class = row.get("_class_type", 0)
        if class_type is None or item_class in (0, class_type):
            candidates.append((row, "Bóveda"))
    best_equipped: dict[str, dict] = {}
    for row in equipped:
        bucket = str(row.get("_bucket_hash") or row.get("Ranura") or "")
        power = row.get("_power")
        if power is None:
            continue
        current = best_equipped.get(bucket)
        if current is None or int(power) > int(current.get("_power") or 0):
            best_equipped[bucket] = row

    recommendations = []
    seen = set()
    for row, source in candidates:
        bucket = str(row.get("_bucket_hash") or row.get("Ranura") or "")
        current = best_equipped.get(bucket)
        new_power = row.get("_power")
        old_power = (current or {}).get("_power")
        if not current or new_power is None or old_power is None:
            continue
        try:
            gain = int(new_power) - int(old_power)
        except (TypeError, ValueError):
            continue
        instance = row.get("Instancia")
        if gain <= 0 or not instance or instance in seen:
            continue
        seen.add(instance)
        recommendations.append({
            "Ranura": row.get("Ranura"),
            "Objeto actual": current.get("Nombre"),
            "Poder actual": old_power,
            "Mejora disponible": row.get("Nombre"),
            "Poder disponible": new_power,
            "Ganancia": f"+{gain}",
            "Ubicación": source,
            "Ventajas": row.get("Ventajas"),
            "Icono": row.get("Icono"),
            "_gain": gain,
        })
    recommendations.sort(key=lambda item: item["_gain"], reverse=True)
    return [{k: v for k, v in row.items() if not k.startswith("_")} for row in recommendations]
