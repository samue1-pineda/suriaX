// Un objeto del monton de la VM.
#pragma once

#include "mir/vm.hpp"
#include "mir/externo.hpp"
#include "mir/rutas.hpp"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <filesystem>
#include <fstream>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <iomanip>
#include <sstream>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>
#include "text.hpp"

namespace suriax::mir::vm {

// Un objeto del monton: los campos de un struct o las celdas de un bloque de
// 'mem', por indice. Su handle lleva el indice en los bits 0..31 y la
// generacion en los bits 32..62; la generacion empieza en 1, asi que ningun
// handle vale 0 ni -1.
struct HeapObject {
    std::vector<Value> campos;
    // Un bloque de 'byte' guarda sus celdas aqui, una por byte (es el
    // 'uint8_t*' que ve un '#extern cpp').
    std::vector<std::uint8_t> octetos;
    std::uint32_t generacion = 1;
    std::int32_t layout = -1;        // su FORMA (Program::layouts)
    std::int32_t elem_layout = -1;   // bloque: la forma de sus celdas
    bool vivo = false;
    bool block = false;
    bool de_bytes = false;           // bloque de 'byte': las celdas son 'octetos'

    std::size_t cells() const { return de_bytes ? octetos.size() : campos.size(); }
};

}  // namespace suriax::mir::vm
