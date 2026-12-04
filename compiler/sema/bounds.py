"""Resuelve las cotas escritas de los parámetros de tipo (``<T: Ord + Contrato>``).

Una cota nombra un trait de este archivo o un concepto nativo
(``NATIVE_CONCEPTS``). Que un tipo cumpla la cota lo decide la resolución.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Tuple

try:
    from compiler.errors import SemanticError
except ImportError:  # pragma: no cover - ejecucion directa
    import SemanticError  # type: ignore

#: los conceptos nativos, en el orden en que se listan en los mensajes
NATIVE_CONCEPTS = ("Eq", "Ord", "Hash", "Print")

CONCEPT = "concept"
TRAIT = "trait"


@dataclass(frozen=True, slots=True)
class BoundRef:
    """Una cota resuelta: el concepto (``"Ord"``) o el nombre canónico del
    trait (``"geom.Forma"``)."""
    kind: str
    name: str

    @property
    def written(self) -> str:
        """Cómo se escribe en el fuente (sin la unidad)."""
        return self.name.rsplit(".", 1)[-1]


def bounds_text(refs: Iterable[BoundRef]) -> str:
    """``Ord + Forma``: cómo se leen en una firma."""
    return " + ".join(r.written for r in refs)


def resolve(declared: Dict[str, list], params: List[str], ctx, owner: str,
            reported: set) -> Dict[str, Tuple[BoundRef, ...]]:
    """Resuelve ``declared`` (``{parámetro: [ast.TypeBound, ...]}``) a ``{parámetro: (BoundRef, ...)}``.

    Una cota que no nombra un trait de este archivo ni un concepto es
    ``SEM021``, una vez por cota escrita: ``reported`` guarda las ya dichas,
    porque las de un ``@impl Tipo<T: X>`` viajan en cada uno de sus métodos.
    """
    resolved: Dict[str, Tuple[BoundRef, ...]] = {}
    for param in params:
        refs: List[BoundRef] = []
        for bound in declared.get(param, ()):
            ref = _resolve_one(bound, param, ctx, owner, reported)
            if ref is not None and ref not in refs:
                refs.append(ref)
        if refs:
            resolved[param] = tuple(refs)
    return resolved


def _resolve_one(bound, param: str, ctx, owner: str, reported: set):
    name = bound.name
    if "." not in name:
        if name in ctx.table.traits:
            return BoundRef(TRAIT, ctx.qualify(name))
        if name in NATIVE_CONCEPTS:
            return BoundRef(CONCEPT, name)
    if id(bound) in reported:
        return None
    reported.add(id(bound))
    if "." in name:
        why = ("no se puede usar: una cota nombra un trait de ESTE archivo o "
               "un concepto, y un trait de otra libreria todavia no")
    else:
        why = ("no es un trait declarado en este archivo ni un concepto "
               f"nativo ({', '.join(NATIVE_CONCEPTS)})")
    ctx.error(SemanticError.TraitNotSatisfiedError(
        f"la cota '{name}' de '{param}' en '{owner}' {why}",
        line=bound.ln, column=bound.col,
    ))
    return None


__all__ = ["NATIVE_CONCEPTS", "CONCEPT", "TRAIT", "BoundRef", "bounds_text",
           "resolve"]
