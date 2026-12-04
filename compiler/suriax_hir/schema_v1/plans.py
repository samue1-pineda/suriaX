"""El plan de recorrido, derivado del esquema, y el recorrido mismo."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple
from ..schema import Schema, hir_schema
from .versions import TYPE_FIELDS


# --------------------------------------------------------------------------- #
# el plan de recorrido, derivado del esquema
# --------------------------------------------------------------------------- #

# paso: ("type", campo_indice, campo_inline, repetido)
#     | ("child", campo, "single" | "repeated" | "map")
_Step = tuple


_plans: Optional[Dict[str, List[_Step]]] = None


def _build_plans(esquema: Schema) -> Dict[str, List[_Step]]:
    """Para cada mensaje que PUEDE contener un campo de tipo: qué visitar y en
    qué orden. Los demás (``Type``, ``SymbolTable``, ``Literal``...) no tienen
    plan y el recorrido no baja por ellos."""
    # punto fijo: un mensaje es relevante si tiene campos de tipo o un hijo
    # relevante
    relevantes = set(TYPE_FIELDS)
    cambio = True
    while cambio:
        cambio = False
        for nombre, msg in esquema.messages.items():
            if nombre in relevantes:
                continue
            if any(f.type in relevantes for f in msg.fields.values()):
                relevantes.add(nombre)
                cambio = True

    planes: Dict[str, List[_Step]] = {}
    for nombre in relevantes:
        msg = esquema.messages[nombre]
        pasos: List[Tuple[int, _Step]] = []
        de_tipo = set()
        for id_campo, inline, repetido in TYPE_FIELDS.get(nombre, ()):
            orden = min(msg.fields[id_campo].number, msg.fields[inline].number)
            pasos.append((orden, ("type", id_campo, inline, repetido)))
            de_tipo.update((id_campo, inline))
        for campo in msg.fields.values():
            if campo.name in de_tipo or campo.type not in relevantes:
                continue
            forma = ("map" if campo.is_map
                     else "repeated" if campo.repeated else "single")
            pasos.append((campo.number, ("child", campo.name, forma)))
        planes[nombre] = [paso for _, paso in sorted(pasos, key=lambda p: p[0])]
    return planes


def _plan(nombre: str) -> Optional[List[_Step]]:
    global _plans
    if _plans is None:
        _plans = _build_plans(hir_schema())
    return _plans.get(nombre)


def _recorrer(msg, visitar_tipo) -> None:
    """Recorre ``msg`` en el orden del plan y llama a ``visitar_tipo(msg,
    campo_indice, campo_inline, repetido)`` en cada campo de tipo."""
    # '_desc' es el descriptor del mensaje en 'wire.py' (mismo paquete): la
    # clase de mensaje no expone su nombre de otra forma barata.
    plan = _plan(msg._desc.name)
    if plan is None:
        return
    for paso in plan:
        if paso[0] == "type":
            visitar_tipo(msg, paso[1], paso[2], paso[3])
            continue
        _, campo, forma = paso
        if forma == "single":
            if msg.HasField(campo):
                _recorrer(getattr(msg, campo), visitar_tipo)
        elif forma == "repeated":
            for hijo in getattr(msg, campo):
                _recorrer(hijo, visitar_tipo)
        else:
            for clave in sorted(getattr(msg, campo)):
                _recorrer(getattr(msg, campo)[clave], visitar_tipo)
