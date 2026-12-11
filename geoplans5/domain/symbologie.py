"""Couleurs par défaut des réseaux (NF P98-332), modifiables par exploitant.

Les sources ne s'accordent pas sur certains cas (feux tricolores, éclairage) :
ces valeurs ne sont qu'un défaut, l'utilisateur les change dans le projet.
"""
RESEAUX: dict[str, tuple[str, str]] = {
    # clé: (libellé, couleur)
    "ELECTRICITE": ("Électricité, éclairage", "#E00000"),
    "GAZ": ("Gaz, hydrocarbures", "#FFCC00"),
    "TELECOM": ("Communications électroniques", "#009900"),
    "EAU_POTABLE": ("Eau potable", "#0070C0"),
    "ASSAINISSEMENT": ("Assainissement, eaux pluviales", "#8B4513"),
    "CHALEUR": ("Chauffage et climatisation", "#7030A0"),
    "AUTRE": ("Autre ou multi-réseaux", "#808080"),
}


def couleur_reseau(type_reseau: str, couleur_perso: str | None = None) -> str:
    if couleur_perso:
        return couleur_perso
    return RESEAUX.get(type_reseau, RESEAUX["AUTRE"])[1]
