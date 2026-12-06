"""La clave de despacho de un hook: ``(dueño, kind, nombre)``.

Un hook declarado por el usuario viaja con ``kind == EXTENDED`` y su identidad
en ``hook_name``: dos hooks EXTENDED del mismo dueño no colisionan, y un
``hook_name`` ausente vale ``""``, la clave del vocabulario fijo.
"""

from __future__ import annotations

import os
import sys
from types import SimpleNamespace

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_V0 = os.path.join(_REPO_ROOT, "compiler")
for _p in (_REPO_ROOT, _V0):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from runtime.interpreter.hook.dispatch import (hook_key, index_hooks,  # noqa: E402
                                               ref_key, type_key)
from compiler.hir.stubs import load_hir_pb2  # noqa: E402


def _pb():
    return load_hir_pb2()


def _unit(*entries):
    """Unidad mínima con los ``HookEntry`` dados y un cuerpo por símbolo."""
    pb = _pb()
    module = pb.Module(schema_version=2)
    decls = {}
    for entry in entries:
        module.symbols.hooks.append(entry)
        decls[(entry.symbol.name, entry.symbol.ln)] = f"cuerpo:{entry.symbol.name}"
    return SimpleNamespace(module=module, dunder_decls=decls)


def _entry(owner: str, kind: int, name: str, *, ln: int, hook_name: str = "",
           extension: str = ""):
    pb = _pb()
    return pb.HookEntry(
        owner_type=owner, kind=kind, hook_name=hook_name, extension=extension,
        symbol=pb.Symbol(name=name, kind=pb.SymbolKind.Value("HOOK"), ln=ln),
    )


# --------------------------------------------------------------------------- #
# el esquema
# --------------------------------------------------------------------------- #

def test_el_hir_tiene_kind_extendido_y_nombre():
    pb = _pb()
    assert pb.HookKind.Value("EXTENDED") == 100
    # los campos nuevos existen en los tres mensajes que forman la clave
    assert pb.HookEntry(hook_name="__g__").hook_name == "__g__"
    assert pb.HookRef(hook_name="__g__").hook_name == "__g__"
    assert pb.Symbol(hook_name="__g__").hook_name == "__g__"


def test_los_campos_del_hook_de_usuario_son_aditivos():
    """``hook_name`` y ``extension`` no tienen presencia obligatoria: una
    entrada que no los escribe vale ``""``, la clave del vocabulario fijo."""
    pb = _pb()
    modulo = pb.Module(schema_version=2)
    modulo.symbols.hooks.append(_entry("Punto", pb.HookKind.Value("PRINT"),
                                       "__print__", ln=3))
    releido = pb.Module()
    releido.ParseFromString(modulo.SerializeToString())
    assert releido.symbols.hooks[0].hook_name == ""
    assert releido.symbols.hooks[0].extension == ""


# --------------------------------------------------------------------------- #
# la clave
# --------------------------------------------------------------------------- #

def test_el_vocabulario_fijo_usa_nombre_vacio():
    pb = _pb()
    print_kind = pb.HookKind.Value("PRINT")
    unit = _unit(_entry("Punto", print_kind, "__print__", ln=3))
    index = index_hooks([unit])
    assert list(index) == [("Punto", print_kind, "")]
    assert index[hook_key("Punto", print_kind)] == (unit, "cuerpo:__print__")


def test_un_hook_ref_viejo_resuelve_contra_el_indice():
    """Un ``HookRef`` sin ``hook_name`` tiene la clave del vocabulario fijo."""
    pb = _pb()
    print_kind = pb.HookKind.Value("PRINT")
    unit = _unit(_entry("Punto", print_kind, "__print__", ln=3))
    index = index_hooks([unit])
    ref = pb.HookRef(owner_type="Punto", kind=print_kind)
    assert index.get(ref_key(ref)) is not None


def test_dos_hooks_de_usuario_del_mismo_dueño_no_colisionan():
    pb = _pb()
    extended = pb.HookKind.Value("EXTENDED")
    unit = _unit(
        _entry("Body", extended, "__gravity__", ln=10,
               hook_name="__gravity__", extension="physics"),
        _entry("Body", extended, "__drag__", ln=20,
               hook_name="__drag__", extension="physics"),
    )
    index = index_hooks([unit])
    assert len(index) == 2
    assert index[hook_key("Body", extended, "__gravity__")][1] == "cuerpo:__gravity__"
    assert index[hook_key("Body", extended, "__drag__")][1] == "cuerpo:__drag__"


def test_un_hook_de_usuario_no_pisa_al_del_vocabulario_fijo():
    pb = _pb()
    extended = pb.HookKind.Value("EXTENDED")
    print_kind = pb.HookKind.Value("PRINT")
    unit = _unit(
        _entry("Body", print_kind, "__print__", ln=5),
        _entry("Body", extended, "__gravity__", ln=10, hook_name="__gravity__"),
    )
    index = index_hooks([unit])
    assert set(index) == {("Body", print_kind, ""),
                          ("Body", extended, "__gravity__")}


def test_la_procedencia_viaja_con_la_entrada():
    """Para que un diagnóstico pueda decir de qué extensión salió el hook."""
    pb = _pb()
    entry = _entry("Body", pb.HookKind.Value("EXTENDED"), "__gravity__", ln=1,
                   hook_name="__gravity__", extension="physics")
    assert entry.extension == "physics"


def test_el_proyecto_no_viaja_en_el_hir():
    """Frontera deliberada: el .phir describe una UNIDAD, no el proyecto.
    El nombre del proyecto y la lista de extensiones son configuración
    (``--emit-extensions``), no IR."""
    pb = _pb()
    campos = {f.name for f in pb.Module.DESCRIPTOR.fields}
    assert "extensions" not in campos and "project" not in campos


# --------------------------------------------------------------------------- #
# la clave de un TIPO: la que indexa las conversiones
# --------------------------------------------------------------------------- #

def test_dos_instanciaciones_de_un_generico_no_comparten_clave():
    """Los argumentos participan de la identidad del tipo: ``Vector<int>`` y
    ``Vector<str>`` no comparten entrada en el índice de conversiones."""
    pb = _pb()
    def vector(arg_kind):
        return pb.Type(kind=pb.NOMINAL, name="Vector",
                       args=[pb.Type(kind=arg_kind)])

    assert type_key(vector(pb.INT)) != type_key(vector(pb.STR))
    # ...y el genérico sin argumentos sigue siendo otra cosa distinta
    assert type_key(pb.Type(kind=pb.NOMINAL, name="Vector")) != \
        type_key(vector(pb.INT))


def test_la_clave_de_un_tipo_sin_genericos_no_cambio():
    """Lo que ya funcionaba sigue distinguiéndose igual: la regla de punteros
    es parte de la identidad del tipo."""
    pb = _pb()
    ptr = pb.Type(kind=pb.POINTER, inner=pb.Type(kind=pb.INT))
    ptr_mut = pb.Type(kind=pb.POINTER, inner=pb.Type(kind=pb.INT), mut=True)
    assert type_key(ptr) != type_key(ptr_mut)
    assert type_key(None) is None
