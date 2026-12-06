# Python3 + pybind11, resueltos una vez para todo el repo. El modulo nativo se
# compila con el mismo interprete que lo importara (manda el entorno virtual
# activo), y los errores traen el comando exacto que los arregla.

include_guard(GLOBAL)

set(Python3_FIND_VIRTUALENV FIRST)
find_package(Python3 REQUIRED COMPONENTS Interpreter Development.Module)

# pybind11 instalado con pip lleva su config de CMake dentro del paquete: se
# le pregunta al interprete donde esta.
if(NOT pybind11_DIR)
    execute_process(
        COMMAND "${Python3_EXECUTABLE}" -m pybind11 --cmakedir
        OUTPUT_VARIABLE _suriax_pybind11_dir
        OUTPUT_STRIP_TRAILING_WHITESPACE
        ERROR_QUIET
        RESULT_VARIABLE _suriax_pybind11_found
    )
    if(_suriax_pybind11_found EQUAL 0 AND EXISTS "${_suriax_pybind11_dir}")
        set(pybind11_DIR "${_suriax_pybind11_dir}" CACHE PATH
            "Config de CMake de pybind11 (detectada vía el intérprete)" FORCE)
        message(STATUS "suriaX: pybind11 detectado en ${pybind11_DIR}")
    endif()
    unset(_suriax_pybind11_dir)
    unset(_suriax_pybind11_found)
endif()

find_package(pybind11 CONFIG QUIET)
if(NOT pybind11_FOUND)
    message(FATAL_ERROR
        "suriaX: no se encontró pybind11 para '${Python3_EXECUTABLE}'.\n"
        "  -> ${Python3_EXECUTABLE} -m pip install pybind11\n"
        "  (o instálalo con tu gestor de paquetes y reconfigura con "
        "-Dpybind11_DIR=<ruta>)")
endif()

message(STATUS
    "suriaX: Python ${Python3_VERSION} (${Python3_EXECUTABLE}) + pybind11 ${pybind11_VERSION}")
