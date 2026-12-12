import unittest

from build_optimizer import power_analysis, recommend_armor_set, recommend_loadouts, score_weapon

BUCKETS = [
    3448274439, 3551918588, 14239492, 20886954,
    1585787867, 1498876634, 2465295065, 953998645,
]


class BuildOptimizerTests(unittest.TestCase):
    def test_power_estimate_uses_eight_slots_and_vault_best(self):
        equipped = [
            {"_bucket_hash": bucket, "_power": 2000, "Poder": 2000,
             "Nombre": f"Actual {bucket}", "Equipado": True}
            for bucket in BUCKETS
        ]
        vault = [
            {"_bucket_hash": bucket, "_power": 2010, "Poder": 2010,
             "Nombre": f"Vault {bucket}", "_class_type": 3}
            for bucket in BUCKETS
        ]
        arsenal = {
            "characters": {
                "char": {
                    "class_name": "Hechicero",
                    "equipped": equipped,
                    "inventory": [],
                }
            },
            "vault": vault,
        }
        result = power_analysis(arsenal, "char")
        self.assertTrue(result["available"])
        self.assertEqual(result["slots_found"], 8)
        self.assertEqual(result["gear_max_estimate"], 2010)
        self.assertEqual(result["equipped_gear_estimate"], 2000)
        self.assertEqual(result["potential_gain"], 10)

    def test_power_estimate_does_not_invent_missing_slots(self):
        arsenal = {
            "characters": {
                "char": {
                    "class_name": "Titán",
                    "equipped": [{"_bucket_hash": BUCKETS[0], "_power": 100}],
                    "inventory": [],
                }
            },
            "vault": [],
        }
        result = power_analysis(arsenal, "char")
        self.assertFalse(result["available"])
        self.assertEqual(result["slots_found"], 1)

    def test_weapon_score_uses_encounter_profile(self):
        weapon = {"_ammo_type": 3, "_perk_names": ["Explosive Light"]}
        burst, _ = score_weapon(weapon, "burst")
        sustained, _ = score_weapon(weapon, "sustained")
        self.assertGreater(burst, sustained)

    def test_armor_optimizer_selects_five_slots_and_reports_tiers(self):
        armor_buckets = [3448274439, 3551918588, 14239492, 20886954, 1585787867]
        armor = [
            {
                "_bucket_hash": bucket,
                "_class_type": 3,
                "Instancia": f"armor-{bucket}",
                "Nombre": f"Armor {bucket}",
                "Tipo": "Armadura",
                "Ranura": "Armadura",
                "Estadísticas": "Resiliencia: 20 | Disciplina: 10",
            }
            for bucket in armor_buckets
        ]
        arsenal = {
            "characters": {
                "char": {
                    "class_name": "Titán",
                    "equipped": armor,
                    "inventory": [],
                }
            },
            "vault": [],
        }
        result = recommend_armor_set(arsenal, "char", ["Resiliencia"])
        self.assertTrue(result["available"])
        self.assertEqual(len(result["pieces"]), 5)
        self.assertEqual(result["totals"]["Resiliencia"], 100)
        self.assertEqual(result["tiers"]["Resiliencia"], 10)

    def test_loadout_requires_all_three_ammo_slots(self):
        arsenal = {
            "characters": {
                "char": {
                    "class_name": "Cazador",
                    "equipped": [
                        {"Instancia": "a", "Nombre": "Primary", "_ammo_type": 1},
                        {"Instancia": "b", "Nombre": "Special", "_ammo_type": 2},
                        {"Instancia": "c", "Nombre": "Heavy", "_ammo_type": 3},
                    ],
                    "inventory": [],
                }
            },
            "vault": [],
        }
        builds = recommend_loadouts(arsenal, "char")
        self.assertEqual(len(builds), 1)
        self.assertEqual(len(builds[0]["Armas"]), 3)


if __name__ == "__main__":
    unittest.main()
