# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cultivos y suelos conocidos, con el coeficiente de cultivo (kc) típico de la FAO.

El kc es el de la fase media del cultivo (FAO-56, tabla 12), redondeado. Es un
valor de partida: el admin puede poner el que prefiera en cada parcela. El
modelo de predicción de riego usa `crop`, `soil_type`, `kc` e `indoor_cover`.
"""

# slug -> (nombre para mostrar, kc por defecto)
CULTIVOS: dict[str, tuple[str, float]] = {
    "aguacate": ("Aguacate", 0.85),
    "chirimoyo": ("Chirimoyo", 0.85),
    "mango": ("Mango", 0.85),
    "olivo": ("Olivo", 0.65),
    "almendro": ("Almendro", 0.90),
    "maiz": ("Maíz", 1.20),
    "tomate": ("Tomate", 1.15),
    "cereal": ("Cereal (tierra labrada)", 1.15),
    "otro": ("Otro", 0.85),
}

SUELOS: dict[str, str] = {
    "arenoso": "Arenoso",
    "franco_arenoso": "Franco arenoso",
    "franco": "Franco",
    "franco_arcilloso": "Franco arcilloso",
    "arcilloso": "Arcilloso",
}

CULTIVO_POR_DEFECTO = "aguacate"
SUELO_POR_DEFECTO = "franco_arenoso"
KC_POR_DEFECTO = 0.85


def kc_de(cultivo: str) -> float:
    """kc típico del cultivo (o el general si no se conoce)."""
    return CULTIVOS.get(cultivo, ("", KC_POR_DEFECTO))[1]
