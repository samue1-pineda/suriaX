"""El ``.phir`` es REPRODUCIBLE: mismo programa, mismos bytes.

Los ``map<string, Symbol>`` de la ``SymbolTable`` se serializan en un orden no
especificado (lo decide la tabla hash de ``upb``, no ``PYTHONHASHSEED``), y
eso rompería los golden, una caché por hash y cualquier diferencial del
emisor. ``emmit_IR.serialize`` es el único sitio que serializa, y lo hace en
forma determinista.
"""

from __future__ import annotations

import os
import sys

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_V0 = os.path.join(_REPO_ROOT, "compiler")
for _p in (_REPO_ROOT, _V0):
    if _p not in sys.path:
        sys.path.insert(0, _p)

sys.path.insert(0, os.path.join(_REPO_ROOT, "test"))
from helpers import lex, omitir  # noqa: E402

_PROGRAMA = """
struct { int x; int y; } Punto;

enum Color { ROJO, VERDE = 5, AZUL, };

fn suma(int a, int b) -> int { return a + b; }

hook fn __print__(Punto ptr p) -> void { }

fn main() -> int {
    var Punto p = Punto{ x: 1, y: 2 };
    var int total = suma(p.x, p.y);
    var Color c = Color.VERDE;
    if (total > 2) { total = total - 1; }
    return 0;
}
"""


def _emitir(source: str = _PROGRAMA):
    """Fuente -> (bytes del .phir, Module), por el camino real del emisor."""
    from compiler.parse.parser import Parser
    from compiler.parse.typed_ast import resolve_types
    from compiler.sema import analyze
    from compiler.hir.emmit_IR import build_module, serialize

    tokens, lex_errors = lex(source)
    assert not lex_errors, [e.code for e in lex_errors]
    parser = Parser(tokens)
    program = parser.parse()
    assert not parser.ctx.errors, [e.code for e in parser.ctx.errors]
    resolve_types(program)
    table, sem_errors = analyze(program, source_path="<test>")
    assert not sem_errors, [e.code for e in sem_errors]
    module, hir_errors = build_module(program, table, source_file="<test>")
    assert not hir_errors, [e.code for e in hir_errors]
    return serialize(module), module


def test_el_phir_reserializado_es_identico():
    """Emitir dos veces en un proceso no detecta el fallo (el orden de un mapa
    es estable mientras la tabla hash sea la misma); re-serializar un
    ``Module`` re-parseado, sí, porque construye tablas nuevas."""
    from compiler.hir.emmit_IR import serialize
    from compiler.hir.stubs import load_hir_pb2

    data, _ = _emitir()
    module = load_hir_pb2().Module()
    module.ParseFromString(data)
    assert serialize(module) == data, (
        "el .phir re-serializado difiere del original: el orden de los mapas "
        "depende de la tabla hash del proceso")


def test_dos_procesos_emiten_los_mismos_bytes():
    """La garantía de verdad: compilar el mismo programa en dos procesos
    distintos produce artefactos idénticos. Es lo que hace comparables los
    golden del backend web y lo que permite cachear un build por hash."""
    import hashlib
    import subprocess
    import textwrap

    script = textwrap.dedent(f"""
        import hashlib, sys
        sys.path[:0] = [{_V0!r}, {_REPO_ROOT!r}]
        from compiler.lexer.lexer import Lexer
        from compiler.parse.parser import Parser
        from compiler.parse.typed_ast import resolve_types
        from compiler.sema import analyze
        from compiler.hir.emmit_IR import build_module, serialize
        program = Parser(Lexer({_PROGRAMA!r}, file="<t>").tokenize()).parse()
        resolve_types(program)
        table, _ = analyze(program, source_path="<t>")
        module, _ = build_module(program, table, source_file="<t>")
        print(hashlib.sha256(serialize(module)).hexdigest())
    """)
    huellas = set()
    for _ in range(3):
        out = subprocess.run([sys.executable, "-c", script], capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=120)
        assert out.returncode == 0, out.stderr
        huellas.add(out.stdout.strip())
    assert len(huellas) == 1, (
        f"tres procesos, {len(huellas)} artefactos distintos del mismo "
        "programa: la serialización no es reproducible")


