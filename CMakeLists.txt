# suriaX: el unico build del lado nativo (backend C++ y modulos pybind11 de
# runtime/). La logica vive en cmake/ (ver docs/source/internals/vm.md).

cmake_minimum_required(VERSION 3.20)

# La version se lee de 'version.py', su fuente unica, con una regex: CMake
# corre antes de que haya un interprete de Python garantizado.
file(READ "${CMAKE_CURRENT_SOURCE_DIR}/version.py" _suriax_version_py)
string(REGEX MATCH "VERSION[ \t]*=[ \t]*\"([0-9]+\.[0-9]+\.[0-9]+)\""
       _suriax_version_match "${_suriax_version_py}")
if(NOT CMAKE_MATCH_1)
    message(FATAL_ERROR
        "no se pudo leer VERSION de version.py: es la fuente unica de la "
        "version del proyecto y su formato tiene que ser VERSION = \"X.Y.Z\"")
endif()
set(SURIAX_VERSION "${CMAKE_MATCH_1}")

# El estandar de C++ tambien sale de 'version.py' (CXX_STANDARD): uno solo
# para todo el proyecto, incluidos los '#extern cpp'. Pasar otro con
# -DSURIAX_CXX_STANDARD es un error.
string(REGEX MATCH "CXX_STANDARD[ \t]*=[ \t]*\"([0-9]+)\""
       _suriax_cxx_match "${_suriax_version_py}")
if(NOT CMAKE_MATCH_1)
    message(FATAL_ERROR
        "no se pudo leer CXX_STANDARD de version.py: es la fuente unica del "
        "estandar de C++ y su formato tiene que ser CXX_STANDARD = \"NN\"")
endif()
if(DEFINED CACHE{SURIAX_CXX_STANDARD} AND
   NOT "$CACHE{SURIAX_CXX_STANDARD}" STREQUAL "${CMAKE_MATCH_1}")
    message(FATAL_ERROR
        "SURIAX_CXX_STANDARD=$CACHE{SURIAX_CXX_STANDARD}, pero el proyecto usa "
        "C++${CMAKE_MATCH_1} en todas partes (version.py, CXX_STANDARD). "
        "Mezclar estandares rompe el enlace con '#extern cpp' y los modulos "
        "nativos. Borra la cache (rm -rf build) o cambia version.py si de "
        "verdad hay que migrar TODO el proyecto.")
endif()
set(SURIAX_CXX_STANDARD "${CMAKE_MATCH_1}")
unset(_suriax_version_py)

project(suriaX
    VERSION ${SURIAX_VERSION}
    DESCRIPTION "Lado nativo de suriaX: backend de memoria y backend C++ (HIR, MIR, VM)"
    LANGUAGES CXX
)

list(APPEND CMAKE_MODULE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/cmake")

include(Options)
include(NativeModule)
include(Discover)
include(Backend)

# Python + pybind11 se resuelven una vez para todos los modulos.
if(SURIAX_BUILD_NATIVE)
    include(Python)
endif()

# --- modulos nativos: convencion sobre configuracion --------------------------
suriax_discover_native_modules(
    ROOT "${CMAKE_CURRENT_SOURCE_DIR}/runtime"
    OUT_TARGETS suriax_native_targets
)

# Un objetivo para construirlos todos ('--target suriax-native').
add_custom_target(suriax-native)
if(suriax_native_targets)
    add_dependencies(suriax-native ${suriax_native_targets})
endif()

# --- backend C++: lector del HIR, lowering a MIR, verificacion y VM ----------
suriax_add_backend(
    ROOT  "${CMAKE_CURRENT_SOURCE_DIR}/backend"
    PROTO "${CMAKE_CURRENT_SOURCE_DIR}/compiler/hir/proto/hir.proto"
)

# --- suite de pruebas del repo desde CMake ------------------------------------
if(Python3_EXECUTABLE)
    add_custom_target(suriax-test
        COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/test/main.py"
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
        COMMENT "suriaX: ejecutando la suite completa (test/main.py)"
        USES_TERMINAL
    )
    if(suriax_native_targets)
        # Con memoria nativa disponible, la suite la ejercita: compilar antes.
        add_dependencies(suriax-test suriax-native)
    endif()
    if(TARGET suriax-hir)
        # El diferencial del backend necesita el binario: sin el, se omite.
        add_dependencies(suriax-test suriax-hir)
    endif()
endif()

suriax_print_summary("${suriax_native_targets}")
