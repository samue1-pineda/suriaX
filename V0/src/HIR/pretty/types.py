"""El texto de un tipo del HIR."""

from __future__ import annotations



#: columna donde se alinean las posiciones ``@ln:col``.
_POS_COL = 66


# --------------------------------------------------------------------------- #
# tipos
# --------------------------------------------------------------------------- #
def format_type(t, pb) -> str:
    """``Type`` protobuf -> notación de suriaX (``int ptr mutable``, ``T?``).

    Fuente ÚNICA de la notación para los lectores del HIR: la importan el
    resumen del intérprete (``runtime/interpreter/loader``) y la copian
    ``web/src/hir/schema.formatType`` y ``backend/src/view.cpp`` — un tipo no
    puede escribirse de dos maneras según quién lo imprima.

    Todo lo que participa de la IDENTIDAD del tipo se escribe. Que no fuera
    así costaba información en las dos preguntas que más se hacen al depurar:
    ``error int`` se veía como ``error`` (el tipo del valor, perdido) y
    ``Vector<int>`` como ``Vector`` (justo la distinción que hace que el
    genérico no sea decorativo).
    """
    kind = pb.TypeKind.Name(t.kind)
    if kind == "FUNCTION_TYPE":
        # 'args' son los parametros e 'inner' el retorno (ver hir.proto)
        params = ", ".join(format_type(a, pb) for a in t.args)
        return f"fn({params}) -> {format_type(t.inner, pb)}"
    if kind == "POINTER":
        return _wrapped(t.inner, pb) + (" ptr mutable" if t.mut else " ptr")
    if kind == "NULLABLE":
        return _wrapped(t.inner, pb) + "?"
    if kind == "ERROR":
        # 'error' sola (sin inner) es un tipo legítimo: solo error.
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
    """Un tipo funcion ENVUELTO se escribe entre parentesis: un sufijo tras
    'fn(int) -> int' se pegaria al retorno ('(fn(int) -> int)?' no es
    'fn(int) -> int?')."""
    text = format_type(t, pb)
    return f"({text})" if pb.TypeKind.Name(t.kind) == "FUNCTION_TYPE" else text
