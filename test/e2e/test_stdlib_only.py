"""El compilador entero corre sin módulos externos.

Compilar, ver los diagnósticos y emitir el HIR funciona con una instalación
pelada de Python: el ``.phir`` se escribe con el codec propio
(``compiler/hir/{schema,wire}``). Se lanza el compilador con
``yaml``/``google.protobuf`` bloqueados a nivel de importación.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# lanzador que bloquea los módulos externos y luego ejecuta compiler/main.py
_BLOCKER = """
import sys, runpy
BLOCKED = {"yaml", "google", "google.protobuf", "google._upb"}

class Blocker:
    def find_spec(self, name, path=None, target=None):
        if name in BLOCKED or name.split(".")[0] in BLOCKED:
            raise ImportError(f"{name} bloqueado (prueba sin dependencias)")
        return None

sys.meta_path.insert(0, Blocker())
sys.argv = ["main.py"] + sys.argv[1:]
runpy.run_path(MAIN, run_name="__main__")
"""


def _run_without_deps(source: str, *args: str):
    """Compila ``source`` con yaml/protobuf bloqueados. -> (code, out, err)."""
    with tempfile.TemporaryDirectory(prefix="suriax-nodeps-") as tmp:
        src = os.path.join(tmp, "prog.srcx")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(source)
        runner = os.path.join(tmp, "runner.py")
        main_py = os.path.join(_REPO, "compiler", "main.py")
        with open(runner, "w", encoding="utf-8") as fh:
            fh.write(f"MAIN = {main_py!r}\n" + _BLOCKER)
        proc = subprocess.run([sys.executable, runner, src, *args],
                              capture_output=True, text=True,
                              encoding="utf-8", errors="replace", cwd=tmp,
                              timeout=120)
        return proc.returncode, proc.stdout, proc.stderr


def test_compila_un_programa_valido_sin_dependencias():
    code, out, err = _run_without_deps(
        "fn suma(int a, int b) -> int { return a + b; };\n"
        "fn main() -> int { return suma(1, 2); };"
    )
    assert code == 0, f"exit={code}\nstdout={out}\nstderr={err}"
    assert "frontend OK" in out, out


def test_diagnosticos_en_consola_sin_dependencias():
    """El caso que importa: los ERRORES se ven en consola sin módulos externos."""
    code, out, err = _run_without_deps("fn f() -> void { var int a = noexiste; };")
    combined = out + err
    assert code == 1, f"exit={code}\n{combined}"
    assert "SEM001" in combined, f"el código de error debe salir en consola:\n{combined}"
    assert "Traceback" not in combined, f"no debe haber traceback:\n{combined}"


def test_directivas_test_funcionan_sin_dependencias():
    for fase, marca in (("lexer", "#test lexer"), ("parser", "#test parser"),
                        ("ast", "#test ast"), ("sem", "#test sem")):
        code, out, err = _run_without_deps(
            f"#test {fase}\nfn f() -> int {{ return 1; }};"
        )
        assert code == 0, f"#test {fase} -> exit={code}\n{out}\n{err}"
        assert marca in out, f"#test {fase} no volcó su salida:\n{out[:200]}"


def test_el_hir_se_emite_SIN_protobuf():
    """``--emit-hir`` funciona con ``google.protobuf`` oculto. Que esos bytes
    sean protobuf de verdad lo comprueba ``test_hir_reproducible``."""
    code, out, err = _run_without_deps(
        "fn main() -> int { return 0; };", "--emit-hir",
    )
    combined = out + err
    assert code == 0, f"debía compilar sin protobuf, salió {code}:\n{combined}"
    assert "Traceback" not in combined, f"no debe haber traceback:\n{combined}"
    assert "protobuf" not in combined, (
        f"ya no debería pedir protobuf:\n{combined}")


def test_el_frontend_no_importa_modulos_externos():
    """Verificación estática: importar el frontend completo no arrastra
    ``yaml`` ni ``google.protobuf`` al espacio de módulos."""
    codigo = (
        "import sys\n"
        f"sys.path.insert(0, {os.path.join(_REPO, 'compiler')!r})\n"
        f"sys.path.insert(0, {_REPO!r})\n"
        "from compiler.lexer.lexer import Lexer\n"
        "from compiler.parse.parser import Parser\n"
        "from compiler.parse.typed_ast import resolve_types\n"
        "from compiler.sema import analyze\n"
        "externos = [m for m in sys.modules if m.split('.')[0] in ('yaml', 'google')]\n"
        "print('EXTERNOS:', externos)\n"
    )
    proc = subprocess.run([sys.executable, "-c", codigo], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert "EXTERNOS: []" in proc.stdout, (
        f"el frontend importó módulos externos: {proc.stdout}"
    )
