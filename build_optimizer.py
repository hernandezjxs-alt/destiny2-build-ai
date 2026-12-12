"""Explainable Destiny 2 build and Power analysis.

This module is deliberately read-only. Scores are ranking heuristics, not a
simulation of in-game damage or a claim of mathematically optimal DPS.
"""
from __future__ import annotations

from itertools import product
from math import floor
from typing import Any

# Destiny inventory bucket hashes for the eight equipment slots used by Power.
POWER_BUCKETS = {
    3448274439: "Casco",
    3551918588: "Brazos",
    14239492: "Pecho",
    20886954: "Piernas",
    1585787867: "Objeto de clase",
    1498876634: "Arma cinética",
    2465295065: "Arma energética",
    953998645: "Arma pesada",
}
ARMOR_STATS = (
    "Movilidad", "Resiliencia", "Recuperación",
    "Disciplina", "Intelecto", "Fuerza",
)
CLASS_TYPES = {"Titán": 0, "Cazador": 1, "Hechicero": 2}

# Weights are deliberately conservative and inspectable. Bungie's live sandbox,
# boss health gates, encounter mechanics and player execution are not simulated.
PERK_WEIGHTS = {
    "bait and switch": {"burst": 9, "sustained": 10, "precision": 9},
    "explosive light": {"burst": 10, "sustained": 7, "precision": 7},
    "vorpal weapon": {"burst": 7, "sustained": 7, "precision": 7},
    "focused fury": {"burst": 6, "sustained": 9, "precision": 9},
    "precision instrument": {"burst": 6, "sustained": 8, "precision": 10},
    "firing line": {"burst": 6, "sustained": 8, "precision": 8},
    "surrounded": {"burst": 7, "sustained": 7, "precision": 5},
    "frenzy": {"burst": 5, "sustained": 8, "precision": 6},
    "reconstruction": {"burst": 7, "sustained": 9, "precision": 7},
    "envious assassin": {"burst": 9, "sustained": 7, "precision": 6},
    "fourth time's the charm": {"burst": 6, "sustained": 9, "precision": 10},
    "fourth times the charm": {"burst": 6, "sustained": 9, "precision": 10},
    "triple tap": {"burst": 5, "sustained": 8, "precision": 9},
    "rewind rounds": {"burst": 6, "sustained": 9, "precision": 8},
    "clown cartridge": {"burst": 8, "sustained": 7, "precision": 6},
    "cascade point": {"burst": 10, "sustained": 6, "precision": 5},
    "auto-loading holster": {"burst": 8, "sustained": 7, "precision": 6},
    "field prep": {"burst": 5, "sustained": 8, "precision": 6},
    "rapid hit": {"burst": 5, "sustained": 8, "precision": 9},
    "kinetic tremors": {"burst": 5, "sustained": 7, "precision": 6},
}
ENCOUNTER_LABELS = {
    "burst": "Ventana corta / daño explosivo",
    "sustained": "Fase larga / daño sostenido",
    "precision": "Jefe con punto crítico / precisión",
}


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _perk_names(row: dict) -> list[str]:
    values = row.get("_perk_names") or str(row.get("Ventajas") or "").split(" · ")
    return [str(v).casefold() for v in values if v]


def score_weapon(row: dict, encounter: str = "sustained") -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []
    for perk, weights in PERK_WEIGHTS.items():
        if any(perk in name for name in _perk_names(row)):
            score += weights.get(encounter, weights["sustained"])
            reasons.append(perk.title())
    ammo = row.get("_ammo_type")
    if ammo == 3:
        score += 5
        reasons.append("Munición pesada")
    elif ammo == 2:
        score += 2
        reasons.append("Munición especial")
    if row.get("_item_type") == 3:
        score += 1
    return score, reasons


def _all_character_items(character: dict) -> list[dict]:
    return list(character.get("equipped") or []) + list(character.get("inventory") or [])


