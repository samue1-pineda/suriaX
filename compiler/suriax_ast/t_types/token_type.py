"""El vocabulario del léxico: los tipos de token, las palabras reservadas y las directivas."""

from __future__ import annotations

from enum import Enum


class TokenType(Enum):
    """Tipo de cada token; el nombre es el que muestran ``--emit-tokens`` y ``#test lexer``."""

    # --- literales / identificadores ---
    IDENTIFIER = 1
    CHAR_LIT = 2       # 'x'   (literal de caracter)
    INT_LIT = 3        # 10    (literal entero)
    FLOAT_LIT = 4      # 3.14  (literal flotante)
    STRING_LIT = 5     # "..." plana o f"..." interpolada (mismo token; ver StringValue)
    TRUE = 6
    FALSE = 7
    NULL = 8

    # --- tipos primitivos (palabras clave de tipo, NO literales) ---
    VOID = 10
    BOOL = 11
    TYPE = 12          # 'type'
    INT = 13           # 'int'   (tipo; el literal entero es INT_LIT)
    FLOAT = 14         # 'float' (tipo; el literal flotante es FLOAT_LIT)
    CHAR = 22          # 'char'  (tipo; el literal de caracter es CHAR_LIT)
    STR = 23           # 'str'   (tipo; el literal de cadena es STRING_LIT)

    # --- declaracion / bindings ---
    CONST = 15
    MUTABLE = 16       # 'mutable': califica PUNTEROS ('ptr mutable T')
    VAR = 24           # 'var': binding mutable ('var int x = 10;')
    FUNCTION = 17      # 'fn'
    STRUCT = 18
    ENUM = 19
    SIZEOF = 20
    DUNDER = 21        # __foo__  (FORMA de un nombre; NO implica hook, ver HOOK/DUNDER_KW)

    # --- visibilidad (reservas): prefijo opcional de una declaracion top-level ---
    # sin token = publico (default). 'private' = mismo paquete; 'internal' = mismo archivo.
    PUBLIC = 34
    PRIVATE = 35
    INTERNAL = 36

    # --- especificador de metodo especial ---
    HOOK = 37          # 'hook': metodo del set fijo del compilador (free/sizeof/print/len/cast)
    DUNDER_KW = 38     # 'dunder': metodo especial LIBRE del usuario ('dunder fn __xxx__()')

    # --- control de flujo ---
    IF = 25
    ELSE = 26
    WHILE = 27
    RETURN = 28
    MATCH = 29
    CASE = 30
    BREAK = 31
    CONTINUE = 32
    TEST = 33          # funcion nativa 'test' (NO la directiva #test)

    # --- memoria: ownership + move-semantics ---
    # Los valores 40-42, 44-45, 47-48 y 57-58 están libres y no se reutilizan:
    # un volcado de tokens viejo mostraría otro nombre para el mismo número.
    MOVE = 43          # 'move', transferencia de propiedad (move-semantics)
    FREE = 46          # 'free', destruccion anticipada de un valor con dueno
    POINTER = 49       # 'ptr'
    ADDRESS = 50       # '&'
    NULLABLE = 51      # '?'
    CAST = 52          # 'cast': conversion explicita 'cast<T>(expr)'

    # --- manejo de errores (excepciones) ---
    ERRORTYPE = 53     # 'error': tipo union 'error T' / 'error' (NO el synthetic ERROR=98)
    TRY = 54           # 'try', abre un bloque protegido
    CATCH = 55         # 'catch', captura el error propagado
    THROW = 56         # 'throw', inicia la propagacion
    FINALLY = 59       # 'finally', corre al salir del 'try' por cualquier camino

    # --- operadores aritmeticos ---
    ASSIGN = 60        # =
    PLUS = 61          # +
    MINUS = 62         # -
    MULTIPLY = 63      # *
    DIVIDE = 64        # /
    MODULO = 72        # %  (resto de la division entera)

    # --- asignacion compuesta e incremento ---
    # azúcar: el parser los desazucara ('n += 2' -> 'n = n + 2'); no llegan
    # al AST
    PLUS_ASSIGN = 73     # +=
    MINUS_ASSIGN = 74    # -=
    STAR_ASSIGN = 78     # *=
    SLASH_ASSIGN = 79    # /=
    PERCENT_ASSIGN = 91  # %=
    INCREMENT = 92       # ++
    DECREMENT = 93       # --

    # --- operadores de comparacion ---
    EQUAL = 65         # ==
    NOT_EQUAL = 66     # !=
    LESS = 67          # <
    LESS_EQUAL = 68    # <=
    GREATER = 69       # >
    GREATER_EQUAL = 70 # >=

    # --- flecha de retorno ---
    ARROW = 71         # ->  (firma de funcion: 'fn f() -> int')

    # --- operadores logicos ---
    AND = 75           # and
    OR = 76            # or
    NOT = 77           # not

    # --- delimitadores ---
    L_PAREN = 80       # (
    R_PAREN = 81       # )
    L_BRACE = 82       # {
    R_BRACE = 83       # }
    L_BRACKET = 84     # [
    R_BRACKET = 85     # ]
    DOT = 86           # .
    COMMA = 87         # ,
    SEMICOLON = 88     # ;
    COLON = 89         # :

    # --- especiales ---
    DECORATOR = 95     # '@nombre'
    DIRECTIVE = 96     # '#', la directiva se identifica en el parser
    RAW_BLOCK = 97     # contenido crudo de '#extern cpp{ ... }' (sin tokenizar)

    ERROR = 98         # token sintetico ante un error lexico
    EOF = 100

    # --- recursos ---
    WITH = 101         # 'with (var T x = e) { }': RAII con nombre

    # --- operadores de BITS (solo sobre 'int') -------------------------------
    PIPE = 102         # |   o de bits
    CARET = 103        # ^   o exclusivo de bits
    TILDE = 104        # ~   complemento de bits (prefijo)
    SHIFT_LEFT = 105   # <<
    # '>>' no lo emite el lexer: son dos GREATER que el parser junta si van
    # pegados y en posición de operador, así 'Vector<Vector<int>>' cierra dos
    # genéricos sin partir un token
    SHIFT_RIGHT = 106
    AMP_ASSIGN = 107          # &=
    PIPE_ASSIGN = 108         # |=
    CARET_ASSIGN = 109        # ^=
    SHIFT_LEFT_ASSIGN = 110   # <<=
    SHIFT_RIGHT_ASSIGN = 111  # >>=  (lo arma el parser: '>' + '>=' pegados)
    BYTE = 112         # 'byte' (tipo: un entero SIN signo de 8 bits, 0..255)

    # --- pruebas: 'test "nombre" { expect (cond); } errfinally { } finally { }' ---
    EXPECT = 113       # 'expect (cond) [bloque]': la comprobacion de un 'test'
    ERRFINALLY = 114   # 'errfinally': clausula de un 'test', corre solo si fallo

    # '??' ('x ?? 0'): como '>>', el parser junta dos NULLABLE pegados solo en
    # posición de operador, así 'int??' sigue siendo un tipo con dos sufijos
    NULL_COALESCE = 115

    LAMBDA = 116       # 'lambda (int x) -> bool: x > 3'


