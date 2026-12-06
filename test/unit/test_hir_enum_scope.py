"""Los valores de enum del ``.proto`` no se repiten en un mismo ámbito.

En protobuf los valores de un enum son HERMANOS del enum (como en C++): dos
enums del mismo ámbito no pueden compartir un nombre de valor, o ``protoc``
rechaza el archivo y ``hir_modelo.hpp`` no compila. El lector propio
(``compiler/hir/schema.py``) lo rechaza, así que la suite lo ve sin ``protoc``.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import helpers  # noqa: E402,F401  (pone V0 en sys.path)

from compiler.hir import schema  # noqa: E402

_PROTO = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "compiler", "hir", "proto", "hir.proto")


def _rejects(text: str) -> str:
    try:
        schema.parse(text)
    except schema.SchemaError as exc:
        return str(exc)
    raise AssertionError("el lector aceptó un valor de enum repetido")


def test_the_hir_proto_has_no_repeated_enum_value():
    with open(_PROTO, encoding="utf-8") as fh:
        parsed = schema.parse(fh.read())
    assert parsed.enums["TypeKind"]["FUNCTION_TYPE"] == 13
    assert parsed.enums["SymbolKind"]["FUNCTION"] == 1


def test_two_package_enums_cannot_share_a_value_name():
    msg = _rejects("syntax = \"proto3\";\n"
                   "enum A {\n  A_NONE = 0;\n  SAME = 1;\n}\n"
                   "enum B {\n  B_NONE = 0;\n  SAME = 1;\n}\n")
    assert "'SAME'" in msg and "'A'" in msg and "'B'" in msg
    assert "del paquete" in msg


def test_enums_in_different_messages_may_share_a_value_name():
    parsed = schema.parse("syntax = \"proto3\";\n"
                          "message M {\n  enum A {\n    A_NONE = 0;\n    SAME = 1;\n  }\n}\n"
                          "message N {\n  enum B {\n    B_NONE = 0;\n    SAME = 1;\n  }\n}\n")
    # no basta con que no lance: los dos 'SAME' se leyeron, cada uno en su enum
    assert parsed.enums["A"]["SAME"] == 1 and parsed.enums["B"]["SAME"] == 1, parsed.enums


def test_two_enums_in_the_same_message_cannot_share_a_value_name():
    msg = _rejects("syntax = \"proto3\";\n"
                   "message M {\n"
                   "  enum A {\n    A_NONE = 0;\n    SAME = 1;\n  }\n"
                   "  enum B {\n    B_NONE = 0;\n    SAME = 1;\n  }\n}\n")
    assert "del mensaje 'M'" in msg
