"""El texto de un tipo del HIR."""

from __future__ import annotations


#: columna donde se alinean las posiciones ``@ln:col``.
_POS_COL = 66


def format_type(t, pb) -> str:
    """``Type`` protobuf -> notación de suriaX (``int ptr mutable``, ``T?``).

    Escribe todo lo que forma la identidad del tipo (``error int``,
    ``Vector<int>``). ``web/src/hir/schema.formatType`` y
    ``backend/src/view.cpp`` la copian: tienen que coincidir.
    """
    kind = pb.TypeKind.Name(t.kind)
    if kind == "FUNCTION_TYPE":
        # 'args' son los parámetros e 'inner' el retorno
        params = ", ".join(format_type(a, pb) for a in t.args)
        return f"fn({params}) -> {format_type(t.inner, pb)}"
    if kind == "POINTER":
        return _wrapped(t.inner, pb) + (" ptr mutable" if t.mut else " ptr")
    if kind == "NULLABLE":
        return _wrapped(t.inner, pb) + "?"
    if kind == "ERROR":
        # 'error' sin inner es un tipo legítimo
        return f"error {_wrapped(t.inner, pb)}" if t.HasField("inner") else "error"
    if kind == "NOMINAL":
        if not t.args:
            return t.name
        args = ", ".join(format_type(a, pb) for a in t.args)
        return f"{t.name}<{args}>"
    if kind == "TYPE_UNSPECIFIED":
        return "<?>"
    return kind.lower()


def _wrapped(t, pb) -> str:
    """Un tipo función envuelto va entre paréntesis: ``(fn(int) -> int)?`` no
    es ``fn(int) -> int?``."""
    text = format_type(t, pb)
    return f"({text})" if pb.TypeKind.Name(t.kind) == "FUNCTION_TYPE" else text
