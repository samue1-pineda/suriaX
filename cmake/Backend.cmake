# suriax_add_backend(): el backend C++ (lector del HIR, MIR y VM), sin
# dependencias externas y opcional (SURIAX_BUILD_BACKEND=OFF).

include_guard(GLOBAL)

#[[
  suriax_add_backend(ROOT <dir del backend> PROTO <archivo .proto>)

  Deja dos objetivos:
    suriax_hir      libreria estatica: lector, vistas, MIR, verificacion y VM
    suriax-hir      el CLI (el que usan las pruebas)
]]
function(suriax_add_backend)
    cmake_parse_arguments(ARG "" "ROOT;PROTO" "" ${ARGN})
    if(NOT ARG_ROOT OR NOT ARG_PROTO)
        message(FATAL_ERROR "suriax_add_backend: ROOT y PROTO son obligatorios")
    endif()
    if(NOT SURIAX_BUILD_BACKEND)
        return()
    endif()

    # El modelo del HIR (backend/include/hir/hir_modelo.hpp) se genera desde
    # el .proto con utils/gen_hir_cpp.py y se guarda en el repositorio. Si el
    # .proto es mas nuevo que el modelo, se avisa.
    set(modelo "${ARG_ROOT}/include/hir/hir_modelo.hpp")
    if("${ARG_PROTO}" IS_NEWER_THAN "${modelo}")
        message(WARNING
            "suriaX: ${ARG_PROTO} es mas nuevo que el modelo C++ del HIR. "
            "Regeneralo: python utils/gen_hir_cpp.py")
    endif()

    add_library(suriax_hir STATIC
        "${ARG_ROOT}/src/loader.cpp"
        "${ARG_ROOT}/src/schema_v1.cpp"
        "${ARG_ROOT}/src/view.cpp"
        "${ARG_ROOT}/src/resolve.cpp"
        # El lowering HIR -> MIR (su header interno es lowering.hpp).
        "${ARG_ROOT}/src/mir/abi.cpp"
        "${ARG_ROOT}/src/mir/aggregates.cpp"
        "${ARG_ROOT}/src/mir/assignment.cpp"
        "${ARG_ROOT}/src/mir/blocks.cpp"
        "${ARG_ROOT}/src/mir/builtins.cpp"
        "${ARG_ROOT}/src/mir/calls.cpp"
        "${ARG_ROOT}/src/mir/cells.cpp"
        "${ARG_ROOT}/src/mir/conversions.cpp"
        "${ARG_ROOT}/src/mir/diagnostics.cpp"
        "${ARG_ROOT}/src/mir/drops.cpp"
        "${ARG_ROOT}/src/mir/enums.cpp"
        "${ARG_ROOT}/src/mir/exceptions.cpp"
        "${ARG_ROOT}/src/mir/expressions.cpp"
        "${ARG_ROOT}/src/mir/function.cpp"
        "${ARG_ROOT}/src/mir/function_values.cpp"
        "${ARG_ROOT}/src/mir/hooks.cpp"
        "${ARG_ROOT}/src/mir/indexing.cpp"
        "${ARG_ROOT}/src/mir/instances.cpp"
        "${ARG_ROOT}/src/mir/lower.cpp"
        "${ARG_ROOT}/src/mir/match.cpp"
        "${ARG_ROOT}/src/mir/names.cpp"
        "${ARG_ROOT}/src/mir/printer.cpp"
        "${ARG_ROOT}/src/mir/program_tables.cpp"
        "${ARG_ROOT}/src/mir/shapes.cpp"
        "${ARG_ROOT}/src/mir/statements.cpp"
        "${ARG_ROOT}/src/mir/strings.cpp"
        "${ARG_ROOT}/src/mir/temporaries.cpp"
        "${ARG_ROOT}/src/mir/type_queries.cpp"
        "${ARG_ROOT}/src/mir/types.cpp"
        "${ARG_ROOT}/src/mir/value_semantics.cpp"
        # La VM (su header interno es machine.hpp).
        "${ARG_ROOT}/src/vm/dispatch.cpp"
        "${ARG_ROOT}/src/vm/exceptions.cpp"
        "${ARG_ROOT}/src/vm/execution.cpp"
        "${ARG_ROOT}/src/vm/formatting.cpp"
        "${ARG_ROOT}/src/vm/heap.cpp"
        "${ARG_ROOT}/src/vm/host.cpp"
        "${ARG_ROOT}/src/vm/host_system.cpp"
        "${ARG_ROOT}/src/vm/host_text.cpp"
        "${ARG_ROOT}/src/vm/memory_blocks.cpp"
        "${ARG_ROOT}/src/vm/run.cpp"
        "${ARG_ROOT}/src/vm/string_pool.cpp"
        "${ARG_ROOT}/src/verify.cpp"
        "${ARG_ROOT}/src/externo.cpp"
        "${ARG_ROOT}/src/rutas.cpp"
    )
    # La VM se compila como una sola unidad de traduccion (grupo unity): por
    # separado, el bucle de despacho no ve las funciones que llama y la VM
    # pierde entre un 4 y un 6 % (ver docs/source/internals/vm.md).
    file(GLOB _suriax_vm_sources "${ARG_ROOT}/src/vm/*.cpp")
    set_source_files_properties(${_suriax_vm_sources} PROPERTIES UNITY_GROUP "vm")
    set_target_properties(suriax_hir PROPERTIES UNITY_BUILD ON UNITY_BUILD_MODE GROUP)

    target_include_directories(suriax_hir PUBLIC "${ARG_ROOT}/include")
    target_compile_features(suriax_hir PUBLIC cxx_std_${SURIAX_CXX_STANDARD})
    # '#extern cpp' compila el C++ del programa con el mismo estandar
    # (version.py) y carga la biblioteca con dlopen.
    target_compile_definitions(suriax_hir PRIVATE
        SURIAX_CXX_ESTANDAR="${SURIAX_CXX_STANDARD}")
    target_link_libraries(suriax_hir PUBLIC ${CMAKE_DL_LIBS})

    # Avisos: GCC/Clang -Wall -Wextra; MSVC /W4, y /utf-8 porque las fuentes
    # tienen comentarios en espanol (sin el, C4819).
    if(MSVC)
        target_compile_options(suriax_hir PUBLIC /W4 /utf-8 /permissive-)
    else()
        target_compile_options(suriax_hir PRIVATE -Wall -Wextra -Wswitch)
    endif()

    add_executable(suriax-hir "${ARG_ROOT}/tools/hir_tool.cpp")
    target_link_libraries(suriax-hir PRIVATE suriax_hir)
    # Pila de 16 MB: la VM ejecuta cada llamada de suriaX como una de C++ y
    # su tope es de 4096 marcos (kMaxDepth); con el MB de Windows el proceso
    # moria (0xC00000FD) antes de dar RT019.
    if(MSVC)
        target_link_options(suriax-hir PRIVATE /STACK:16777216)
    elseif(WIN32 AND CMAKE_CXX_SIMULATE_ID STREQUAL "MSVC")
        # clang con el ABI de MSVC enlaza con link.exe o lld-link: la opcion
        # es la de MSVC, no la de GNU ld.
        target_link_options(suriax-hir PRIVATE "LINKER:/STACK:16777216")
    elseif(WIN32)
        # MinGW (GNU ld).
        target_link_options(suriax-hir PRIVATE -Wl,--stack,16777216)
    endif()
    set_target_properties(suriax-hir PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    # Build de diagnostico: -DSURIAX_SANITIZE=address (ver Options.cmake).
    suriax_aplicar_sanitizadores(suriax_hir suriax-hir)

    message(STATUS "suriaX: backend C++ (HIR, MIR, VM) -> ${CMAKE_BINARY_DIR}/bin/suriax-hir")
    set(SURIAX_BACKEND_ENABLED TRUE PARENT_SCOPE)
endfunction()
