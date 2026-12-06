"""Lo que el enlazador resolvió (la pestaña de enlace)."""

from __future__ import annotations

from typing import Any, Dict
from .symbols import _hook_name


def _link_info(pb, module, unidades: Dict[str, Any]) -> Dict[str, Any]:
    """Qué trajo el compilador de cada librería: sus exports, los prototipos
    que pone el host y los hooks y conversiones ya ligados.

    Cada unidad se lee de su propio ``.phir``, el mismo que liga el consumidor.
    """
    from compiler.hir.pretty import format_type

    def firma(sym) -> str:
        params = ", ".join(format_type(t, pb) for t in sym.param_types)
        return f"fn {sym.name}({params}) -> {format_type(sym.type, pb)}"

    aportes = []
    for ref in module.libraries:
        datos = unidades.get(ref.alias)
        if datos is None:
            aportes.append({"alias": ref.alias, "phir": ref.phir,
                            "error": "su unidad no se pudo compilar"})
            continue
        unidad = pb.Module()
        unidad.ParseFromString(datos[0])

        # prototipos: la unidad declara la firma y el host pone el cuerpo
        prototipos = {d.function.name for d in unidad.items
                      if d.WhichOneof("node") == "function"
                      and not d.function.HasField("body")}
        funciones = [
            {"signature": firma(sym), "prototype": nombre in prototipos}
            for nombre, sym in sorted(unidad.symbols.values.items())
            if sym.kind == pb.SymbolKind.Value("FUNCTION")
        ]
        aportes.append({
            "alias": ref.alias,
            "phir": ref.phir,
            "bytes": len(datos[0]),
            "source": unidad.source_file,
            "functions": funciones,
            "types": sorted(unidad.symbols.types),
            "hooks": [{"owner": h.owner_type,
                       "name": h.hook_name or _hook_name(pb, h.kind)}
                      for h in unidad.symbols.hooks],
        })

    return {
        "ok": True,
        "libraries": aportes,
        # hooks y conversiones ya ligados (con ellos 'print(x)' sabe a quién llamar)
        "hooks": [{"owner": h.owner_type,
                   "name": h.hook_name or _hook_name(pb, h.kind),
                   "extension": h.extension}
                  for h in module.symbols.hooks],
        "casts": [{"from": format_type(c.param_types[0], pb)
                            if c.param_types else "<?>",
                   "to": format_type(c.type, pb)}
                  for c in module.symbols.casts],
    }
