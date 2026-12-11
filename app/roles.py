"""v10.2.0 « HABILITATION » — Matrice d'habilitation par rôle (RBAC).

Avant v10.2.0, un nouvel utilisateur était créé SANS aucune permission : le rôle
n'était qu'une étiquette et chaque module devait être accordé à la main (via
POST /api/admin/permissions/{username}). Résultat : tout nouveau compte voyait
« Accès refusé » partout.

Désormais, chaque rôle possède un PROFIL D'HABILITATION par défaut, appliqué
automatiquement :
  - à la création de l'utilisateur (POST /api/utilisateurs) ;
  - au changement de rôle (PATCH /api/utilisateurs/{id}) ;
  - sur demande explicite (POST /api/admin/role-profile/{username}) — utile pour
    réinitialiser un compte existant créé avant v10.2.0.

L'ADMINISTRATEUR conserve toujours la possibilité d'AFFINER manuellement les
permissions d'un utilisateur via POST /api/admin/permissions/{username} :
le profil du rôle est une BASE, pas une prison.

Sémantique :
  FULL = voir + créer + modifier + supprimer
  READ = voir uniquement
  NONE = module totalement refusé (aucune ligne utile en base)
"""

from .config import Config

# Niveaux d'habilitation : (can_view, can_create, can_edit, can_delete)
FULL = (1, 1, 1, 1)
READ = (1, 0, 0, 0)
NONE = (0, 0, 0, 0)

_LEVEL_LABEL = {FULL: "TOTALE", READ: "LECTURE SEULE", NONE: "REFUSÉE"}

# Matrice déclarée par la Direction (v10.2.0). Tout module absent d'un rôle
# vaut NONE (totalement refusé).
_ROLE_MATRIX_RAW: dict[str, dict[str, tuple]] = {
    "ADMIN": {m: FULL for m in Config.MODULES},
    "DIRECTION": {
        "dashboard": FULL,      # Direction Générale
        "finance": FULL,        # Finance
        "gouvernance": FULL,    # Gouvernance
        "i5": FULL,             # Industrie 5.0
        "admin": NONE,          # Administration : totalement refusée
    },
    "ACHATS": {
        "achats": FULL,         # Service Approvisionnements
        "stocks": READ,         # Service GDS
    },
    "COMMERCIAL": {
        "ventes": FULL,         # Service Commercial
        "achats": READ,         # Service Approvisionnements
        "stocks": READ,         # Service GDS
    },
    "MAGASINIER": {
        "stocks": FULL,         # Service GDS
        "achats": READ,         # Service Approvisionnements
    },
    "PRODUCTION": {
        "production": FULL,     # Service Opérations Méthodes Production
        "equipements": READ,    # Service Gestion d'Actifs
        "stocks": READ,         # Service GDS
        "qms": READ,            # Service MQHSE
    },
    "MAINTENANCE": {
        "equipements": FULL,    # Service Gestion d'Actifs
        "i5": FULL,             # Industrie 5.0 (pont terrain, machines)
        "production": READ,     # Service Opérations Méthodes Production
        "stocks": READ,         # Service GDS
        "qms": READ,            # Service MQHSE
    },
    "MQHSE": {
        "qms": FULL,            # Service MQHSE
        "i5": FULL,             # Industrie 5.0
        "production": READ,     # Service Opérations Méthodes Production
        "equipements": READ,    # Service Gestion d'Actifs
        "stocks": READ,         # Service GDS
    },
}


# Niveau par défaut des modules NON listés pour un rôle :
#   DIRECTION : lecture seule sur tout le reste (cf. consigne Direction)
#   ADMIN     : tout est listé explicitement
#   autres    : tout module hors périmètre est totalement refusé
_ROLE_DEFAULT_LEVEL: dict[str, tuple] = {
    "ADMIN": FULL,
    "DIRECTION": READ,
}


def _complete(matrix: dict[str, tuple], default: tuple) -> dict[str, tuple]:
    """Complète le profil : tout module non listé prend le niveau par défaut du rôle."""
    return {m: matrix.get(m, default) for m in Config.MODULES}


ROLE_MATRIX: dict[str, dict[str, tuple]] = {
    role: _complete(mods, _ROLE_DEFAULT_LEVEL.get(role, NONE))
    for role, mods in _ROLE_MATRIX_RAW.items()
}


def module_perms(role: str, module: str) -> tuple:
    """Renvoie (can_view, can_create, can_edit, can_delete) pour un rôle/module."""
    return ROLE_MATRIX.get(role, {}).get(module, NONE)


def profile(role: str) -> dict[str, dict[str, int]]:
    """Profil complet d'un rôle : {module: {can_view, can_create, can_edit, can_delete}}.
    Les modules totalement refusés NE SONT PAS écrits en base (absence = refus)."""
    return {
        m: {"can_view": v, "can_create": c, "can_edit": e, "can_delete": d}
        for m, (v, c, e, d) in ROLE_MATRIX.get(role, {}).items()
        if (v, c, e, d) != NONE
    }


def apply_role_profile(db, username: str, role: str) -> int:
    """(Ré)applique le profil d'habilitation du rôle à un utilisateur.
    Remplacement intégral : les permissions personnalisées antérieures sont
    écrasées — c'est le comportement attendu d'une (ré)initialisation.
    Ré-entrant : peut être appelé à l'intérieur d'une db.transaction() existante.
    Retourne le nombre de modules accordés."""
    prof = profile(role)
    with db.transaction():
        db.execute("DELETE FROM user_permissions WHERE username=?", (username,))
        for module, p in prof.items():
            db.execute(
                "INSERT INTO user_permissions (username, module, can_view, can_create, can_edit, can_delete) "
                "VALUES (?,?,?,?,?,?)",
                (username, module, p["can_view"], p["can_create"], p["can_edit"], p["can_delete"]),
            )
    return len(prof)


def describe() -> dict:
    """Description lisible de la matrice (pour GET /admin/role-profiles et l'UI)."""
    from .models import MODULE_LABELS
    labels = dict(MODULE_LABELS)
    out = {}
    for role, mods in ROLE_MATRIX.items():
        out[role] = {
            m: {"label": labels.get(m, m), "niveau": _LEVEL_LABEL.get(perms, str(perms)),
                "can_view": perms[0], "can_create": perms[1], "can_edit": perms[2], "can_delete": perms[3]}
            for m, perms in mods.items()
        }
    return out
