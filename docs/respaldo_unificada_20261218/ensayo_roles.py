"""Preflight de un plan de identidades. Solo metadatos, sin claves ni acceso a red."""
from itertools import permutations

import pytest

PERFILES = {
    "lector": {"drive.readonly"},
    "depositante": {"depositar_artefactos"},
    "publicador": {"solicitar_promocion"},
    "pull": {"sincronizar"},
    "autoridad": {"firmar_promocion"},
}


def revisar(plan):
    if set(plan) != set(PERFILES):
        raise ValueError("roles incompletos")
    sujetos = set()
    for rol, permisos in PERFILES.items():
        sujeto, efectivos = plan[rol]
        identidad = sujeto.strip().casefold()
        if not identidad or identidad in sujetos or efectivos != permisos:
            raise ValueError(rol)
        sujetos.add(identidad)


def modelo():
    return {rol: (rol, permisos.copy()) for rol, permisos in PERFILES.items()}


def test_aislados():
    revisar(modelo())


@pytest.mark.parametrize("a,b", list(permutations(PERFILES, 2)))
def test_misma_identidad(a, b):
    plan = modelo()
    plan[b] = (" " + a.upper(), plan[b][1])
    with pytest.raises(ValueError):
        revisar(plan)


@pytest.mark.parametrize("a,b", list(permutations(PERFILES, 2)))
def test_exceso(a, b):
    plan = modelo()
    plan[a][1].update(plan[b][1])
    with pytest.raises(ValueError):
        revisar(plan)
