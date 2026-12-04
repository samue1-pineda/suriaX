"""Lectura del fuente: bytes UTF-8 a ``str`` con saltos de línea normalizados a ``\\n``."""

from __future__ import annotations

from typing import Optional

try:
    from compiler.errors import lex_error
except ImportError:  # pragma: no cover - ejecucion directa
    import lex_error  # type: ignore


# BOM UTF-8 (EF BB BF), opcional al inicio del archivo
_BOM = "﻿"


def decode(data: bytes, *, file: Optional[str] = None) -> str:
    """Decodifica bytes UTF-8 a `str`, normalizando los saltos de linea.

    Lanza :class:`InvalidUnicodeCharacterError` (LEX008) si el contenido no es
    UTF-8 valido.
    """
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        # línea y columna aproximadas del byte inválido
        prefix = data[: exc.start]
        line = prefix.count(b"\n") + 1
        col = exc.start - (prefix.rfind(b"\n") + 1) + 1
        raise lex_error.InvalidUnicodeCharacterError(
            f"byte UTF-8 invalido: {exc.reason}",
            line=line,
            column=col,
            file=file,
        ) from exc

    return _normalize(text)


def read_file(path: str) -> str:
    """Lee un archivo del disco y lo decodifica a `str` normalizado."""
    with open(path, "rb") as fh:
        data = fh.read()
    return decode(data, file=path)


def from_text(text: str) -> str:
    """Normaliza una cadena que ya está en memoria (playground, pruebas, ``#test lexer``)."""
    return _normalize(text)


def _normalize(text: str) -> str:
    """Quita el BOM inicial y unifica los saltos de linea a ``\\n``."""
    if text.startswith(_BOM):
        text = text[len(_BOM):]
    # CRLF primero para no dejar un CR suelto.
    if "\r" in text:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text
