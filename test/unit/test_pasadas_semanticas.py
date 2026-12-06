"""La Semántica hace TRES pasadas, y la validación de tipos nominales sigue entera.

Esa validación vive en ``TypeBinder`` y la invoca ``scope_resolver`` donde
cada anotación entra en juego, sin un recorrido plano aparte.
"""

from __future__ import annotations

import os
import sys

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "compiler")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

sys.path.insert(0, os.path.join(_REPO_ROOT, "test"))

from helpers import assert_has_code, assert_ok  # noqa: E402


def test_la_semantica_corre_tres_pasadas():
    """Guarda contra un recorrido duplicado del árbol."""
    import inspect

    from compiler.sema import semantic

    fuente = inspect.getsource(semantic.analyze)
    assert "type_resolver" not in fuente, (
        "'type_resolver' volvió a ser una pasada: su trabajo lo hace "
        "'scope_resolver' con el TypeBinder, en el mismo recorrido")


def test_type_resolver_ya_no_expone_una_pasada():
    from compiler.sema import type_resolver

    assert not hasattr(type_resolver, "run"), (
        "'type_resolver.run' existe otra vez: sería un segundo recorrido del "
        "árbol haciendo lo que 'scope_resolver' ya hace")
    assert hasattr(type_resolver, "TypeBinder")


# --------------------------------------------------------------------------- #
# la validación de tipos nominales sigue entera
# --------------------------------------------------------------------------- #

def test_un_tipo_inexistente_en_una_variable_se_reporta():
    assert_has_code("fn f() -> void { var Inexistente x; };", "AST005")


def test_un_tipo_inexistente_en_un_parametro_se_reporta():
    assert_has_code("fn f(Inexistente p) -> void { };", "AST005")


def test_un_tipo_inexistente_en_el_retorno_se_reporta():
    assert_has_code("fn f() -> Inexistente { };", "AST005")


def test_un_tipo_inexistente_en_un_campo_de_struct_se_reporta():
    """Los structs no tienen cuerpo que recorrer: ``scope_resolver`` los
    visita aparte."""
    assert_has_code("struct { Inexistente a; } T;", "AST005")


def test_un_tipo_inexistente_en_un_prototipo_se_reporta():
    """Un prototipo no tiene cuerpo, pero su firma se valida igual."""
    assert_has_code("fn f(Inexistente p) -> void;", "AST005")


def test_un_tipo_inexistente_bajo_ptr_y_nullable_se_reporta():
    assert_has_code("fn f() -> void { var Inexistente ptr p; };", "AST005")
    assert_has_code("fn f() -> void { var Inexistente? q; };", "AST005")


def test_un_tipo_inexistente_en_sizeof_se_reporta():
    assert_has_code("fn f() -> int { return sizeof(Inexistente); };", "AST005")


def test_un_tipo_inexistente_en_cast_se_reporta():
    assert_has_code("fn f() -> void { var int x = cast<Inexistente>(1); };",
                    "AST005")


def test_los_tipos_validos_no_producen_falsos_positivos():
    assert_ok("struct { int x; int y; } Punto;\n"
              "fn area(Punto ptr p) -> int { return p.x * p.y; };\n"
              "fn main() -> int { var Punto p = Punto{ x: 1, y: 2 }; "
              "return area(&p); };")
