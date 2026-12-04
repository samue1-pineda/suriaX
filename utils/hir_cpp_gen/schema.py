"""Leer ``hir.proto`` y nombrar sus piezas en C++."""

import importlib.util
import re

from .paths import PROTO, SCHEMA_READER

# palabras reservadas de C++20 que pueden aparecer como nombre de campo: protoc
# les añade un '_' al accesor ('sizeof' -> 'sizeof_()'), y aquí igual.
RESERVED = {
    "alignas", "alignof", "and", "asm", "auto", "bool", "break", "case", "catch",
    "char", "class", "concept", "const", "consteval", "constexpr", "constinit",
    "continue", "co_await", "co_return", "co_yield", "decltype", "default",
    "delete", "do", "double", "else", "enum", "explicit", "export", "extern",
    "false", "float", "for", "friend", "goto", "if", "inline", "int", "long",
    "mutable", "namespace", "new", "noexcept", "not", "nullptr", "operator",
    "or", "private", "protected", "public", "register", "requires", "return",
    "short", "signed", "sizeof", "static", "struct", "switch", "template",
    "this", "throw", "true", "try", "typedef", "typeid", "typename", "union",
    "unsigned", "using", "virtual", "void", "volatile", "while", "xor",
}

CPP_SCALAR = {
    "uint32": "std::uint32_t", "int32": "std::int32_t", "int64": "std::int64_t",
    "uint64": "std::uint64_t", "bool": "bool", "double": "double",
    "float": "float", "string": "std::string",
}


def load_schema():
    """``compiler/suriax_hir/schema.py`` cargado por su RUTA (sin importar el paquete
    del HIR, que arrastra medio frontend), y el esquema ya leído."""
    spec = importlib.util.spec_from_file_location("_hir_schema", SCHEMA_READER)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    with open(PROTO, encoding="utf-8") as fh:
        texto = fh.read()
    return modulo.parse(texto), texto


def accessor(nombre: str) -> str:
    return nombre + "_" if nombre in RESERVED else nombre


def camel(nombre: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in nombre.split("_"))


def nested_parents(texto: str) -> dict:
    """Mensaje anidado -> su padre (``Part`` -> ``InterpolatedString``)."""
    padres, pila = {}, []
    for linea in texto.splitlines():
        linea = linea.split("//")[0].strip()
        m = re.match(r"^(message|enum|oneof)\s+(\w+)\s*\{(.*)$", linea)
        if m:
            tipo, nombre, resto = m.groups()
            if tipo == "message" and pila:
                padres[nombre] = pila[-1][1]
            if not resto.rstrip().endswith("}"):
                pila.append((tipo, nombre))
            continue
        if linea == "}" and pila:
            pila.pop()
    return {hijo: padre for hijo, padre in padres.items()}


class Names:
    """Cómo se llama en C++ cada tipo del esquema."""

    def __init__(self, esquema, anidados: dict):
        self.esquema = esquema
        self.anidados = anidados

    def class_name(self, nombre: str) -> str:
        """El nombre C++ de un mensaje (los anidados se aplanan con '_')."""
        return f"{self.anidados[nombre]}_{nombre}" if nombre in self.anidados else nombre

    def is_enum(self, t: str) -> bool:
        return t in self.esquema.enums

    def is_message(self, t: str) -> bool:
        return t in self.esquema.messages

    def cpp_type(self, t: str) -> str:
        if self.is_enum(t):
            return t
        if self.is_message(t):
            return self.class_name(t)
        return CPP_SCALAR[t]
