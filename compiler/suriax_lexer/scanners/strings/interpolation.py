"""Interpolación de f-strings: dónde abre y dónde cierra cada {expresión}."""

from __future__ import annotations

from suriax_ast.t_types import StringValue, Token, TokenType


def _opens_fstring(src: str, j: int, lower: int) -> bool:
    """¿La comilla de ``src[j]`` abre una f-string (``f"``)? Solo si la ``f``
    EMPIEZA un token, igual que en el lexer: en ``xf"..."`` la ``f`` es parte
    del nombre y la cadena es plana."""
    if j - 1 < lower or src[j - 1] != "f":
        return False
    before = src[j - 2] if j - 2 >= 0 else ""
    return not (before.isalnum() or before == "_")


def find_interpolation_end(src: str, n: int, start: int) -> tuple:
    """Donde cierra la interpolacion que empieza en ``start`` (tras su ``{``).

    Devuelve ``(cierre, barra)``: ``cierre`` es la posicion de su ``}`` (o -1
    si la linea termina antes) y ``barra``, la de un ``\\`` escrito FUERA de
    un literal (o -1).

    La regla (la de Python 3.12 y C#): lo que va entre ``{`` y ``}`` es
    CODIGO, y un literal dentro es un literal entero. Su contenido no cuenta:
    en ``f"{'}'}"`` la llave del caracter no cierra nada, y en
    ``f"{len("ab")}"`` la comilla de ``"ab"`` no cierra la cadena de fuera.
    Por eso las comillas de dentro se escriben SIN escapar; un ``\\`` fuera
    de un literal no significa nada ahi (la expresion no es texto de la
    cadena) y se informa aparte, con lo que hay que escribir.

    Una f-string dentro de la interpolacion tiene a su vez interpolaciones:
    se recorren con una pila explicita (sin recursion de Python), y nada de
    esto cruza un salto de linea.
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

    Dos literales pegados forman uno, como en C, C++ y Python: es la forma
    natural de partir un mensaje largo en varias lineas, y hacerlo aqui no
    cuesta nada — con ``+`` costaba una concatenacion en EJECUCION para algo
    que se sabe al leer el archivo.

    La regla que decide el caso dudoso —pegar una ``f""`` con una ``""``— es
    que **cada literal conserva la suya**: la interpolacion ya se resolvio al
    escanear cada uno por separado, asi que ``f"a{x}" "b"`` interpola ``{x}``
    y ``f"a" "{x}"`` NO interpola nada (en una cadena plana ``{`` es un
    caracter). El prefijo gobierna su propio literal, no la union. Cualquier
    otra regla obligaria a mirar los vecinos para saber que significa un
    literal.

    Los segmentos de texto contiguos se funden: la union tiene la MISMA forma
    que habria tenido un solo literal escrito de una vez.
    """
    parts = list(left.value.parts)
    for part in right.value.parts:
        if isinstance(part, str) and parts and isinstance(parts[-1], str):
            parts[-1] += part
        else:
            parts.append(part)
    # posicion y linea: las del PRIMER literal, que es donde empieza el valor.
    return Token(
        TokenType.STRING_LIT,
        f"{left.lexeme} {right.lexeme}",
        StringValue(tuple(parts)),
        left.ln, left.col,
    )
