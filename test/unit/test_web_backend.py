"""Puente entre la suite de Python y la del backend web (TypeScript).

Engancha ``test/web/*.test.ts`` (con el test runner de node) a ``python
test/main.py``, para que haya un solo comando. node ejecuta los ``.ts``
borrando los tipos (nativo desde la v23; con bandera en la v22): sin node, o
con uno anterior, estas pruebas se omiten.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from helpers import omitir  # noqa: E402

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
# 'compiler' en el path: sin él, 'compiler.hir' no importa.
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "compiler")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
#: el CODIGO del backend web.
_WEB_DIR = os.path.join(_REPO_ROOT, "web")
#: y su SUITE, que vive con el resto de las pruebas del proyecto (todas bajo
#: 'test/'). Estan separadas a proposito: en 'web/' queda lo que se publica.
_WEB_TESTS = os.path.join(_REPO_ROOT, "test", "web")

#: node < 22 no sabe ejecutar TypeScript de ninguna forma.
_MIN_NODE_MAJOR = 22
#: desde node 23 el borrado de tipos está activo sin bandera.
_STRIP_TYPES_BY_DEFAULT = 23


def _node_major() -> int | None:
    """Versión mayor de node, o ``None`` si no está disponible."""
    node = shutil.which("node")
    if node is None:
        return None
    try:
        out = subprocess.run([node, "--version"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace",
                             timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    version = out.stdout.strip().lstrip("v")
    try:
        return int(version.split(".", 1)[0])
    except ValueError:
        return None


def test_suite_del_backend_web():
    """Corre ``node --test test/web/*.test.ts`` y exige que pase entera."""
    major = _node_major()
    if major is None:
        omitir("node no está instalado; la suite del backend web no se ejecuta")
    if major < _MIN_NODE_MAJOR:
        omitir(f"node v{major} no ejecuta TypeScript (se necesita v{_MIN_NODE_MAJOR}+)")

    cmd = ["node", "--test"]
    if major < _STRIP_TYPES_BY_DEFAULT:
        cmd.insert(1, "--experimental-strip-types")
    # patrón entre comillas: lo expande node, no la shell (aquí no hay shell).
    cmd.append("*.test.ts")

    result = subprocess.run(cmd, cwd=_WEB_TESTS, capture_output=True, text=True,
                            encoding="utf-8", errors="replace",
                            timeout=300)
    if result.returncode != 0:
        # la salida del runner de node ya dice qué test falló y por qué.
        raise AssertionError(
            "la suite del backend web falló:\n"
            + result.stdout[-4000:]
            + result.stderr[-2000:]
        )


def test_el_reserializador_produce_protobuf_valido():
    """El `.phir` que reescribe el backend web lo lee el lector de Python.

    En TypeScript escritor y lector son del mismo autor y podrían compartir un
    malentendido; aquí lee la implementación de Python, independiente, y se
    comparan los dos módulos en formato de texto (que normaliza el orden de
    los `map`).
    """
    major = _node_major()
    if major is None or major < _MIN_NODE_MAJOR:
        omitir("node no disponible para re-serializar")
    from compiler.hir.stubs import load_hir_pb2
    from compiler.hir.wire import message_to_text
    pb = load_hir_pb2()

    original = os.path.join(_WEB_TESTS, "fixtures", "calc.phir")
    with tempfile.TemporaryDirectory() as tmp:
        reescrito = os.path.join(tmp, "reescrito.phir")
        cmd = ["node"]
        if major < _STRIP_TYPES_BY_DEFAULT:
            cmd.append("--experimental-strip-types")
        cmd += [os.path.join(_WEB_DIR, "main.ts"), original, "--reencode", reescrito]
        result = subprocess.run(cmd, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=120)
        assert result.returncode == 0, (
            f"el re-serializador falló:\n{result.stdout}\n{result.stderr}")

        def _leer(ruta):
            modulo = pb.Module()
            with open(ruta, "rb") as fh:
                modulo.ParseFromString(fh.read())   # falla si los bytes no valen
            return message_to_text(modulo)

        assert _leer(reescrito) == _leer(original), (
            "el .phir re-serializado no es equivalente al original")


def test_los_fixtures_phir_estan_presentes():
    """Los golden ``.phir`` del backend web (generados con ``--emit-hir``)
    viajan en el repo: sin ellos el lector se probaría solo contra sus propios
    bytes."""
    fixtures = os.path.join(_WEB_TESTS, "fixtures")
    esperados = ["prog.srcx", "prog.phir", "calc.srcx", "calc.phir",
                 "control.srcx", "control.phir",
                 "IO.phir", "IO.stdp.phir", "IO.stdpf.phir"]
    faltan = [f for f in esperados if not os.path.isfile(os.path.join(fixtures, f))]
    assert not faltan, f"faltan fixtures del backend web: {faltan}"


def test_los_fixtures_phir_estan_VERSIONADOS():
    """Tienen que estar en el REPOSITORIO, no solo en el disco: ``.gitignore``
    ignora ``*.phir`` salvo ``!test/web/fixtures/*.phir``. Se omite si no hay
    git o esto no es un repositorio."""
    git = shutil.which("git")
    if git is None:
        omitir("git no está instalado")
    fixtures = os.path.join(_WEB_TESTS, "fixtures")
    resultado = subprocess.run(
        [git, "ls-files", "--", fixtures],
        capture_output=True, text=True,
        encoding="utf-8", errors="replace", cwd=_REPO_ROOT, timeout=60,
    )
    if resultado.returncode != 0:
        omitir("no es un repositorio git")
    versionados = {os.path.basename(line) for line in
                   resultado.stdout.splitlines() if line}
    esperados = {"prog.srcx", "prog.phir", "calc.srcx", "calc.phir",
                 "control.srcx", "control.phir",
                 "IO.phir", "IO.stdp.phir", "IO.stdpf.phir"}
    faltan = sorted(esperados - versionados)
    assert not faltan, (
        f"estos fixtures existen en el disco pero NO están versionados: "
        f"{faltan}. Un clon limpio no podría correr la suite del backend web "
        "-> git add test/web/fixtures")


def test_el_backend_web_no_depende_de_node_en_src():
    """``web/src/`` tiene que poder correr en el navegador: no importa módulos
    de node (el CLI y las pruebas sí pueden)."""
    src = os.path.join(_WEB_DIR, "src")
    ofensores = []
    for carpeta, _dirs, archivos in os.walk(src):
        for nombre in archivos:
            if not nombre.endswith(".ts"):
                continue
            ruta = os.path.join(carpeta, nombre)
            with open(ruta, encoding="utf-8") as fh:
                for n, linea in enumerate(fh, 1):
                    if "node:" in linea and ("import" in linea or "require" in linea):
                        ofensores.append(f"{os.path.relpath(ruta, _REPO_ROOT)}:{n}")
    assert not ofensores, (
        "web/src/ no puede importar módulos de node (rompe el target navegador): "
        + ", ".join(ofensores)
    )


def _enums_del_proto() -> dict:
    """``{nombre: {MIEMBRO: numero}}`` leídos del texto del ``.proto``: la
    prueba tiene que correr sin protobuf instalado."""
    import re

    ruta = os.path.join(_REPO_ROOT, "compiler", "hir", "proto", "hir.proto")
    with open(ruta, encoding="utf-8") as fh:
        texto = fh.read()
    texto = re.sub(r"//[^\n]*", "", texto)          # los comentarios estorban

    enums = {}
    for m in re.finditer(r"\benum\s+(\w+)\s*\{(.*?)\}", texto, re.S):
        nombre, cuerpo = m.group(1), m.group(2)
        enums[nombre] = {k: int(v) for k, v in
                         re.findall(r"(\w+)\s*=\s*(\d+)\s*;", cuerpo)}
    return enums


def _espejos_del_web() -> dict:
    """``{nombre: {MIEMBRO: numero}}`` leídos de ``web/src/hir/schema.ts``."""
    import re

    ruta = os.path.join(_WEB_DIR, "src", "hir", "schema.ts")
    with open(ruta, encoding="utf-8") as fh:
        texto = fh.read()
    texto = re.sub(r"//[^\n]*", "", texto)
    texto = re.sub(r"/\*.*?\*/", "", texto, flags=re.S)

    espejos = {}
    for m in re.finditer(r"export const (\w+) = \{(.*?)\} as const;", texto, re.S):
        nombre, cuerpo = m.group(1), m.group(2)
        espejos[nombre] = {k: int(v) for k, v in
                           re.findall(r"(\w+)\s*:\s*(\d+)\s*,", cuerpo)}
    return espejos


