"""Genera el prototipo C++ (``extern "C"``) que ``logic_dir`` tiene que implementar para cada hook ``cxx=True``.

Solo la declaración: ni marshalling ni registro. Un tipo sin representación
decidida en C++ (``str``, nullables, ``error T``, genéricos) se reporta en
vez de traducirse.

    python -m htims.utils.cxx extensions/calls/ > extensions/logic/hooks.h
"""

from __future__ import annotations

import sys
from typing import List, Optional, Sequence, Tuple

from ..declarations import HookDecl

#: Tipo del lenguaje -> tipo de C++. ``char`` es un code point (``char32_t``)
#: e ``int`` es de 64 bits; ``str`` no está porque su representación en C++
#: no está decidida.
_PRIMITIVOS = {
    "int": "int64_t",
    "float": "double",
    "bool": "bool",
    "char": "char32_t",
    "byte": "uint8_t",
    "void": "void",
}


def cxx_type(tipo: str) -> Tuple[Optional[str], Optional[str]]:
    """Un tipo del lenguaje -> ``(tipo C++, None)`` o ``(None, motivo)``; no lanza."""
    texto = tipo.strip()
    if not texto:
        return None, "tipo vacío"

    # postfijo, como en el lenguaje: 'Body ptr mutable'
    if texto.endswith(" ptr mutable"):
        base, motivo = cxx_type(texto[: -len(" ptr mutable")])
        return (None, motivo) if base is None else (f"{base}*", None)
    if texto.endswith(" ptr"):
        base, motivo = cxx_type(texto[: -len(" ptr")])
        # sin 'mutable' solo lee: el const lo hace cumplir también en C++
        return (None, motivo) if base is None else (f"const {base}*", None)

    if texto == "str":
        return None, ("'str' no tiene todavía una representación decidida en "
                      "C++; pásalo como puntero a un tipo tuyo o espera a que "
                      "el lenguaje la fije")
    if texto.endswith("?"):
        return None, ("'" + texto + "' es nullable: su representación en C++ "
                      "depende de cómo viaje el nulo, que aún no está fijado")
    if texto.startswith("error"):
        return None, ("'" + texto + "' es un retorno que puede fallar; el "
                      "acarreo del error a C++ aún no está fijado")
    if "<" in texto:
        return None, ("'" + texto + "' es genérico: C++ necesitaría una "
                      "instanciación concreta")

    if texto in _PRIMITIVOS:
        return _PRIMITIVOS[texto], None
    if texto.isidentifier():
        # nominal del usuario: lo declara él en logic_dir
        return texto, None
    return None, f"'{texto}' no es un tipo del lenguaje que se pueda traducir"


def prototype(decl: HookDecl) -> Tuple[Optional[str], List[str]]:
    """La línea C++ de un hook, o los motivos por los que no se puede."""
    problemas: List[str] = []
    retorno, motivo = cxx_type(decl.returns)
    if motivo is not None:
        problemas.append(f"retorno de '{decl.name}': {motivo}")
    params: List[str] = []
    for indice, tipo in enumerate(decl.params, start=1):
        rendido, motivo = cxx_type(tipo)
        if motivo is not None:
            problemas.append(f"parámetro {indice} de '{decl.name}': {motivo}")
        else:
            params.append(f"{rendido} arg{indice}")
    if problemas:
        return None, problemas
    firma = ", ".join(params) if params else "void"
    return f"{retorno} {decl.logic}({firma});", []


def header(decls: Sequence[HookDecl], *, guard: str = "SURIAX_HOOKS_H"
           ) -> Tuple[str, List[str]]:
    """La cabecera de los hooks ``cxx=True`` y los motivos de los que no se
    pudieron traducir."""
    problemas: List[str] = []
    cuerpo: List[str] = []
    for decl in sorted(decls, key=lambda d: (d.owner, d.name)):
        if not decl.cxx:
            continue
        linea, fallos = prototype(decl)
        problemas.extend(fallos)
        if linea is None:
            continue
        cuerpo.append(f"    // {decl.owner}.{decl.name}  "
                      f"({decl.module}.py:{decl.line})")
        cuerpo.append(f"    {linea}")

    texto = [
        "// Generado por suriaX (htims.utils.cxx): los hooks que tu proyecto",
        "// declara con '@signature_extends(cxx=True)'.",
        "//",
        "// No se edita a mano: la firma vive en el .py que la declara, y este",
        "// archivo se regenera desde ella.",
        f"#ifndef {guard}",
        f"#define {guard}",
        "",
        "#include <cstdint>",
        "",
        'extern "C" {',
        "",
    ]
    texto.extend(cuerpo if cuerpo else
                 ["    // (ninguna firma declara cxx=True)"])
    texto.extend(["", "}  // extern \"C\"", "", f"#endif  // {guard}", ""])
    return "\n".join(texto), problemas


def main(argv: Sequence[str] | None = None) -> int:
    """``python -m htims.utils.cxx <ruta>...`` -> la cabecera por stdout."""
    from .check import check

    rutas = list(argv if argv is not None else sys.argv[1:])
    if not rutas:
        print("uso: python -m htims.utils.cxx <ruta>...", file=sys.stderr)
        return 2
    decls, errores = check(*rutas)
    for problema in errores:
        print(f"{problema.code} {problema.loc.strformat()} {problema.message}",
              file=sys.stderr)
    if errores:
        return 1
    texto, problemas = header(decls)
    for motivo in problemas:
        print(f"sin prototipo: {motivo}", file=sys.stderr)
    print(texto)
    return 1 if problemas else 0


if __name__ == "__main__":  # pragma: no cover - entrada de la CLI
    raise SystemExit(main())


__all__ = ["cxx_type", "prototype", "header", "main"]
