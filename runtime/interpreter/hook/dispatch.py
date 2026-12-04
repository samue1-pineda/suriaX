"""Índices O(1) para despachar hooks, métodos dunder y ``__cast__`` en runtime.

- ``(owner_type, kind, hook_name) -> BoundFunction`` (hooks);
- ``(clave del tipo origen, clave del destino) -> BoundFunction`` (``__cast__``).
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

#: (unidad, FunctionDecl): la fn con la unidad cuyos globales necesita.
BoundFunction = Tuple[Any, Any]

TypeKey = Tuple

#: clave de un hook en el índice: ``(dueño, kind, nombre)``.
HookKey = Tuple[str, int, str]


def hook_key(owner_type: str, kind: int, name: str = "") -> HookKey:
    """La clave de un hook en el índice; el único sitio que la construye."""
    return (owner_type, kind, name)


def ref_key(ref) -> HookKey:
    """Clave de un ``HookRef`` del HIR (el caso más común de consulta)."""
    return (ref.owner_type, ref.kind, ref.hook_name)


def type_key(t) -> Optional[TypeKey]:
    """``Type`` protobuf -> clave hashable estructural, o ``None`` si viene vacío.

    Incluye los argumentos de un genérico: ``Vector<int>`` y ``Vector<str>``
    son tipos distintos.
    """
    if t is None or t.kind == 0:  # TYPE_UNSPECIFIED
        return None
    return (t.kind, t.name, t.mut,
            type_key(t.inner) if t.HasField("inner") else None,
            tuple(type_key(arg) for arg in t.args))


def _shape(unit, type_id: int) -> Optional[Tuple[int, str]]:
    """``(kind, nombre)`` del tipo ``type_id`` del pool de ``unit``, sin los
    envoltorios ``ptr``/``?``; ``None`` si no hay tipo."""
    types = unit.module.types
    if not type_id or type_id >= len(types):
        return None
    return _shape_of(types[type_id])


def _shape_of(t) -> Optional[Tuple[int, str]]:
    """``(kind, nombre)`` de un ``Type`` sin ``ptr``/``?``; ``None`` si viene vacío."""
    if t is None or t.kind == 0:
        return None
    while t.kind in (_TK_POINTER, _TK_NULLABLE) and t.HasField("inner"):
        t = t.inner
    return (t.kind, t.name)


_TK_POINTER, _TK_NULLABLE = 7, 8   # espejo de TypeKind en hir.proto


def _is_body_of(unit, decl, symbol) -> bool:
    """¿``decl`` (de ``unit``) es el cuerpo del hook que describe ``symbol``?

    Compara la forma del primer parámetro y del retorno: la tabla del programa
    trae también los hooks de sus librerías con la línea de SU archivo, y
    (nombre, línea) solo no basta. Solo descarta lo que se ve distinto.
    """
    if symbol.param_types and decl.params:
        mine = _shape(unit, decl.params[0].type_id)
        theirs = _shape_of(symbol.param_types[0])
        if mine is not None and theirs is not None and mine != theirs:
            return False
    if symbol.HasField("type"):
        mine = _shape(unit, decl.return_type_id)
        theirs = _shape_of(symbol.type)
        if mine is not None and theirs is not None and mine != theirs:
            return False
    return True


def index_hooks(units) -> Dict[HookKey, BoundFunction]:
    """Todos los ``HookEntry`` de todas las unidades -> índice combinado.

    El cuerpo se busca por (nombre, línea) en la unidad y se comprueba con
    :func:`_is_body_of`. Gana la primera unidad que registra una clave (el
    mismo orden que la fusión de la Semántica).
    """
    index: Dict[HookKey, BoundFunction] = {}
    # lo que encajó por (nombre, línea) pero con otra forma: solo si ninguna
    # unidad da uno mejor, para no dejar nunca un hook sin cuerpo
    fallback: Dict[HookKey, BoundFunction] = {}
    for unit in units:
        for entry in unit.module.symbols.hooks:
            key = hook_key(entry.owner_type, entry.kind, entry.hook_name)
            if key in index:
                continue
            decl = unit.dunder_decls.get((entry.symbol.name, entry.symbol.ln))
            if decl is None:
                continue
            if _is_body_of(unit, decl, entry.symbol):
                index[key] = (unit, decl)
            else:
                fallback.setdefault(key, (unit, decl))
    for key, bound in fallback.items():
        index.setdefault(key, bound)
    return index


def index_dunders(units) -> Dict[Tuple[str, str], BoundFunction]:
    """Métodos de usuario (``dunder fn __x__(T ptr self, ...)``) -> ``(owner_type, nombre) -> (unit, decl)``.

    El ``owner`` es el nominal del primer parámetro; solo entran los que tienen
    cuerpo y receptor nominal. Gana la primera unidad que registra un par.
    """
    from compiler.hir.stubs import load_hir_pb2
    pb = load_hir_pb2()
    nominal = pb.TypeKind.Value("NOMINAL")
    wrappers = (pb.TypeKind.Value("POINTER"), pb.TypeKind.Value("NULLABLE"))
    index: Dict[Tuple[str, str], BoundFunction] = {}
    for unit in units:
        for decl in unit.module.items:
            if decl.WhichOneof("node") != "function":
                continue
            fn = decl.function
            if not fn.dunder or not fn.HasField("body") or not fn.params:
                continue
            # 0 = sin tipo anotado: no es despachable
            if not fn.params[0].type_id:
                continue
            receiver = unit.module.types[fn.params[0].type_id]
            while receiver.kind in wrappers and receiver.HasField("inner"):
                receiver = receiver.inner
            if receiver.kind != nominal:
                continue
            index.setdefault((receiver.name, fn.name), (unit, fn))
    return index


def index_casts(units) -> Dict[Tuple[TypeKey, TypeKey], BoundFunction]:
    """``SymbolTable.casts`` de todas las unidades -> índice ``(origen, destino)``.

    La clave sale de la firma del símbolo: origen = ``param_types[0]``, destino = ``type``.
    """
    index: Dict[Tuple[TypeKey, TypeKey], BoundFunction] = {}
    fallback: Dict[Tuple[TypeKey, TypeKey], BoundFunction] = {}  # ver index_hooks
    for unit in units:
        for sym in unit.module.symbols.casts:
            if not sym.param_types:
                continue
            key = (type_key(sym.param_types[0]), type_key(sym.type))
            if key in index:
                continue
            decl = unit.dunder_decls.get((sym.name, sym.ln))
            if decl is None:
                continue
            if _is_body_of(unit, decl, sym):
                index[key] = (unit, decl)
            else:
                fallback.setdefault(key, (unit, decl))
    for key, bound in fallback.items():
        index.setdefault(key, bound)
    return index


__all__ = ["BoundFunction", "HookKey", "TypeKey", "hook_key", "ref_key",
           "type_key", "index_hooks", "index_dunders", "index_casts"]
