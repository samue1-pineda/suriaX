"""Traduce los hooks que declara el proyecto (HTIMS) a ``HookSpec`` de la Semántica.

``compiler/htims/`` comprueba la forma de la declaración; este módulo
resuelve sus tipos con el lexer y la gramática reales (``EXT030``, ``EXT031``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.syntax.types_ast import Type
    from compiler.errors.error import CompilerError
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    from compiler.syntax.types_ast import Type  # type: ignore
    from error import CompilerError  # type: ignore

from .hooks import HookKind, HookSpec

#: misma familia EXT que ``compiler/htims/``: una extensión mal declarada
EXT030 = "EXT030"  # un tipo de la firma declarada no es un tipo del lenguaje
EXT031 = "EXT031"  # el hook declarado no puede pertenecer a un tipo (dueño)


@dataclass(frozen=True)
class DeclaredSignature:
    """La firma que declaró la extensión, resuelta a tipos del lenguaje."""

    name: str                       #: '__gravity__'
    owner: str                      #: tipo nominal dueño ('Body')
    params: Tuple[Type, ...]        #: tipos de los parámetros, en orden
    returns: Type                   #: tipo de retorno
    module: str                     #: extensión que lo declaró ('physics')
    file: str
    line: int

    def describe(self) -> str:
        """La firma tal como se leería escrita en suriaX."""
        params = ", ".join(format_type(t) for t in self.params)
        return f"fn {self.name}({params}) -> {format_type(self.returns)}"


def format_type(t: Optional[Type]) -> str:
    """``Type`` en la notación del lenguaje (``Body ptr mutable``); ``None`` -> ``'?'``.

    Delega en ``Type.__repr__``, el único formateador de tipos.
    """
    return "?" if t is None else repr(t)


def parse_declared_type(texto: str) -> Optional[Type]:
    """``"Body ptr mutable"`` -> ``Type``, o ``None`` si no es un tipo válido.

    Acepta exactamente lo que se aceptaría escrito en un ``.srcx``.
    """
    return parse_declared_type_reason(texto)[0]


def parse_declared_type_reason(texto: str) -> Tuple[Optional[Type], Optional[str]]:
    """Como :func:`parse_declared_type`, con el motivo cuando no es un tipo.

    Solo se atrapan los diagnósticos del lexer y del parser
    (``CompilerError``); cualquier otra excepción es un defecto del
    compilador y sube (``ICE000``).
    """
    from compiler.lexer.lexer import Lexer
    from compiler.parse.context import ParserContext
    from compiler.parse.cursor import Cursor
    from compiler.parse.grammar.types import parse_type
    from compiler.parse.typed_ast import resolve_type_expr

    texto = (texto or "").strip()
    if not texto:
        return None, "está vacío"
    try:
        lexer = Lexer(texto, file="<extends.srcx>")
        tokens = lexer.tokenize()
        if lexer.errors:
            return None, _motivo(lexer.errors[0])
        ctx = ParserContext()
        cursor = Cursor(tokens)
        type_expr = parse_type(cursor, ctx)
        if ctx.errors:
            return None, _motivo(ctx.errors[0])
        if type_expr is None:
            return None, "no es un tipo"
        # 'int foo' no es un tipo
        if not cursor.at_end():
            return None, "sobra texto después del tipo"
        return resolve_type_expr(type_expr), None
    except CompilerError as exc:
        return None, _motivo(exc)


def _motivo(diagnostico) -> str:
    """El mensaje de un diagnóstico sin su posición, que sería la de la
    cadena suelta y no la del ``.py`` que la declaró."""
    mensaje = getattr(diagnostico, "message", None) or str(diagnostico)
    codigo = getattr(diagnostico, "code", None)
    return f"{codigo}: {mensaje}" if codigo else mensaje


def _spec_for(firma: DeclaredSignature) -> HookSpec:
    """El ``HookSpec`` de un hook de usuario: se valida contra ``declared``,
    que es más estricta que los campos genéricos, y estos quedan neutros."""
    return HookSpec(
        kind=HookKind.EXTENDED,
        owner_from_return=False,
        return_primitive=None,
        exact_params=len(firma.params),
        declared=firma,
    )


def build_vocabulary(extensions) -> Tuple[Dict[str, HookSpec], List[dict]]:
    """``ExtensionSet`` -> ``(specs por nombre sin guiones, diagnósticos)``.

    Las claves van sin guiones (``gravity``), como en ``HOOK_SPECS``. Los
    diagnósticos son dicts (``code``/``message``/``file``/``line``): son del
    proyecto, y el llamador decide si son notas o errores.
    """
    specs: Dict[str, HookSpec] = {}
    problemas: List[dict] = []
    if extensions is None:
        return specs, problemas

    for decl in getattr(extensions, "hooks", ()):  # duck-typing: htims.HookDecl
        crudo = decl.name.strip("_")
        params: List[Type] = []
        malos: List[str] = []
        for texto in decl.params:
            resuelto, motivo = parse_declared_type_reason(texto)
            if resuelto is None:
                malos.append(f"{texto!r} ({motivo})")
            else:
                params.append(resuelto)
        retorno, motivo = parse_declared_type_reason(decl.returns)
        if retorno is None:
            malos.append(f"{decl.returns!r} ({motivo})")
        if malos:
            problemas.append({
                "code": EXT030,
                "message": (f"la firma declarada de '{decl.name}' usa tipos que "
                            f"no existen en el lenguaje: {', '.join(malos)}"),
                "file": decl.file, "line": decl.line, "column": decl.column,
            })
            continue
        if not params:
            problemas.append({
                "code": EXT031,
                "message": (f"'{decl.name}' no declara parámetros: un hook "
                            "pertenece a un tipo, y el dueño es su primer "
                            "parámetro"),
                "file": decl.file, "line": decl.line, "column": decl.column,
            })
            continue

        specs[crudo] = _spec_for(DeclaredSignature(
            name=decl.name, owner=decl.owner, params=tuple(params),
            returns=retorno, module=decl.module, file=decl.file,
            line=decl.line,
        ))

    return specs, problemas


__all__ = ["EXT030", "EXT031", "DeclaredSignature", "build_vocabulary",
           "format_type", "parse_declared_type", "parse_declared_type_reason"]
