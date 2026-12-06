"""Comprueba que un cambio solo tocó comentarios y docstrings.

Compara cada archivo con su versión en una revisión de git (por defecto
``HEAD``):

- Python: el AST, sin docstrings ni ninguna otra cadena que sea una sentencia por sí sola;
- C++, TypeScript y suriaX (``.srcx``/``.libsrx``): los tokens, sin los
  comentarios.

Uso::

    python utils/same_code.py archivo...            # contra HEAD
    python utils/same_code.py --rev <commit> archivo...
    python utils/same_code.py --changed             # todo lo modificado contra HEAD

Sale con 1 y dice qué archivo cambió de código si alguno lo hizo.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys

_C_LIKE = (".cpp", ".hpp", ".h", ".cc", ".ts", ".js")
_SURIAX = (".srcx", ".libsrx")


def _is_bare_string(stmt) -> bool:
    """Una cadena como sentencia (docstring o "docstring de atributo"): no hace nada."""
    return (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str))


def _python_key(source: str) -> str:
    tree = ast.parse(source)
    for node in ast.walk(tree):
        for campo in ("body", "orelse", "finalbody"):
            cuerpo = getattr(node, campo, None)
            if isinstance(cuerpo, list) and any(_is_bare_string(s) for s in cuerpo):
                limpio = [s for s in cuerpo if not _is_bare_string(s)]
                setattr(node, campo, limpio or [ast.Pass()])
    return ast.dump(tree, include_attributes=False)


_REGEX_BEFORE = set("(,=:[!&|?{};+-*%<>~^") | {"return", "typeof", "case", "in", "of",
                                                 "delete", "void", "throw", "new", "=>"}


def _regex_end(source: str, i: int) -> int:
    """Fin de una expresión regular de JS/TS que empieza en ``i`` (con sus flags)."""
    j, n, en_clase = i + 1, len(source), False
    while j < n and source[j] != "\n":
        c = source[j]
        if c == "\\":
            j += 2
            continue
        if c == "[":
            en_clase = True
        elif c == "]":
            en_clase = False
        elif c == "/" and not en_clase:
            j += 1
            while j < n and source[j].isalpha():
                j += 1
            return j
        j += 1
    return -1


def _tokens(source: str, line_comment: str, block_open: str, block_close: str,
            regex: bool = False) -> list:
    """Tokens sin comentarios: identificadores, números, cadenas y signos.

    Con ``regex`` (JS/TS), una ``/`` donde empieza una expresión es una
    expresión regular: sus comillas no abren una cadena.
    """
    out = []
    i, n = 0, len(source)
    while i < n:
        c = source[i]
        if (regex and c == "/" and not source.startswith(("//", "/*"), i)
                and (not out or out[-1] in _REGEX_BEFORE)):
            end = _regex_end(source, i)
            if end > 0:
                out.append(source[i:end])
                i = end
                continue
        if source.startswith(line_comment, i):
            j = source.find("\n", i)
            i = n if j < 0 else j
        elif source.startswith(block_open, i):
            j = source.find(block_close, i + len(block_open))
            i = n if j < 0 else j + len(block_close)
        elif c in "\"'`":
            j = i + 1
            while j < n and source[j] != c:
                j += 2 if source[j] == "\\" else 1
            out.append(source[i:j + 1])
            i = j + 1
        elif c.isspace():
            i += 1
        else:
            m = re.match(r"[A-Za-z_]\w*|\d[\w.]*|\S", source[i:])
            out.append(m.group(0))
            i += len(m.group(0))
    return out


def code_key(path: str, source: str):
    ext = os.path.splitext(path)[1]
    if ext == ".py":
        return _python_key(source)
    if ext in (".ts", ".js"):
        return _tokens(source, "//", "/*", "*/", regex=True)
    if ext in _C_LIKE:
        return _tokens(source, "//", "/*", "*/")
    if ext in _SURIAX:
        return _tokens(source, "//", "/-", "-/")
    return None


def _git_show(rev: str, path: str) -> str | None:
    rel = os.path.relpath(path).replace(os.sep, "/")
    proc = subprocess.run(["git", "show", f"{rev}:{rel}"], capture_output=True)
    if proc.returncode != 0:
        return None
    return proc.stdout.decode("utf-8")


def _changed(rev: str) -> list:
    proc = subprocess.run(["git", "diff", "--name-only", rev], capture_output=True, text=True)
    return [p for p in proc.stdout.split() if os.path.isfile(p)]


def main(argv: list) -> int:
    rev = "HEAD"
    if "--rev" in argv:
        i = argv.index("--rev")
        rev = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    paths = _changed(rev) if "--changed" in argv else [a for a in argv if not a.startswith("--")]
    fallos = 0
    revisados = 0
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            nuevo = fh.read()
        if code_key(path, nuevo) is None:
            continue
        viejo = _git_show(rev, path)
        if viejo is None:
            print(f"nuevo (no está en {rev}): {path}")
            continue
        revisados += 1
        try:
            igual = code_key(path, viejo) == code_key(path, nuevo)
        except SyntaxError as exc:
            print(f"NO COMPILA: {path}: {exc}")
            fallos += 1
            continue
        if not igual:
            print(f"CAMBIÓ EL CÓDIGO: {path}")
            fallos += 1
    print(f"{revisados} archivos revisados, {fallos} con cambios de código")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
