// Un marco de llamada (slots y registros) y la profundidad maxima de llamadas.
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

namespace suriax::mir::vm {

// Profundidad maxima de llamadas: una recursion sin caso base da un error con
// posicion en vez de agotar la pila del proceso.
inline constexpr std::size_t kMaxDepth = 4096;
// Un marco: los slots del programa y los registros virtuales del MIR, en dos
// vectores planos (los indices son densos).
struct Frame {
    std::vector<Value> slots;
    std::vector<Value> regs;
    // Un byte por slot, solo si la funcion mueve o libera algun local:
    // 0 vivo, 1 movido, 2 liberado (el 'CellState' del interprete).
    std::vector<std::uint8_t> estado;
    const Function* fn = nullptr;
};

}  // namespace suriax::mir::vm
