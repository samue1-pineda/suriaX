"""El catálogo de códigos de error del compilador."""

from __future__ import annotations

from typing import List


def _error_catalog() -> List[dict]:
    """Enumera TODA la taxonomía de errores: ``(code, class, phase, message)``.

    Instancia cada clase concreta de ``error_handler`` con un mensaje dummy y
    lee su ``code``/``phase`` estables (mismo mecanismo que
    ``test_codigos_de_error_estables``). Robusto ante clases que no encajen."""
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
                        # El docstring de la clase es donde el proyecto explica
                        # POR QUÉ existe ese error y, casi siempre, qué hacer
                        # con él — las dos mitades del contrato de un
                        # diagnóstico que el código y la posición no cubren.
                        # Publicarlo convierte el catálogo en algo que una
                        # herramienta puede enseñar, y no cuesta mantenerlo:
                        # ya estaba escrito y ya se exige que esté bien.
                        "explanation": inspect.getdoc(obj) or ""})
    out.sort(key=lambda d: d["code"])
    return out
