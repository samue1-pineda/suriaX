"""Hooks y dunders: firma, dueño y los hooks nativos de los enums simples."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, core_nominal_name
from typing import Optional, Tuple
from ..context import SemanticContext
from ..hooks import HOOK_SPECS, HookKind, validate_hook
from ..symbol_table import Symbol, SymbolKind
from .registry import _canonical, _declare_type_params


#: hooks que un enum sin payload no puede declarar: ya es un entero
_SIMPLE_ENUM_NATIVE_HOOKS = frozenset({"eq", "cmp", "hash"})


def _value_hooks_on_simple_enums(program: ast.Program,
                                     ctx: SemanticContext) -> None:
    """``__eq__``/``__cmp__``/``__hash__`` sobre un enum sin payload: SEM006.

    Ese enum es un entero en ejecución y ningún motor llamaría al hook. Se
    mira al final de la pasada: el enum puede declararse después del hook.
    """
    simples = set()
    for item in program.items:
        decl = ast.undecorated(item)
        if isinstance(decl, ast.EnumDecl) and not any(
                it.payload for it in decl.items):
            simples.add(decl.name)
    if not simples:
        return
    for item in program.items:
        fn = ast.undecorated(item)
        if not isinstance(fn, ast.FunctionDecl) or fn.specifier != "hook" \
                or fn.dunder not in _SIMPLE_ENUM_NATIVE_HOOKS or not fn.params:
            continue
        receptor = fn.params[0].type
        inner = getattr(receptor, "inner", None)
        if isinstance(inner, ast.NominalTypeExpr) and inner.name in simples:
            ctx.error(SemanticError.InvalidHookSignatureError(
                f"'{fn.name}' sobre '{inner.name}', un enum sin datos: en "
                "ejecucion es un entero, y se compara, se ordena y se hashea "
                "como uno (por el valor de su variante). El hook no se "
                "llamaria nunca; si el orden o la igualdad tienen que ser "
                "otros, dale datos a una variante o envuelvelo en un struct",
                line=fn.ln, column=fn.col,
            ))


def _collect_dunder(fn: ast.FunctionDecl, ctx: SemanticContext) -> None:
    """Registra ``dunder fn __x__(T ptr self, ...)`` bajo ``(T, __x__)``.

    Sin primer parámetro nominal es ``InvalidDunderSignatureError``.
    """
    owner = core_nominal_name(_canonical(fn.params[0].restype, ctx)) if fn.params else None
    if owner is None:
        ctx.error(SemanticError.InvalidDunderSignatureError(
            f"'{fn.name}': un 'dunder fn' debe tomar 'T ptr' (T nominal) como "
            "primer parámetro (el tipo dueño)",
            line=fn.ln, column=fn.col,
        ))
        return
    # un método genérico no puede repetir los parámetros de su '@impl':
    # 'T' ya nombra el argumento del receptor
    repetidos = set(fn.type_params) & set(fn.impl_type_params or ())
    for nombre in sorted(repetidos):
        ctx.error(SemanticError.DuplicateSymbolError(
            f"el parametro de tipo '{nombre}' de '{fn.name}' ya lo declara su "
            f"'@impl' (es el argumento del receptor): usa otro nombre",
            line=fn.ln, column=fn.col,
        ))
    _declare_type_params(fn, ctx)
    param_types: Tuple[Type, ...] = tuple(
        p.restype for p in fn.params if p.restype is not None
    )
    symbol = Symbol(
        name=fn.name, kind=SymbolKind.DUNDER, ln=fn.ln, col=fn.col,
        type=fn.return_restype, param_types=param_types,
        hook_owner=owner, visibility=fn.visibility,
        type_params=tuple(p for p in fn.type_params if p not in repetidos),
    )
    if not ctx.table.register_dunder(owner, fn.name, symbol):
        ctx.error(SemanticError.DuplicateSymbolError(
            f"el dunder '{fn.name}' ya está declarado para '{owner}'",
            line=fn.ln, column=fn.col,
        ))
        return
    ctx.fn_symbols[id(fn)] = symbol


def _collect_hook(fn: ast.FunctionDecl, ctx: SemanticContext) -> None:
    vocabulario = getattr(ctx, "hook_specs", None) or HOOK_SPECS
    if fn.dunder is None or fn.dunder not in vocabulario:
        # se lista el vocabulario de este proyecto, incluido 'extends.srcx'
        disponibles = sorted("__" + n + "__" for n in vocabulario)
        aportados = sorted("__" + n + "__" for n, spec in vocabulario.items()
                           if getattr(spec, "declared", None) is not None)
        extra = (f" (de ellos, {aportados} los declara tu proyecto)"
                 if aportados else
                 "; para declarar hooks propios, ver compiler/htims/readme.md")
        ctx.error(SemanticError.UnknownHookError(
            f"'{fn.name}' no es un hook reconocido; el set es "
            f"{disponibles}{extra}. Para un metodo especial libre usa "
            "'dunder fn' en vez de 'hook fn'",
            line=fn.ln, column=fn.col,
        ))
        return
    owner, error_msg = validate_hook(fn, fn.dunder, vocabulario[fn.dunder])
    if owner is None:
        ctx.error(SemanticError.InvalidHookSignatureError(
            f"'{fn.name}': {error_msg}", line=fn.ln, column=fn.col,
        ))
        return

    # un dueño calificado es de otra unidad: con una sola tabla de despacho,
    # dos librerías colgando hooks al mismo tipo dependerían del orden de carga
    if "." in owner:
        ctx.error(SemanticError.InvalidHookSignatureError(
            f"'{fn.name}' se declara para '{owner}', que es de otra unidad. "
            f"Los hooks de un tipo viven con el tipo: decláralo donde se "
            f"declara '{owner}', o envuélvelo en un tipo propio",
            line=fn.ln, column=fn.col,
        ))
        return
    owner = ctx.qualify(owner)

    spec = vocabulario[fn.dunder]
    # la firma se canonicaliza: el runtime indexa las conversiones por el par
    symbol = Symbol(
        name=fn.name, kind=SymbolKind.HOOK, ln=fn.ln, col=fn.col,
        type=_canonical(fn.return_restype, ctx),
        param_types=tuple(_canonical(p.restype, ctx)
                          for p in fn.params if p.restype is not None),
        hook_kind=spec.kind, hook_owner=owner, visibility=fn.visibility,
        hook_name=fn.name if spec.kind is HookKind.EXTENDED else None,
        hook_module=(getattr(spec.declared, "module", None)
                     if spec.declared is not None else None),
        const_value=(_returned_literal(fn)
                     if spec.kind in (HookKind.MIN, HookKind.MAX) else None),
    )

    if spec.kind is HookKind.CAST:
        # clave (origen, destino), las dos canónicas: desde fuera 'int8' es
        # 'dt_variables.int8'
        source = _canonical(fn.params[0].restype, ctx) if fn.params else None
        target = _canonical(fn.return_restype, ctx)
        if source is None or target is None:  # pragma: no cover - tipos sin resolver
            return
        if not ctx.table.register_cast(source, target, symbol):
            ctx.error(SemanticError.DuplicateHookError(
                f"ya existe un '__cast__' para '{source!r} -> {target!r}'",
                line=fn.ln, column=fn.col,
            ))
            return
        ctx.fn_symbols[id(fn)] = symbol
        return

    if not ctx.table.register_hook(owner, spec.kind, symbol,
                                   name=symbol.hook_name):
        cual = symbol.hook_name or spec.kind.name
        ctx.error(SemanticError.DuplicateHookError(
            f"ya existe un hook {cual} para '{owner}'",
            line=fn.ln, column=fn.col,
        ))
        return
    ctx.fn_symbols[id(fn)] = symbol


def _returned_literal(fn: ast.FunctionDecl) -> Optional[int]:
    """El entero que devuelve un cuerpo ``{ return <literal>; }``, o ``None``.

    Solo para ``__min__``/``__max__``. La forma es rígida a propósito: algo
    más sería evaluar código.
    """
    if fn.body is None or len(fn.body.statements) != 1:
        return None
    stmt = fn.body.statements[0]
    if not isinstance(stmt, ast.ReturnStmt) or stmt.value is None:
        return None
    valor = stmt.value
    signo = 1
    if isinstance(valor, ast.UnaryOp) and valor.operator == "-":
        signo, valor = -1, valor.operand
    if isinstance(valor, ast.Literal) and valor.literal_kind == "int":
        return signo * valor.value
    return None


# 'functions' los usa en ejecución y no puede importarlos sin un ciclo
from . import functions as _functions_module  # noqa: E402
_functions_module._collect_dunder = _collect_dunder
_functions_module._collect_hook = _collect_hook
