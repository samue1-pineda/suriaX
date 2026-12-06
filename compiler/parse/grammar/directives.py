"""Directivas ``#import``/``#export``/``#from`` y el bloque ``#extern cpp{}``.

::
    import_dir   = "#import" lib_name [ "as" IDENTIFIER ] [ ";" ]
    export_dir   = "#export" ( [ "as" ] IDENTIFIER
                             | "package" "as" IDENTIFIER ) [ ";" ]
    from_dir     = "#from" lib_name "#import" IDENTIFIER [ "as" IDENTIFIER ] [ ";" ]
    extern_block = "#extern" "cpp" [ "requires" "(" STRING { "," STRING } ")" ] RAW_BLOCK
    lib_name     = IDENTIFIER { "." IDENTIFIER }

``as``, ``cpp`` y ``package`` no son palabras reservadas: se comparan por
lexema, así que ``#export as`` se lee como "sin alias".
"""

from __future__ import annotations

from typing import Optional

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.syntax.t_types import KEYWORDS, TokenType
    from compiler.errors import ParseError
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    from t_types import KEYWORDS, TokenType  # type: ignore
    import ParseError  # type: ignore

from ..context import ParserContext
from ..cursor import Cursor


def parse_directive(cursor: Cursor, ctx: ParserContext) -> ast.Declaration:
    """Despacha segun el nombre de la directiva (``DIRECTIVE.value``)."""
    tok = cursor.peek()
    name = tok.value
    if name == "import":
        return parse_import_dir(cursor, ctx)
    if name == "export":
        return _parse_export_dir(cursor, ctx)
    if name == "from":
        return parse_from_dir(cursor, ctx)
    if name == "extern":
        return _parse_extern_block(cursor, ctx)

    if name == "test":
        # '#test <fase>' solo vale como primer elemento del archivo (lo consume
        # 'Parser.consume_test_directive'); el mensaje nombra esa regla
        raise ParseError.UnknownDirectiveError(
            "la directiva '#test' debe ser el PRIMER elemento del archivo",
            line=tok.ln, column=tok.col,
        )

    raise ParseError.UnknownDirectiveError(
        f"directiva '#{name}' no valida en esta posicion",
        line=tok.ln, column=tok.col,
    )


def _match_as_alias(cursor: Cursor) -> Optional[str]:
    """``as`` es un IDENTIFIER contextual (no keyword): se compara el lexema."""
    if cursor.check(TokenType.IDENTIFIER) and cursor.peek().lexeme == "as":
        cursor.advance()
        return cursor.expect(TokenType.IDENTIFIER).lexeme
    return None


def _expect_module_name(cursor: Cursor) -> str:
    """Un componente de ``lib_name``; si es una palabra reservada (``str``), el error dice que hay que renombrarlo o usar ``as``."""
    tok = cursor.peek()
    if tok.type is not TokenType.IDENTIFIER and tok.lexeme in KEYWORDS:
        raise ParseError.InvalidLibraryNameError(
            f"'{tok.lexeme}' es una palabra reservada del lenguaje y no puede "
            "nombrar un modulo; renombra el alias de su '#export'",
            line=tok.ln, column=tok.col,
        )
    return cursor.expect(TokenType.IDENTIFIER).lexeme


def _parse_lib_name(cursor: Cursor) -> str:
    """``lib_name = IDENTIFIER { "." IDENTIFIER }`` -> ``"io"``/``"io.string"`` (un submódulo de un paquete)."""
    parts = [_expect_module_name(cursor)]
    while cursor.check(TokenType.DOT):
        cursor.advance()
        parts.append(_expect_module_name(cursor))
    return ".".join(parts)


def parse_import_dir(cursor: Cursor, ctx: ParserContext) -> ast.ImportDirective:
    """``#import lib_name [as alias]``; también la usa ``ImportBinding`` (``const NAME = #import lib;``)."""
    tok = cursor.expect(TokenType.DIRECTIVE)
    lib = _parse_lib_name(cursor)
    alias = _match_as_alias(cursor)
    cursor.match(TokenType.SEMICOLON)  # ';' opcional (EBNF: '[ ";" ]')
    return ast.ImportDirective(ln=tok.ln, col=tok.col, lib=lib, alias=alias)


