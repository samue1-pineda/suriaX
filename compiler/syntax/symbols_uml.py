"""Tabla de símbolos -> diagrama de clases Mermaid (``--dump-symbols-table``).

``struct``, ``enum`` y ``const type`` son clases (con campos, métodos y
asociaciones entre nominales); las funciones libres, las globales, cada
``#import`` y la tabla de conversiones van en cajas propias, solo si tienen
contenido.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

try:
    from compiler.syntax.types_ast import Type, TypeKind
    from compiler.sema.symbol_table import (Symbol, SymbolKind,
                                                    SymbolTable)
except ImportError:  # pragma: no cover - ejecucion directa
    from types_ast import Type, TypeKind  # type: ignore
    from frontend.semantic.symbol_table import (Symbol, SymbolKind,  # type: ignore
                                                SymbolTable)

# caracteres que rompen el cuerpo de una clase Mermaid; el '~' no entra porque
# es como Mermaid escribe un genérico ('Caja~int~')
_UNSAFE = str.maketrans({"\n": " ", "\r": " "})
# prefijo de módulo de un nominal cualificado ('vec.Vector' -> 'Vector'): más
# legible en el diagrama y evita que el '.' confunda al parser de Mermaid.
_QUALIFIER = re.compile(r"[A-Za-z_]\w*\.")


def _fmt_type(t: Optional[Type]) -> str:
    """``Type`` -> texto seguro para Mermaid, en notación postfija (``Punto ptr mutable``).

    Los genéricos van al estilo Mermaid (``Caja~int~``) y los nominales por su
    nombre hoja, sin el módulo.
    """
    if t is None:
        return "?"
    return _QUALIFIER.sub("", _postfijo(t)).translate(_UNSAFE)


def _postfijo(t: Optional[Type]) -> str:
    """La notación postfija del lenguaje, con genéricos al estilo Mermaid."""
    if t is None:
        return "?"
    if t.kind is TypeKind.POINTER:
        return _postfijo(t.inner) + (" ptr mutable" if t.mut else " ptr")
    if t.kind is TypeKind.NULLABLE:
        return _postfijo(t.inner) + "?"
    if t.kind is TypeKind.ERROR:
        return f"error {_postfijo(t.inner)}" if t.inner is not None else "error"
    if t.kind is TypeKind.NOMINAL:
        nombre = t.name or "?"
        if not t.args:
            return nombre
        return nombre + "~" + ", ".join(_postfijo(a) for a in t.args) + "~"
    return t.kind.name.lower()


def _type_params(table: SymbolTable) -> set:
    """Los nombres que son parámetros de tipo de algún genérico.

    ``T`` en ``Caja<T>`` está en el scope como tipo opaco, pero es un hueco,
    no un tipo: no se dibuja como clase.
    """
    nombres = set()
    for sym in table.global_scope.types.values():
        nombres.update(getattr(sym, "type_params", ()) or ())
    return nombres


def _leaf_nominal(t: Optional[Type]) -> Optional[str]:
    """El nombre-hoja si ``t`` (o su interior de ptr/nullable) es nominal."""
    seen = 0
    while t is not None and t.kind in (TypeKind.POINTER, TypeKind.NULLABLE) \
            and seen < 8:
        t = t.inner
        seen += 1
    if t is not None and t.kind is TypeKind.NOMINAL and t.name:
        return t.name.rsplit(".", 1)[-1]
    return None


def _method_line(sym: Symbol) -> str:
    """Firma de un método para el cuerpo de la clase: ``+name(t1, t2) ret``, sin el receptor."""
    params = sym.param_types or ()
    shown = params[1:] if params else ()
    args = ", ".join(_fmt_type(p) for p in shown)
    ret = _fmt_type(sym.type)
    return f"+{sym.name}({args}) {ret}"


def _methods_by_owner(table: SymbolTable) -> Dict[str, List[str]]:
    """``owner_type (hoja) -> [líneas de método]`` desde dunders y hooks."""
    out: Dict[str, List[str]] = {}
    for (owner, _name), sym in table.dunders.items():
        out.setdefault(owner.rsplit(".", 1)[-1], []).append(_method_line(sym))
    for (owner, _kind, _name), sym in table.hooks.items():
        out.setdefault(owner.rsplit(".", 1)[-1], []).append(_method_line(sym))
    return out


def symbol_table_to_mermaid(table: SymbolTable) -> str:
    """La tabla de símbolos como un ``classDiagram`` de Mermaid (texto)."""
    types = table.global_scope.types
    methods = _methods_by_owner(table)
    parametros = _type_params(table)
    lines: List[str] = ["classDiagram"]
    relations: List[str] = []
    free_fns: List[str] = []

    for name in sorted(types):
        if name in parametros:
            continue          # es un hueco de un genérico, no un tipo
        sym = types[name]
        body: List[str] = []
        stereotype: Optional[str] = None

        if sym.kind is SymbolKind.ENUM:
            stereotype = "enumeration"
            for item in (sym.members or {}):
                body.append(item)
        elif sym.kind is SymbolKind.STRUCT:
            for fname, fsym in (sym.members or {}).items():
                body.append(f"+{_fmt_type(fsym.type)} {fname}")
                target = _leaf_nominal(fsym.type)
                if target is not None and target != name \
                        and target not in parametros:
                    relations.append(f"  {name} --> {target} : {fname}")
        elif sym.kind is SymbolKind.TYPE:
            stereotype = "type"

        body.extend(methods.get(name, ()))

        propios = getattr(sym, "type_params", ()) or ()
        titulo = f"{name}~{', '.join(propios)}~" if propios else name
        lines.append(f"  class {titulo} {{")
        if stereotype is not None:
            lines.append(f"    <<{stereotype}>>")
        for entry in body:
            lines.append(f"    {entry}")
        lines.append("  }")

    # el namespace de valores trae funciones, globales y módulos importados
    globales: List[str] = []
    importados: List[tuple] = []
    for vname in sorted(table.global_scope.values):
        vsym = table.global_scope.values[vname]
        if vsym.kind is SymbolKind.FUNCTION:
            args = ", ".join(_fmt_type(p) for p in (vsym.param_types or ()))
            free_fns.append(f"+{vname}({args}) {_fmt_type(vsym.type)}")
        elif vsym.kind is SymbolKind.IMPORT:
            importados.append((vname, vsym))
        elif vsym.kind is SymbolKind.VAR:
            marca = "" if vsym.mutable else "const "
            globales.append(f"+{marca}{_fmt_type(vsym.type)} {vname}")

    if free_fns:
        lines.append("  class funciones {")
        lines.append("    <<module>>")
        for entry in free_fns:
            lines.append(f"    {entry}")
        lines.append("  }")

    if globales:
        lines.append("  class globales {")
        lines.append("    <<scope global>>")
        for entry in globales:
            lines.append(f"    {entry}")
        lines.append("  }")

    # un import viaja opaco en el HIR, pero la semántica conoce sus exports
    for nombre, sym in importados:
        lines.append(f"  class {nombre} {{")
        lines.append("    <<import>>")
        for miembro in sorted(sym.members or {}):
            msym = sym.members[miembro]
            if msym.kind is SymbolKind.FUNCTION:
                args = ", ".join(_fmt_type(p) for p in (msym.param_types or ()))
                lines.append(f"    +{miembro}({args}) {_fmt_type(msym.type)}")
            elif msym.kind is SymbolKind.TYPE:
                # una unidad puede exportar tipos: '+meta int8' no diría que
                # 'int8' es el tipo mismo
                lines.append(f"    +type {miembro}")
            else:
                lines.append(f"    +{_fmt_type(msym.type)} {miembro}")
        if not (sym.members or {}):
            lines.append("    (opaco: sus exports viven en su unidad)")
        lines.append("  }")

    # las conversiones van en una caja, no como flechas, para no inventar una
    # clase por cada primitivo que aparezca en una firma
    conversiones = []
    for origen, destino in table.casts:
        conversiones.append(f"    +cast({_fmt_type(origen)}) {_fmt_type(destino)}")
    if conversiones:
        lines.append("  class conversiones {")
        lines.append("    <<__cast__>>")
        lines.extend(sorted(set(conversiones)))
        lines.append("  }")

    lines.extend(relations)
    # un 'classDiagram' sin clases es un error de sintaxis para Mermaid
    if len(lines) == 1:
        lines.append('  class vacio["la tabla de símbolos está vacía"]')
    return "\n".join(lines) + "\n"


__all__ = ["symbol_table_to_mermaid"]