def test_el_espejo_del_backend_web_coincide_con_el_proto():
    """``schema.ts`` copia a mano los enums del ``.proto``: no pueden divergir.

    Un número RESERVADO en el ``.proto`` es peor que uno ausente en el espejo:
    reutilizarlo haría que los dos lados leyeran el mismo byte como cosas
    distintas.
    """
    import re

    proto = _enums_del_proto()
    espejos = _espejos_del_web()

    for nombre in ("TypeKind", "SymbolKind", "HookKind"):
        assert nombre in proto, f"el .proto perdió el enum {nombre}"
        assert nombre in espejos, f"schema.ts no declara {nombre}"

        sobran = {k: v for k, v in espejos[nombre].items()
                  if proto[nombre].get(k) != v}
        assert not sobran, (
            f"schema.ts declara en {nombre} lo que el .proto no: {sobran}. "
            "El espejo tiene que copiar el .proto, no adelantarse a él")

    # los números RESERVADOS del .proto no pueden reaparecer en el espejo
    ruta = os.path.join(_REPO_ROOT, "compiler", "hir", "proto", "hir.proto")
    with open(ruta, encoding="utf-8") as fh:
        crudo = re.sub(r"//[^\n]*", "", fh.read())
    for m in re.finditer(r"\benum\s+(\w+)\s*\{(.*?)\}", crudo, re.S):
        nombre, cuerpo = m.group(1), m.group(2)
        if nombre not in espejos:
            continue
        reservados = {int(n) for linea in re.findall(r"reserved\s+([^;]+);", cuerpo)
                      for n in re.findall(r"\b(\d+)\b", linea)}
        usados = reservados & set(espejos[nombre].values())
        assert not usados, (
            f"schema.ts usa en {nombre} números que el .proto tiene RESERVADOS: "
            f"{sorted(usados)}")


def test_el_espejo_del_web_no_se_queda_sin_hooks():
    """Sin esto, un hook nuevo llega al lector como ``__hook11__``: no revienta,
    solo enseña un diagnóstico que no nombra nada real."""
    import re

    ruta = os.path.join(_WEB_DIR, "src", "hir", "schema.ts")
    with open(ruta, encoding="utf-8") as fh:
        texto = fh.read()
    nombrados = set(re.findall(r"\[HookKind\.(\w+),", texto))
    declarados = set(_espejos_del_web()["HookKind"])
    faltan = declarados - nombrados
    assert not faltan, (
        f"HOOK_KIND_NAMES no nombra estos hooks: {sorted(faltan)}")
