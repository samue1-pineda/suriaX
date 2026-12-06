# `runtime/logic_mem` — núcleo de memoria en C++

La máquina de estados de las celdas (`LIVE`/`MOVED`/`FREED`) en C++ puro
(`include/mem_core.hpp`) y su binding pybind11 (`cxx_entry.cpp`, módulo
`memory_c`), que el intérprete usa si está compilado. Se construye con el
CMake único del repositorio (`cmake -S . -B build && cmake --build build`).

Diseño: [`docs/source/internals/interpreter.md`](../../docs/source/internals/interpreter.md), sección *El backend nativo de memoria*.
