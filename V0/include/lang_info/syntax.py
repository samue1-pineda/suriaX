"""La sintaxis para el resaltado: números, reglas y fragmentos (snippets)."""

from __future__ import annotations



#: Las expresiones regulares de los literales, en la sintaxis de Oniguruma
#: (la de las gramaticas TextMate de VS Code). Espejo de
#: 'lexer/scanners/number.py', que no usa expresiones regulares: un test
#: comprueba que reconocen lo mismo que el lexer (test_lang_info_lexer).
NUMBER_REGEX = {
    "int": r"0[xX][0-9a-fA-F](?:_?[0-9a-fA-F])*|0[bB][01](?:_?[01])*"
           r"|0[oO][0-7](?:_?[0-7])*|[0-9](?:_?[0-9])*",
    # parte decimal, exponente o las dos: con exponente es siempre float
    "float": r"[0-9](?:_?[0-9])*(?:\.[0-9](?:_?[0-9])*(?:[eE][+-]?[0-9](?:_?[0-9])*)?"
             r"|[eE][+-]?[0-9](?:_?[0-9])*)",
}


def _syntax() -> dict:
    """Comentarios, literales, escapes y el formato de un f-string."""
    try:
        from src.frontend.lexer.scanners.strings import _ESCAPES
        from src.frontend.parser.expressions.nud import FORMAT_SPEC
    except ImportError:  # pragma: no cover - ejecucion directa
        _ESCAPES, FORMAT_SPEC = {}, ""
    return {
        # los reconoce el lexer en codigo ('lexer.py', 'c_dir.py'): un
        # comentario de bloque NO se anida (el primer '-/' lo cierra)
        "comments": {"line": "//", "block": ["/-", "-/"], "block_nests": False},
        "string": {"quote": '"', "escapes": sorted("\\" + k for k in _ESCAPES)},
        "char": {"quote": "'", "escapes": sorted("\\" + k for k in _ESCAPES)},
        "fstring": {
            "prefix": "f",
            "interpolation": ["{", "}"],
            "brace_escapes": ["{{", "}}"],
            # '{x!r:08b}': la conversion y el especificador
            "conversions": ["r"],
            "format_spec": FORMAT_SPEC,
            "format_types": {"d": "int, byte (decimal)", "x": "int, byte (hexadecimal)",
                             "X": "int, byte (HEXADECIMAL)", "b": "int, byte (binario)",
                             "o": "int, byte (octal)", "f": "float (fijo)"},
        },
        "numbers": {
            "int": NUMBER_REGEX["int"],
            "float": NUMBER_REGEX["float"],
            "prefixes": {"0x": 16, "0b": 2, "0o": 8},
            "separator": "_",
        },
        "identifier": r"[\p{L}_][\p{L}\p{N}_]*",
        "dunder": r"__[A-Za-z0-9_]+__",
    }


#: Plantillas de las construcciones del lenguaje, en la sintaxis de snippets
#: de VS Code (``${1:nombre}`` es un campo con su valor por defecto; ``$0``,
#: donde queda el cursor). ``context``: "top" va en el nivel superior del
#: archivo, "body" dentro de una funcion. Un test las compila todas con sus
#: valores por defecto (test_lang_info_snippets; las de "impl" y "free" junto
#: a un ``struct Punto``): una plantilla que no compila no se publica.
SNIPPETS = [
    {"prefix": "main", "description": "punto de entrada",
     "context": "top", "body": "fn main() -> int {\n\t$0\n\treturn 0;\n}"},
    {"prefix": "fn", "description": "funcion",
     "context": "top", "body": "fn ${1:nombre}(${2:int x}) -> ${3:int} {\n\treturn ${4:x};\n}"},
    {"prefix": "struct", "description": "struct",
     "context": "top", "body": "struct {\n\t${2:int} ${3:campo};\n} ${1:Nombre};"},
    {"prefix": "enum", "description": "enum",
     "context": "top", "body": "enum ${1:Nombre} { ${2:A}, ${3:B} };"},
    {"prefix": "impl", "description": "metodos de un tipo",
     "context": "top", "body": "@impl ${1:Punto} {\n\tfn ${2:metodo}(${1:Punto} ptr self) -> ${3:int} {\n\t\treturn ${4:0};\n\t}\n}"},
    {"prefix": "free", "description": "destructor (__free__)",
     "context": "top", "body": "hook fn __free__(${1:Punto} ptr ${2:x}) -> void {\n\t$0\n}"},
    {"prefix": "test", "description": "bloque de prueba",
     "context": "top", "body": "test \"${1:nombre}\" {\n\texpect (${2:true});$0\n}"},
    {"prefix": "import", "description": "importar una libreria",
     "context": "top", "body": "#import ${1:mem}"},
    {"prefix": "from", "description": "importar de una libreria",
     "context": "top", "body": "#from ${1:io} #import ${2:stdp}"},
    {"prefix": "if", "description": "if / else",
     "context": "body", "body": "if (${1:true}) {\n\t$2\n} else {\n\t$0\n};"},
    {"prefix": "while", "description": "while",
     "context": "body", "body": "while (${1:false}) {\n\t$0\n};"},
    {"prefix": "match", "description": "match",
     "context": "body", "body": "match (${1:0}) {\n\tcase ${2:0}: {\n\t\t$0\n\t}\n}"},
    {"prefix": "try", "description": "try / catch / finally",
     "context": "body", "body": "try {\n\t$1\n} catch (${2:int} ${3:e}) {\n\t$4\n} finally {\n\t$0\n};"},
    {"prefix": "with", "description": "recurso que se destruye al salir",
     "context": "body", "body": "with (var ${1:int} ${2:r} = ${3:0}) {\n\t$0\n};"},
    {"prefix": "var", "description": "variable",
     "context": "body", "body": "var ${1:int} ${2:x} = ${3:0};"},
]
