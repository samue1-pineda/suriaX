"""Fallos conocidos del target web: el mismo ``.phir`` tiene que dar en el
web lo mismo que en el intérprete (ver ``known_issues_support``)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from known_issues_support import generate, web_matches_interpreter  # noqa: E402

CASOS = [
    ("WEB-1", "web_div_cero", "la división entera por cero no se traduce (el wasm hace trap)"),
    ("WEB-2", "web_min_div_menos_uno", "MIN / -1 no envuelve"),
    ("WEB-3", "web_enum_igual", "rechaza comparar un enum sin datos (WEB101)"),
    ("WEB-6", "web_enum_payload", "rechaza los enums con datos"),
    ("WEB-6", "web_sistema", "rechaza 'sistema'"),
    ("WEB-6", "vm001_fn_valor", "rechaza las funciones como valores"),
    ("WEB-6", "vm002_opcional", "rechaza 'case v' sobre un T? y '??'"),
    ("WEB-6", "vm004_lambda", "rechaza las lambdas"),
    ("WEB-8", "web_bits_formato", "el formato de un f-string y los operadores de bits"),
    ("WEB-8", "web_byte", "el tipo byte"),
    ("WEB-12", "web_try_finally", "el DCE no cuenta lo que se usa dentro de un finally"),
    ("WEB-14", "typ4_match_no_arm", "un 'match' sin rama que encaje no termina el programa"),
]

generate(globals(), CASOS, web_matches_interpreter)