# Tablas O(1) que los scanners consultan; se construyen una vez al importar.

KEYWORDS: dict[str, TokenType] = {
    # tipos / literales
    "char": TokenType.CHAR,
    "int": TokenType.INT,
    "float": TokenType.FLOAT,
    "str": TokenType.STR,
    "byte": TokenType.BYTE,
    "bool": TokenType.BOOL,
    "void": TokenType.VOID,
    "true": TokenType.TRUE,
    "false": TokenType.FALSE,
    "null": TokenType.NULL,
    "type": TokenType.TYPE,
    # declaracion
    "const": TokenType.CONST,
    "var": TokenType.VAR,
    "mutable": TokenType.MUTABLE,  # tipos puntero ('ptr mutable T')
    "fn": TokenType.FUNCTION,
    "lambda": TokenType.LAMBDA,
    "struct": TokenType.STRUCT,
    "enum": TokenType.ENUM,
    "sizeof": TokenType.SIZEOF,
    # visibilidad (reservas): sin token = publico
    "public": TokenType.PUBLIC,
    "private": TokenType.PRIVATE,
    "internal": TokenType.INTERNAL,
    # especificador de metodo especial
    "hook": TokenType.HOOK,
    "dunder": TokenType.DUNDER_KW,
    # manejo de errores (excepciones)
    "error": TokenType.ERRORTYPE,
    "try": TokenType.TRY,
    "catch": TokenType.CATCH,
    "throw": TokenType.THROW,
    "finally": TokenType.FINALLY,
    # recursos: 'with (var T x = e) { }' (RAII: '__free__' al salir)
    "with": TokenType.WITH,
    # control de flujo
    "if": TokenType.IF,
    "else": TokenType.ELSE,
    "while": TokenType.WHILE,
    "return": TokenType.RETURN,
    "match": TokenType.MATCH,
    "case": TokenType.CASE,
    "break": TokenType.BREAK,
    "continue": TokenType.CONTINUE,
    "test": TokenType.TEST,
    # pruebas: solo dentro de un 'test' (y 'errfinally', solo tras su bloque)
    "expect": TokenType.EXPECT,
    "errfinally": TokenType.ERRFINALLY,
    # memoria: ownership + move-semantics
    "move": TokenType.MOVE,
    "free": TokenType.FREE,
    # 'new', 'delete', 'make' o 'region' no están reservadas: son los nombres
    # naturales de una librería de memoria ('arena.delete')
    "ptr": TokenType.POINTER,
    "cast": TokenType.CAST,
    # operadores logicos (son palabras, no simbolos)
    "and": TokenType.AND,
    "or": TokenType.OR,
    "not": TokenType.NOT,
}


# el lexer solo valida que el nombre exista; cada directiva la analiza el parser
DIRECTIVES: frozenset[str] = frozenset(
    {"import", "export", "extern", "test", "from"}
)
