"""La API pública: escribir la vista (en streaming) o devolverla."""

from __future__ import annotations

from typing import List, Optional, TextIO
from .printer import _Printer
from .types import format_type


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #
def write_pretty(module, out: TextIO, *, marcas: Optional[dict] = None,
                 lineas: Optional[List[str]] = None) -> None:
    """Escribe la vista legible de ``module`` en ``out``, en streaming.

    Con ``marcas`` (``(ln, col, nodo) -> azucar``) y las ``lineas`` del
    fuente es la vista de DESUGARING: antes de cada sentencia que salio de un
    azucar, la linea como se escribio, y cada nodo fabricado marcado con de
    que azucar viene."""
    p = _Printer(module, out, marcas, lineas)
    pb = p.pb

    simbolos = len(module.symbols.types) + len(module.symbols.values)
    out.write(f"unit {module.source_file or '<sin nombre>'}   "
              f"schema {module.schema_version} · {len(module.items)} items · "
              f"{simbolos} símbolos · {max(len(module.types) - 1, 0)} tipos")
    if module.libraries:
        out.write(f" · {len(module.libraries)} librerías")
    out.write("\n\n")

    # el POOL de tipos, que es lo que hace legible todo lo de abajo
    if len(module.types) > 1:
        out.write("types\n")
        for i, texto in enumerate(p.types):
            if i:
                out.write(f"  #{i:<3} {texto}\n")
        out.write("\n")

    if module.libraries:
        out.write("libs\n")
        for lib in module.libraries:
            out.write(f"  {lib.alias} -> {lib.phir}\n")
        out.write("\n")

    hooks = module.symbols.hooks
    casts = module.symbols.casts
    if hooks or casts:
        out.write("hooks\n")
        for h in hooks:
            nombre = h.hook_name or p._hook_kind_name(h.kind)
            origen = f"   (extensión '{h.extension}')" if h.extension else ""
            out.write(f"  {nombre} de {h.owner_type}{origen}\n")
        for c in casts:
            origen = (format_type(c.param_types[0], pb)
                      if c.param_types else "<?>")
            out.write(f"  __cast__ {origen} -> {format_type(c.type, pb)}\n")
        out.write("\n")

    for decl in module.items:
        p.decl(decl)


def pretty(module) -> str:
    """La vista legible como cadena. Para tests y para quien la quiera en
    memoria; el camino normal (``--hir-pretty``) escribe a archivo."""
    import io
    buffer = io.StringIO()
    write_pretty(module, buffer)
    return buffer.getvalue()
