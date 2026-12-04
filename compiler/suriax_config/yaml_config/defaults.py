"""La configuración por defecto y su archivo generado."""

from __future__ import annotations

import os
from typing import Optional
from .. import dependencies as deps


CONFIG_FNAME = ".suriaX_config.yaml"


def default_config() -> dict:
    """Esquema del formato de compilación con la información que cada fase
    necesita: toolchain, target, salidas (volcados/logs/caché) y búsqueda de
    librerías nativas.
    """
    return {
        "version": 2,
        # target de ejecución. Todos parten del MISMO HIR (el contrato que
        # desacopla el frontend de sus consumidores, ver ARCHITECTURE.md):
        #   native  -> HIR -> MIR -> la VM de C++ (suriax-hir): COMPILADO
        #   wasm    -> el target web, artefacto .wasm
        #   interp  -> HIR -> intérprete tree-walk en Python (runtime/interpreter/)
        # Por defecto se COMPILA: '--run' (y 'python main.py archivo.srcx',
        # que lo agrega) ejecuta en la VM. Para interpretar por defecto se
        # escribe 'target: interp', y '--run compiler|interpreter' manda
        # sobre el yaml. Sin la VM construida se interpreta con un aviso.
        "target": "wasm" if deps.IS_WEB else "native",  # native | wasm | interp
        "platform": (
            "win32" if deps.IS_WIN32 else "linux" if deps.IS_LINUX else
            "macos" if deps.IS_MACOS else "unknown"
        ),
        "optimization": "O0",  # O0 | O1 | O2 | O3

        # --- toolchain: lo que hace falta para COMPILAR, no para usar el
        # compilador. Todo lo de aqui es del compilador (suriaX); las
        # herramientas que lo rodean (suriniX) no ponen nada en esta seccion.
        #
        # El target nativo es la VM de bytecode con JIT; LLVM no esta en la
        # ruta de generacion de codigo (ver ARCHITECTURE.md), asi que aqui no
        # hay nada suyo que configurar.
        "toolchain": {
            "linker": deps.detect_linker(),
            "sysroot": os.environ.get("SURIAX_SYSROOT", ""),

            # --- '#extern cpp' / '#extern c': un COMPILADOR, no un build
            # system. Traer codigo de C++ no puede exigirle al usuario un
            # CMake ni un Makefile: se detecta el compilador que ya tiene y
            # se invoca. Vacio = detectar; escrito = usar ese y no buscar.
            "cxx_compiler": deps.detect_cxx(),
            "c_compiler": deps.detect_cc(),
            # rutas de cabeceras para los bloques '#extern' (cada una entra
            # como '-I<ruta>'). Aqui va lo que un tercero instalo en un sitio
            # que el compilador no mira por defecto.
            "include_c_paths": [],
            # banderas que el USUARIO anade a la compilacion de sus bloques.
            # Es donde vive '-lGL', '-lX11' o '-pthread': dependen de la
            # maquina y de lo que el bloque use, no del lenguaje.
            "cxx_flags": [],
            "c_flags": [],
        },

        # --- target detallado: triple/arch/artefacto + opciones wASM ---
        "codegen": {
            "triple": deps.detect_target_triple(),
            "arch": deps.machine_arch(),
            "artifact": deps.default_artifact(),   # o | exe | wasm
            "wasm": {
                "enabled": deps.IS_WEB,
                "stack_size": 1048576,
                "export_all": False,
            },
        },

        # --- salidas del compilador (cada tipo en su carpeta) ---
        "output": {
            "dumps_dir": "./dumps",   # volcados: AST .json, tokens .txt
            "build_dir": "./build",   # artefactos del build (futuro suriniX)
        },
        "logging": {
            "dir": "./log",          # <fuente>.log (por archivo) + notes.jsonl / errors.jsonl
            "enabled": True,
        },
        "cache": {
            "dir": "./build/cache",  # entrada al runtime system / suriniX
            "enabled": True,
        },

        # --- intérprete tree-walk (target 'interp'): consume el HIR ---
        # Knobs modificables por el usuario. Solo tienen efecto con
        # 'target: interp' (o 'python compiler/main.py archivo.srcx --run').
        # Diseño: runtime/interpreter/ARQUITECTURA.md.
        "interpreter": {
            "entry": "main",         # función de entrada a ejecutar
            "trace_memory": False,   # traza regiones/move en runtime (educativo)
            "max_steps": 0,          # 0 = sin límite; guarda contra bucles infinitos
        },

        # --- visualización: qué etapas volcar (objetivo educativo) ---
        "visualization": {
            "stages": [],        # p.ej. ["tokens", "ast", "hir", "mir", "bytecode"]
            "format": "text",    # text | json | dot
        },

        # --- librerías nativas: búsqueda de .libsrx y bindings C++ ---
        # Rutas RELATIVAS A LA RAÍZ DEL PROYECTO (donde vive este yaml).
        # Por defecto solo './lib'; el usuario añade las suyas aquí.
        "libraries": {
            "libsrx_paths": ["./lib"],
            "extern_cpp_include": [],   # headers C++ para '#extern cpp{}'
            "bindings": [],             # módulos pybind11 a enlazar
        },

        # --- extensiones del proyecto (HTIMS) -------------------------------
        # Las declara 'extends.srcx' (manifiesto en la raíz: logic_dir C++ /
        # calls_dir Python) o se escriben a mano aquí:
        #
        #   project: "MiJuego"
        #   extensions:
        #     - path: "plugins/physics.py"
        #
        # 'project' lo DECLARA la extensión ('PROJECT = "MiJuego"' en su .py,
        # no el nombre de los archivos); escribirlo a mano solo tiene efecto
        # en un proyecto que no declara ninguna. El descubrimiento corre ANTES
        # del léxico y vive en 'compiler/suriax_htims/' — este paquete solo define el esquema.
        "project": "",
        "extensions": [],

        "paths": {
            "input": "",
            "output": "out",
        },
        "flags": {
            "is_web": deps.IS_WEB,
        },
    }


def generate_config(path: Optional[str] = None, *, overwrite: bool = False) -> str:
    """Genera el ``.suriaX_config.yaml`` por defecto y devuelve su ruta.

    No sobreescribe un archivo existente salvo ``overwrite=True``.
    """
    import yaml  # local: pyyaml es una dependencia verificada aparte

    target = path or os.path.join(os.getcwd(), CONFIG_FNAME)
    if os.path.exists(target) and not overwrite:
        return target

    with open(target, "w", encoding="utf-8") as fh:
        yaml.safe_dump(default_config(), fh, sort_keys=False, allow_unicode=True)
    return target
