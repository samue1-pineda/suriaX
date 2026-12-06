"""El catálogo de códigos de error del compilador."""

from __future__ import annotations

from typing import List


def _error_catalog() -> List[dict]:
    """Enumera toda la taxonomía de errores, instanciando cada clase con un mensaje de relleno.

    Las clases que no se dejan instanciar así se omiten.
    """
    modules = ("lex_error", "ParseError", "ASTError", "SemanticError",
               "HIRError", "InternalCompilerError")
    try:
        from compiler.errors.error import CompilerError
    except ImportError:  # pragma: no cover
        from error import CompilerError  # type: ignore

    import importlib
    import inspect

    seen: set = set()
    out: List[dict] = []
    for mod_name in modules:
        try:
            mod = importlib.import_module(f"compiler.errors.{mod_name}")
        except Exception:  # pragma: no cover - modulo ausente
            continue
        for name in getattr(mod, "__all__", dir(mod)):
            obj = getattr(mod, name, None)
            if not (isinstance(obj, type) and issubclass(obj, CompilerError)):
                continue
            try:
                inst = obj("x")
            except Exception:  # pragma: no cover - firma no trivial
                continue
            if inst.code in seen:
                continue
            seen.add(inst.code)
            out.append({"code": inst.code, "class": obj.__name__,
                        "phase": inst.phase,
                        "severity": getattr(obj, "severity", "critical"),
                        "default_message": inst.message,
                        # el docstring de la clase explica por qué existe el
                        # error y qué hacer con él
                        "explanation": inspect.getdoc(obj) or ""})
    out.sort(key=lambda d: d["code"])
    return out