def test_el_codec_propio_coincide_con_google_protobuf():
    """El `.phir` que escribimos es protobuf de verdad, no un formato parecido.

    El emisor y el lector del proyecto (``compiler/hir/wire/``) son del mismo
    autor y podrían compartir un malentendido: aquí los bytes los parsea
    ``google.protobuf`` con un descriptor generado por ``protoc`` en un
    temporal, y se compara el MENSAJE (el orden de un ``map`` no es parte del
    dato). Se omite si falta ``google.protobuf`` o ``protoc``.
    """
    import importlib.util
    import shutil
    import subprocess
    import tempfile

    try:
        import google.protobuf  # noqa: F401
    except ImportError:
        omitir("google.protobuf no está instalado (pip install protobuf): es "
               "la referencia independiente contra la que se compara el codec")
    protoc = shutil.which("protoc")
    if protoc is None:
        omitir("protoc no está en el PATH: hace falta para generar desde "
               "hir.proto el descriptor de referencia")

    proto = os.path.join(_V0, "hir", "proto", "hir.proto")
    with tempfile.TemporaryDirectory(prefix="suriax-pb2-") as tmp:
        gen = subprocess.run(
            [protoc, f"--proto_path={os.path.dirname(proto)}",
             f"--python_out={tmp}", proto],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        assert gen.returncode == 0, (
            f"protoc no pudo compilar {proto} (exit {gen.returncode}):\n"
            f"{gen.stderr}")

        stub = os.path.join(tmp, "hir_pb2.py")
        spec = importlib.util.spec_from_file_location("hir_pb2_real", stub)
        real = importlib.util.module_from_spec(spec)
        sys.modules["hir_pb2_real"] = real
        try:
            spec.loader.exec_module(real)
        except Exception as exc:  # noqa: BLE001 - se omite CON la causa
            # un protoc y un google.protobuf de versiones que se rechazan
            # entre sí: es un problema de la máquina, no del codec.
            omitir(f"el stub que generó {protoc} no carga con este "
                   f"google.protobuf ({type(exc).__name__}: {exc})")

        nuestros, _modulo = _emitir()
        a = real.Module()
        a.ParseFromString(nuestros)                  # falla si los bytes no valen
        b = real.Module()
        b.ParseFromString(a.SerializeToString(deterministic=True))
        assert a == b, "protobuf no reconstruye el mismo mensaje desde nuestros bytes"


def test_el_emisor_es_el_unico_que_serializa():
    """El conocimiento de ``google.protobuf`` se queda en el paquete HIR."""
    fuera = []
    # Fuera de la regla: las pruebas, la documentación y las herramientas que
    # MIDEN la serialización (utils/bench/bench_hir.py). Se compara la carpeta
    # de PRIMER nivel de la ruta.
    excluidas = {".git", "node_modules", "docs", "dev", "test", "utils"}
    for carpeta, _dirs, files in os.walk(_REPO_ROOT):
        partes = os.path.relpath(carpeta, _REPO_ROOT).split(os.sep)
        if partes[0] in excluidas or "__pycache__" in partes:
            continue
        for name in files:
            if not name.endswith(".py"):
                continue
            path = os.path.join(carpeta, name)
            # 'emmit_IR' es el emisor; 'wire' es el codec que IMPLEMENTA
            # 'SerializeToString'. La regla es sobre quien lo LLAMA —nadie
            # debe saltarse el emisor— no sobre quien lo define.
            # (los dos son paquetes: cualquier archivo dentro de ellos)
            if os.path.join("compiler", "hir", "emmit_IR", "") in path \
                    or os.path.join("compiler", "hir", "wire", "") in path:
                continue
            with open(path, encoding="utf-8") as fh:
                if "SerializeToString" in fh.read():
                    fuera.append(os.path.relpath(path, _REPO_ROOT))
    assert not fuera, (
        f"serializan el HIR fuera de emmit_IR.serialize: {fuera} — se saltan "
        "la serialización determinista")