def _eligible_vault_items(arsenal: dict, class_name: str) -> list[dict]:
    class_type = CLASS_TYPES.get(class_name)
    rows = []
    for row in arsenal.get("vault") or []:
        item_class = row.get("_class_type")
        # classType 3 is universal; 0/1/2 are class-specific.
        if item_class in (None, 3) or class_type is None or item_class == class_type:
            rows.append(row)
    return rows


def power_analysis(arsenal: dict, character_id: str) -> dict:
    """Estimate gear-only Power from the best owned item in each of 8 slots.

    Artifact bonus is intentionally excluded because it is account progression,
    not a gear slot. The result is an estimate, not Bungie's authoritative value.
    """
    character = (arsenal.get("characters") or {}).get(str(character_id))
    if not character:
        return {"available": False, "reason": "No se encontró el personaje."}

    owned = _all_character_items(character) + _eligible_vault_items(
        arsenal, character.get("class_name", "")
    )
    best: dict[int, dict] = {}
    equipped: dict[int, dict] = {}
    for row in owned:
        bucket = _number(row.get("_bucket_hash"))
        power = _number(row.get("_power", row.get("Poder")))
        if bucket is None or power is None:
            continue
        bucket = int(bucket)
        if bucket not in POWER_BUCKETS:
            continue
        if bucket not in best or power > (_number(best[bucket].get("_power", best[bucket].get("Poder"))) or -1):
            best[bucket] = row
        if row.get("Equipado") or row in (character.get("equipped") or []):
            if bucket not in equipped or power > (_number(equipped[bucket].get("_power", equipped[bucket].get("Poder"))) or -1):
                equipped[bucket] = row

    slot_values = []
    equipped_values = []
    details = []
    for bucket, label in POWER_BUCKETS.items():
        best_row = best.get(bucket)
        equipped_row = equipped.get(bucket)
        best_power = _number((best_row or {}).get("_power", (best_row or {}).get("Poder")))
        equipped_power = _number((equipped_row or {}).get("_power", (equipped_row or {}).get("Poder")))
        if best_power is not None:
            slot_values.append(best_power)
        if equipped_power is not None:
            equipped_values.append(equipped_power)
        details.append({
            "Ranura": label,
            "Poder equipado": equipped_power,
            "Máximo disponible": best_power,
            "Mejora": (best_power - equipped_power) if best_power is not None and equipped_power is not None else None,
            "Mejor pieza": (best_row or {}).get("Nombre", "—"),
            "Ubicación": "Bóveda" if best_row in (arsenal.get("vault") or []) else "Personaje",
        })

    if len(slot_values) != 8:
        return {
            "available": False,
            "reason": f"Se pudieron identificar {len(slot_values)} de 8 ranuras de Poder. Revisa que Bungie entregue el inventario completo.",
            "slots": details,
            "slots_found": len(slot_values),
        }
    gear_max = floor(sum(slot_values) / 8)
    equipped_average = floor(sum(equipped_values) / 8) if len(equipped_values) == 8 else None
    return {
        "available": True,
        "gear_max_estimate": gear_max,
        "equipped_gear_estimate": equipped_average,
        "potential_gain": gear_max - equipped_average if equipped_average is not None else None,
        "slots_found": len(slot_values),
        "slots": details,
        "artifact_bonus_included": False,
        "method": "Promedio entero de la mejor pieza propia por cada una de las ocho ranuras.",
    }


def _weapon_pool(arsenal: dict, character_id: str) -> list[dict]:
    character = (arsenal.get("characters") or {}).get(str(character_id))
    if not character:
        return []
    rows = _all_character_items(character) + _eligible_vault_items(
        arsenal, character.get("class_name", "")
    )
    seen = set()
    result = []
    for row in rows:
        if row.get("_ammo_type") not in (1, 2, 3):
            continue
        identity = row.get("Instancia") or (row.get("Objeto hash"), row.get("Nombre"))
        if identity in seen:
            continue
        seen.add(identity)
        result.append(row)
    return result


