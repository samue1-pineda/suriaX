"""Validar la firma de un hook declarado."""

from __future__ import annotations

from suriax_ast import ast_nodes as ast
from typing import Optional, Tuple
from .owner import _nominal_ptr_target, _nominal_target
from .vocabulary import HOOK_SPECS, HookKind, HookSpec


def validate_hook(fn: ast.FunctionDecl, dunder_name: str,
                  spec: Optional[HookSpec] = None) -> Tuple[Optional[str], Optional[str]]:
    """Valida la firma COMPLETA de un hook y devuelve ``(owner, error)``.

    - ``(owner, None)``: firma válida; ``owner`` es el nombre del tipo dueño.
    - ``(None, mensaje)``: firma inválida; el llamador reporta
      ``SemanticError.InvalidHookSignatureError`` con el mensaje.

    Se valida parámetros Y tipo de retorno (antes solo se miraba el lado que
    define al dueño: ``__free__`` sin retorno ``void`` pasaba sin queja).
    """
    # El spec puede venir del vocabulario FIJO o del que aporta el proyecto
    # (HTIMS). Se recibe como parámetro en vez de buscarlo en un diccionario
    # de módulo porque el vocabulario ya no es el mismo para todos: depende
    # del proyecto que se esté compilando.
    if spec is None:
        spec = HOOK_SPECS[dunder_name]

    if spec.declared is not None:
        return _validate_declared(fn, spec.declared)

    if spec.exact_params is not None and len(fn.params) != spec.exact_params:
        return None, (
            f"'{fn.name}' debe declarar exactamente {spec.exact_params} "
            f"parámetro(s), tiene {len(fn.params)}"
        )

    if spec.kind is HookKind.CAST:
        # convención propia: el dueño es el lado NOMINAL (plano o ptr) de la
        # firma; el retorno tiene prioridad ('-> int8' gana sobre '(int8 x)').
        owner = _nominal_target(fn.return_type)
        if owner is None and fn.params:
            owner = _nominal_target(fn.params[0].type)
        if owner is None:
            return None, (
                f"'{fn.name}' debe involucrar un tipo nominal en su firma "
                "(retorno o primer parámetro) para asociarse a él"
            )
        return owner, None

    if spec.owner_from_return:
        owner = _nominal_ptr_target(fn.return_type)
        if owner is None:
            return None, f"'{fn.name}' debe devolver 'T ptr' (T nominal) para asociarse a T"
        return owner, None

    owner = _nominal_ptr_target(fn.params[0].type) if fn.params else None
    if owner is None:
        return None, f"el primer parámetro de '{fn.name}' debe ser 'T ptr' (T nominal)"

    if spec.kind in (HookKind.CMP, HookKind.EQ) \
            and _nominal_ptr_target(fn.params[1].type) != owner:
        # los dos lados del orden (o de la igualdad) son del MISMO tipo:
        # '__cmp__(P ptr a, Q ptr b)' diria como se ordena un P frente a un
        # Q, y 'p < q' entre dos tipos distintos ya es un error de tipos (no
        # hay conversiones implicitas). Aceptarlo seria registrar un hook que
        # nada dispara. En '__eq__' era peor (A07): '__eq__(Q ptr a, int b)'
        # compilaba, 'q1 == q2' le pasaba un Q como 'int b' y un valor salia
        # distinto de su propia copia.
        accion = ("se ordenan" if spec.kind is HookKind.CMP
                  else "se comparan")
        return None, (
            f"el segundo parámetro de '{fn.name}' debe ser '{owner} ptr', "
            f"igual que el primero: {accion} dos valores del mismo tipo"
        )

    expected = spec.return_primitive
    # 'return_primitive=None' aquí (no owner_from_return, no CAST) significa
    # RETORNO LIBRE: '__index__' devuelve el elemento, de cualquier tipo.
    if expected is not None and not (
            isinstance(fn.return_type, ast.PrimitiveTypeExpr)
            and fn.return_type.name == expected):
        return None, f"'{fn.name}' debe devolver '{expected}'"
    return owner, None


def _validate_declared(fn: ast.FunctionDecl, firma) -> Tuple[Optional[str], Optional[str]]:
    """Valida un hook de usuario contra la firma que declaró su extensión.

    Es una comparación EXACTA, tipo a tipo: la extensión prometió una firma y
    el ``.srcx`` tiene que cumplirla. No hay convención genérica que aplicar
    —el compilador no sabe qué significa ``__gravity__``— y precisamente por
    eso la promesa escrita es lo único que se puede hacer cumplir.

    El dueño sale del PRIMER parámetro, como en el resto de hooks de
    instancia, y además debe coincidir con el ``owner`` declarado: un
    ``__gravity__`` de ``Body`` no puede implementarse sobre ``Sound``.
    """
    from ..extensions import format_type
    from suriax_parse.typed_ast import resolve_type_expr

    esperados = firma.params
    if len(fn.params) != len(esperados):
        return None, (
            f"'{fn.name}' debe declarar {len(esperados)} parámetro(s) — es lo "
            f"que promete la extensión '{firma.module}': {firma.describe()}"
        )

    # 'resolve_type_expr' es estructural y no busca simbolos: con un arbol que
    # salio del parser no falla. Si fallara seria un defecto del compilador, y
    # se deja subir (ICE000 con su traza). Antes un 'except Exception' lo
    # convertia en un tipo '<?>' dentro de un SEM006 que culpaba al programa.
    for i, (param, esperado) in enumerate(zip(fn.params, esperados), start=1):
        real = resolve_type_expr(param.type)
        if real != esperado:
            visto = format_type(real)
            return None, (
                f"el parámetro {i} de '{fn.name}' es '{visto}' y la extensión "
                f"'{firma.module}' lo declaró '{format_type(esperado)}' "
                f"({firma.describe()})"
            )

    retorno = resolve_type_expr(fn.return_type) if fn.return_type is not None else None
    if retorno != firma.returns:
        visto = format_type(retorno) if retorno is not None else "sin retorno"
        return None, (
            f"'{fn.name}' devuelve '{visto}' y la extensión '{firma.module}' "
            f"lo declaró '{format_type(firma.returns)}'"
        )

    owner = _nominal_ptr_target(fn.params[0].type)
    if owner is None:
        return None, (
            f"el primer parámetro de '{fn.name}' debe ser 'T ptr' (T nominal): "
            "es lo que hace del hook un hook DE un tipo"
        )
    if owner != firma.owner:
        return None, (
            f"'{fn.name}' se implementa sobre '{owner}' pero la extensión "
            f"'{firma.module}' lo declaró de '{firma.owner}'"
        )
    return owner, None
