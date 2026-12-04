"""Interpolación de f-strings: dónde abre y dónde cierra cada {expresión}."""

from __future__ import annotations

from compiler.syntax.t_types import StringValue, Token, TokenType


def _opens_fstring(src: str, j: int, lower: int) -> bool:
    """¿La comilla de ``src[j]`` abre una f-string (``f"``)? Solo si la ``f``
    EMPIEZA un token, igual que en el lexer: en ``xf"..."`` la ``f`` es parte
    del nombre y la cadena es plana."""
    if j - 1 < lower or src[j - 1] != "f":
        return False
    before = src[j - 2] if j - 2 >= 0 else ""
    return not (before.isalnum() or before == "_")


def find_interpolation_end(src: str, n: int, start: int) -> tuple:
    """Dónde cierra la interpolación que empieza en ``start`` (tras su ``{``).

    Devuelve ``(cierre, barra)``: la posición de su ``}`` (o -1 si la línea
    termina antes) y la de un ``\\`` escrito fuera de un literal (o -1). Lo de
    dentro es código: sus literales no cierran nada. Las f-strings anidadas se
    recorren con una pila explícita, sin cruzar un salto de línea.
    """
    # cada entrada: [clase, profundidad de llaves]; clase "hole" (codigo),
    # "str" (cadena plana) o "fstr" (f-string anidada)
    stack = [["hole", 1]]
    j = start
    while j < n:
        c = src[j]
        if c == "\n":
            return -1, -1
        top = stack[-1]
        if top[0] == "hole":
            if c == '"':
                stack.append(["fstr" if _opens_fstring(src, j, start) else "str", 0])
            elif c == "'":
                # literal de caracter: hasta su comilla, con escapes
                k = j + 1
                while k < n and src[k] not in "'\n":
                    k += 2 if src[k] == "\\" else 1
                if k >= n or src[k] != "'":
                    return -1, -1
                j = k
            elif c == "\\":
                return -1, j
            elif c == "{":
                top[1] += 1
            elif c == "}":
                top[1] -= 1
                if top[1] == 0:
                    stack.pop()
                    if not stack:
                        return j, -1
            j += 1
            continue
        # dentro de un literal de cadena (plano o f-string anidada)
        if c == "\\":
            j += 2
            continue
        if c == '"':
            stack.pop()
        elif top[0] == "fstr" and c in "{}":
            if src[j + 1:j + 2] == c:      # '{{' / '}}' literales
                j += 2
                continue
            if c == "{":
                stack.append(["hole", 1])
        j += 1
    return -1, -1


def join_adjacent(left: Token, right: Token) -> Token:
    """Funde dos ``STRING_LIT`` adyacentes en uno solo.

    Cada literal conserva su prefijo: ``f"a{x}" "b"`` interpola ``{x}`` y
    ``f"a" "{x}"`` no interpola nada. Los segmentos de texto contiguos se
    funden, así que la unión tiene la forma de un solo literal.
    """
    parts = list(left.value.parts)
    for part in right.value.parts:
        if isinstance(part, str) and parts and isinstance(parts[-1], str):
            parts[-1] += part
        else:
            parts.append(part)
    # la posición es la del primer literal, donde empieza el valor
    return Token(
        TokenType.STRING_LIT,
        f"{left.lexeme} {right.lexeme}",
        StringValue(tuple(parts)),
        left.ln, left.col,
    )