def recommend_loadouts(
    arsenal: dict,
    character_id: str,
    encounter: str = "sustained",
    top_n: int = 5,
) -> list[dict]:
    """Rank practical weapon trios; no damage numbers are fabricated."""
    pool = _weapon_pool(arsenal, character_id)
    slots = {}
    for ammo in (1, 2, 3):
        candidates = []
        for row in pool:
            if row.get("_ammo_type") != ammo:
                continue
            score, reasons = score_weapon(row, encounter)
            candidates.append((score, row, reasons))
        candidates.sort(key=lambda item: item[0], reverse=True)
        slots[ammo] = candidates[:8]

    if not all(slots.values()):
        return []

    combos = []
    for trio in product(slots[1], slots[2], slots[3]):
        scores = [x[0] for x in trio]
        total = sum(scores)
        # Prefer a usable heavy weapon and avoid duplicate weapon instances.
        if len({x[1].get("Instancia") for x in trio}) < 3:
            continue
        combos.append((total, trio))
    combos.sort(key=lambda entry: entry[0], reverse=True)

    output = []
    seen = set()
    for total, trio in combos:
        names = tuple(x[1].get("Nombre") for x in trio)
        if names in seen:
            continue
        seen.add(names)
        weapons = []
        explanations = []
        for ammo, (score, row, reasons) in zip((1, 2, 3), trio):
            weapons.append({
                "Munición": {1: "Principal", 2: "Especial", 3: "Pesada"}[ammo],
                "Arma": row.get("Nombre"),
                "Ventajas": row.get("Ventajas") or "No disponibles",
                "Puntuación": score,
                "Origen": "Bóveda" if row in (arsenal.get("vault") or []) else "Personaje",
            })
            explanations.extend(reasons)
        output.append({
            "Puntuación orientativa": total,
            "Armas": weapons,
            "Sinergias detectadas": sorted(set(explanations)),
            "Contexto": ENCOUNTER_LABELS.get(encounter, ENCOUNTER_LABELS["sustained"]),
        })
        if len(output) >= max(1, min(int(top_n), 10)):
            break
    return output


