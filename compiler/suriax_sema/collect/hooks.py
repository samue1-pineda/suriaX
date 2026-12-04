"""Hooks y dunders: firma, dueño y los hooks nativos de los enums simples."""

from __future__ import annotations

from suriax_errors import SemanticError
from suriax_ast import ast_nodes as ast
from suriax_ast.types_ast import Type, core_nominal_name
from typing import Optional, Tuple
from ..context import SemanticContext
from ..hooks import HOOK_SPECS, HookKind, validate_hook
from ..symbol_table import Symbol, SymbolKind
from .registry import _canonical, _declare_type_params


#: hooks que un enum SIN payload no puede declarar: lo que harian ya lo hace
#: el entero que es.
_SIMPLE_ENUM_NATIVE_HOOKS = frozenset({"eq", "cmp", "hash"})


def _value_hooks_on_simple_enums(program: ast.Program,
                                     ctx: SemanticContext) -> None:
    """``__eq__``/``__cmp__``/``__hash__`` sobre un enum sin payload: SEM006.

    En ejecucion un enum sin payload ES un entero (``Color.AZUL`` vale 2), en
    los dos motores. Dentro de un generico nada distingue ese entero de un
    ``int``, asi que ningun motor puede llamar al hook: se comparaba, se
    ordenaba y se hasheaba como el entero que es y el hook no corria nunca,
    sin que nada lo dijera. Un hook que se acepta y no se llama es un error
    silencioso; se rechaza al declararlo. Se mira al terminar la pasada
    porque el ``enum`` puede declararse despues que su hook.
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
    """``dunder fn __x__(T ptr self, ...)``: método especial LIBRE, indexado
    por ``(T, __x__)`` (los "hooks del usuario"). Su primer parámetro define el
    tipo dueño; sin uno nominal no se puede asociar a un tipo."""
    owner = core_nominal_name(_canonical(fn.params[0].restype, ctx)) if fn.params else None
    if owner is None:
        ctx.error(SemanticError.InvalidDunderSignatureError(
            f"'{fn.name}': un 'dunder fn' debe tomar 'T ptr' (T nominal) como "
            "primer parámetro (el tipo dueño)",
            line=fn.ln, column=fn.col,
        ))
        return
    # METODO GENERICO ('fn map<U>(...)' dentro de '@impl Caja<T>'): sus
    # parametros propios se declaran como los de una funcion. No pueden
    # repetir los del '@impl': 'T' ya nombra el argumento del receptor, y un
    # segundo 'T' ligaria a otra cosa con el mismo nombre.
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
    # 'hook' promete un nombre del SET FIJO; si no lo es, es un error explicito
    # (antes un '__foo__' desconocido se ignoraba en silencio — ahora el
    # usuario afirmo que es un hook).
    vocabulario = getattr(ctx, "hook_specs", None) or HOOK_SPECS
    if fn.dunder is None or fn.dunder not in vocabulario:
        # el set que se lista es el de ESTE proyecto: el fijo del compilador
        # mas lo que declare su 'extends.srcx'. Decirle al usuario que
        # '__gravity__' no existe sin mencionar que su propio proyecto puede
        # declararlo seria enviarlo al sitio equivocado.
        disponibles = sorted("__" + n + "__" for n in vocabulario)
        aportados = sorted("__" + n + "__" for n, spec in vocabulario.items()
                           if getattr(spec, "declared", None) is not None)
        extra = (f" (de ellos, {aportados} los declara tu proyecto)"
                 if aportados else
                 "; para declarar hooks propios, ver compiler/suriax_htims/readme.md")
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

    # Un dueño CALIFICADO nombra el tipo de otra unidad: es un hook HUÉRFANO
    # y no se admite. Los hooks de un tipo viven con el tipo, y el motivo es
    # que la tabla de despacho es una sola: si dos librerías le colgaran un
    # '__free__' al mismo tipo ajeno, cuál corre dependería del orden de
    # carga, en silencio. Antes esto no fallaba — se registraba bajo el
    # nombre calificado, nadie lo buscaba ahí y el hook no corría nunca.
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
    # La FIRMA tambien se canonicaliza: viaja al HIR y el runtime indexa las
    # conversiones por la identidad estructural del par (origen, destino).
    # Registrarla sin calificar y consultarla calificada era no encontrarla.
    symbol = Symbol(
        name=fn.name, kind=SymbolKind.HOOK, ln=fn.ln, col=fn.col,
        type=_canonical(fn.return_restype, ctx),
        param_types=tuple(_canonical(p.restype, ctx)
                          for p in fn.params if p.restype is not None),
        hook_kind=spec.kind, hook_owner=owner, visibility=fn.visibility,
        # los hooks del vocabulario fijo se identifican por su 'kind'; uno
        # declarado por el proyecto, por su NOMBRE (el compilador no puede
        # enumerar lo que aun no existe). Ver compiler/suriax_htims/readme.md.
        hook_name=fn.name if spec.kind is HookKind.EXTENDED else None,
        hook_module=(getattr(spec.declared, "module", None)
                     if spec.declared is not None else None),
        const_value=(_returned_literal(fn)
                     if spec.kind in (HookKind.MIN, HookKind.MAX) else None),
    )

    if spec.kind is HookKind.CAST:
        # __cast__ va a la TABLA DE CONVERSIONES, clave (origen, destino):
        # un tipo puede declarar tantas conversiones como pares distintos
        # (int->int8, int8->int, str->Estado...). Duplicado = mismo PAR.
        #
        # Las dos puntas se CANONICALIZAN: la firma se anota sintacticamente
        # ('int8'), pero el tipo se llama 'dt_variables.int8' en cuanto
        # alguien lo nombra desde fuera. Sin esto la clave del registro y la
        # de la consulta serian distintas y la conversion no se encontraria.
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
    # el Symbol del hook, como el de cualquier funcion: lo que el resolver
    # sabe de su cuerpo (las copias de un generico) se guarda en el
    ctx.fn_symbols[id(fn)] = symbol


def _returned_literal(fn: ast.FunctionDecl) -> Optional[int]:
    """El entero que devuelve un cuerpo ``{ return <literal>; }``, o ``None``.

    Es lo unico que el frontend lee del CUERPO de una funcion, y solo de
    ``__min__``/``__max__``: el rango de un tipo tiene que conocerse en
    compilacion o no sirve para rechazar un literal. La forma exigida es
    deliberadamente rigida —un solo ``return`` de un literal entero, con el
    signo opcional— porque cualquier cosa mas seria evaluar codigo, y esta
    fase no evalua nada.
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


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import functions as _functions_module  # noqa: E402
_functions_module._collect_dunder = _collect_dunder
_functions_module._collect_hook = _collect_hook
