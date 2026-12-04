"""Resumen legible (CLI): qué trae el módulo, sin ejecutarlo."""

from __future__ import annotations

# La notación de un tipo tiene UNA definición, la de la vista legible del HIR.
# Aquí vivía una copia byte a byte de esa función, y las dos se separaron: la
# de allá aprendió a escribir 'error int' y 'Vector<int>' y esta se quedó
# diciendo 'error' y 'Vector'. Un resumen y una vista legible del MISMO
# artefacto no pueden discrepar sobre cómo se llama un tipo.
from compiler.hir.pretty import format_type
from compiler.hir.stubs import load_hir_pb2


# ---------------------------------------------------------------------- #
# resumen legible (CLI): que trae el modulo, sin ejecutarlo
# ---------------------------------------------------------------------- #

def summarize(module) -> str:
    """Resumen del ``Module`` para la CLI: símbolos, hooks e items."""
    pb = load_hir_pb2()
    lines = [
        f"HIR schema v{module.schema_version} — {module.source_file}",
        f"  items de nivel superior: {len(module.items)}",
    ]

    types = module.symbols.types
    if types:
        lines.append(f"  tipos ({len(types)}):")
        for name in sorted(types):
            sym = types[name]
            kind = pb.SymbolKind.Name(sym.kind)
            detail = ""
            if sym.members:
                detail = " { " + ", ".join(
                    f"{format_type(sym.members[m].type, pb)} {m}"
                    for m in sorted(sym.members)
                ) + " }"
            lines.append(f"    {kind.lower():<8} {name}{detail}")

    values = module.symbols.values
    fns = [n for n in sorted(values)
           if values[n].kind == pb.SymbolKind.Value("FUNCTION")]
    others = [n for n in sorted(values) if n not in fns]
    if fns:
        lines.append(f"  funciones ({len(fns)}):")
        for name in fns:
            sym = values[name]
            params = ", ".join(format_type(t, pb) for t in sym.param_types)
            lines.append(
                f"    fn {name}({params}) -> {format_type(sym.type, pb)}"
            )
    if others:
        lines.append(f"  otros valores ({len(others)}): " + ", ".join(others))

    hooks = module.symbols.hooks
    if hooks:
        lines.append(f"  hooks ({len(hooks)}):")
        for h in hooks:
            lines.append(f"    __{pb.HookKind.Name(h.kind).lower()}__ de {h.owner_type}")

    return "\n".join(lines)