def recommend_armor_set(
    arsenal: dict,
    character_id: str,
    priority_stats: list[str] | None = None,
) -> dict:
    """Choose one owned armor piece per armor slot using visible base stats."""
    character = (arsenal.get("characters") or {}).get(str(character_id))
    if not character:
        return {"available": False, "reason": "No se encontró el personaje."}
    priorities = [s for s in (priority_stats or ["Resiliencia", "Disciplina"]) if s in ARMOR_STATS]
    if not priorities:
        priorities = ["Resiliencia", "Disciplina"]
    armor_buckets = {
        3448274439: "Casco", 3551918588: "Brazos", 14239492: "Pecho",
        20886954: "Piernas", 1585787867: "Objeto de clase",
    }
    rows = _all_character_items(character) + _eligible_vault_items(
        arsenal, character.get("class_name", "")
    )
    grouped: dict[int, list[dict]] = {bucket: [] for bucket in armor_buckets}
    for row in rows:
        bucket = _number(row.get("_bucket_hash"))
        if bucket is None or int(bucket) not in grouped:
            continue
        # Only accept armor-like items; a class item can have no stat totals.
        item_type = str(row.get("Tipo") or "").casefold()
        if "armadura" not in item_type and int(bucket) != 1585787867:
            continue
        grouped[int(bucket)].append(row)

    if any(not grouped[bucket] for bucket in armor_buckets):
        missing = [armor_buckets[b] for b in armor_buckets if not grouped[b]]
        return {"available": False, "reason": "Faltan piezas para completar el set: " + ", ".join(missing)}

    def stats_for(row: dict) -> dict:
        stats = {name: 0 for name in ARMOR_STATS}
        for part in str(row.get("Estadísticas") or "").split(" | "):
            if ": " not in part:
                continue
            name, raw = part.rsplit(": ", 1)
            value = _number(raw)
            if name in stats and value is not None:
                stats[name] = int(value)
        return stats

    # Keep the candidate space bounded: best 8 per slot by weighted priority.
    for bucket, candidates in grouped.items():
        candidates.sort(
            key=lambda row: sum(stats_for(row)[stat] for stat in priorities),
            reverse=True,
        )
        grouped[bucket] = candidates[:8]

    best_set = None
    best_score = -1
    bucket_order = list(armor_buckets)
    for combination in product(*(grouped[bucket] for bucket in bucket_order)):
        instances = [row.get("Instancia") for row in combination]
        if len(set(instances)) < len(instances):
            continue
        totals = {name: 0 for name in ARMOR_STATS}
        for row in combination:
            for name, value in stats_for(row).items():
                totals[name] += value
        # Priority order is weighted; remaining stats break ties.
        score = sum(totals[stat] * (len(priorities) - i + 1) for i, stat in enumerate(priorities))
        score += sum(totals.values()) / 1000
        if score > best_score:
            best_score = score
            best_set = (combination, totals)

    if not best_set:
        return {"available": False, "reason": "No se pudo construir un conjunto sin duplicar piezas."}
    combination, totals = best_set
    pieces = []
    for row in combination:
        pieces.append({
            "Ranura": row.get("Ranura"),
            "Pieza": row.get("Nombre"),
            "Estadísticas": row.get("Estadísticas"),
            "Ubicación": "Bóveda" if row in (arsenal.get("vault") or []) else "Personaje",
            "Instancia": row.get("Instancia"),
        })
    return {
        "available": True,
        "priority_stats": priorities,
        "pieces": pieces,
        "totals": totals,
        "tiers": {name: value // 10 for name, value in totals.items()},
        "note": "Optimización de estadísticas base visibles; no aplica mods ni calcula cooldowns del sandbox actual.",
    }


def armor_stat_summary(character: dict) -> dict:
    totals = {stat: 0 for stat in ARMOR_STATS}
    pieces = 0
    for row in character.get("equipped") or []:
        if "armadura" not in str(row.get("Tipo") or "").casefold():
            continue
        pieces += 1
        raw = str(row.get("Estadísticas") or "")
        for part in raw.split(" | "):
            if ": " not in part:
                continue
            name, value = part.rsplit(": ", 1)
            number = _number(value)
            if number is not None and name in totals:
                totals[name] += int(number)
    return {"pieces": pieces, "totals": totals}


def analyst_summary(power: dict, builds: list[dict], character: dict) -> list[str]:
    """Deterministic Spanish analyst: observations grounded only in available data."""
    notes = []
    if power.get("available"):
        notes.append(
            f"Poder de equipo estimado: {power['gear_max_estimate']}. "
            "No incluye el bonus del artefacto."
        )
        if power.get("potential_gain", 0) > 0:
            notes.append(
                f"Hay una mejora teórica de hasta {power['potential_gain']} puntos en el promedio de equipo "
                "si se utilizan las mejores piezas identificadas."
            )
        elif power.get("potential_gain") == 0:
            notes.append("El equipo equipado ya coincide con el máximo estimado disponible por ranura.")
    else:
        notes.append(power.get("reason", "No hay datos suficientes para estimar el Poder."))

    stats = armor_stat_summary(character)
    if stats["pieces"]:
        ranked = sorted(stats["totals"].items(), key=lambda pair: pair[1], reverse=True)
        notes.append(
            "Estadísticas base de armadura: "
            + ", ".join(f"{name} {value}" for name, value in ranked if value)
            + ". Los tiers y el cooldown final dependen de las reglas actuales del juego."
        )
    if builds:
        best = builds[0]
        notes.append(
            f"La combinación mejor puntuada para {best['Contexto'].lower()} es "
            + " / ".join(item["Arma"] for item in best["Armas"])
            + ". Es una clasificación por perks y munición, no una medición real de DPS."
        )
    else:
        notes.append(
            "No se pudo formar una combinación completa de armas principal, especial y pesada; "
            "comprueba si Bungie entregó esas ranuras."
        )
    notes.append(
        "No se recomiendan cambios automáticos de equipamiento ni transferencias. "
        "Cada acción futura deberá mostrar una vista previa y requerir aprobación."
    )
    return notes