def _parse_export_dir(cursor: Cursor, ctx: ParserContext) -> ast.ExportDirective:
    """``#export [as] <alias>`` | ``#export package as <alias>``; en la forma simple el ``as`` es opcional."""
    tok = cursor.expect(TokenType.DIRECTIVE)
    name_tok = cursor.expect(TokenType.IDENTIFIER)
    package = False

    # 'package'/'as' son IDENTIFIER contextuales: se comparan por lexema
    if name_tok.lexeme == "package":
        # '#export package as <alias>': el archivo padre de un paquete; aquí
        # el 'as' es obligatorio
        as_tok = cursor.expect(TokenType.IDENTIFIER)
        if as_tok.lexeme != "as":
            raise ParseError.UnknownDirectiveError(
                "se esperaba 'as <alias>' tras '#export package'",
                line=as_tok.ln, column=as_tok.col,
            )
        package = True
        name_tok = cursor.expect(TokenType.IDENTIFIER)
    elif name_tok.lexeme == "as":
        name_tok = cursor.expect(TokenType.IDENTIFIER)

    cursor.match(TokenType.SEMICOLON)  # ';' opcional (EBNF: '[ ";" ]')
    return ast.ExportDirective(ln=tok.ln, col=tok.col,
                                alias=name_tok.lexeme, package=package)


def parse_from_dir(cursor: Cursor, ctx: ParserContext) -> ast.FromDirective:
    """Publica por el mismo motivo que ``parse_import_dir``."""
    tok = cursor.expect(TokenType.DIRECTIVE)
    lib = _parse_lib_name(cursor)
    import_tok = cursor.expect(TokenType.DIRECTIVE)
    if import_tok.value != "import":
        raise ParseError.UnknownDirectiveError(
            "se esperaba '#import' tras '#from <lib>'",
            line=import_tok.ln, column=import_tok.col,
        )
    name_tok = cursor.expect(TokenType.IDENTIFIER)
    if cursor.check(TokenType.DOT):
        # '#from vector #import vector.Vector': un miembro no se cualifica; el
        # error nombra la directiva
        punto = cursor.peek()
        miembro = cursor.peek(1)
        sugerido = (miembro.lexeme
                    if miembro.type is TokenType.IDENTIFIER else "<miembro>")
        raise ParseError.UnknownDirectiveError(
            f"'#from {lib} #import {name_tok.lexeme}.{sugerido}': el miembro "
            f"que se trae no lleva el modulo delante, que ya lo dijo el "
            f"'#from'. Escribe '#from {name_tok.lexeme} #import {sugerido}' "
            f"si '{name_tok.lexeme}' es el modulo, o '#import {lib}.{name_tok.lexeme}' "
            f"para traerlo entero",
            line=punto.ln, column=punto.col,
        )
    alias = _match_as_alias(cursor)
    cursor.match(TokenType.SEMICOLON)
    return ast.FromDirective(ln=tok.ln, col=tok.col, lib=lib,
                              name=name_tok.lexeme, alias=alias)


def _parse_extern_block(cursor: Cursor, ctx: ParserContext) -> ast.ExternBlock:
    tok = cursor.expect(TokenType.DIRECTIVE)
    target_tok = cursor.expect(TokenType.IDENTIFIER)  # 'cpp' (IDENTIFIER, no keyword)
    if target_tok.lexeme != "cpp":
        raise ParseError.InvalidExternBlockError(
            f"objetivo de '#extern' no soportado: '{target_tok.lexeme}' (solo 'cpp')",
            line=target_tok.ln, column=target_tok.col,
        )
    # 'requires("-lX11", ...)': el lexer ya emitio IDENTIFIER + los STRING
    requiere: list = []
    if cursor.check(TokenType.IDENTIFIER) and cursor.peek().lexeme == "requires":
        cursor.advance()
        while cursor.check(TokenType.STRING_LIT):
            requiere.append(cursor.advance().value)
    raw_tok = cursor.expect(TokenType.RAW_BLOCK)
    return ast.ExternBlock(ln=tok.ln, col=tok.col, target=target_tok.lexeme,
                           raw=raw_tok.value, requires=requiere)


__all__ = ["parse_directive", "parse_import_dir", "parse_from_dir"]
