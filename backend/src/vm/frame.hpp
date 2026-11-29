// Un marco de llamada (slots y registros) y la profundidad maxima de llamadas.
#pragma once

#include "suriax/mir/vm.hpp"
#include "suriax/mir/externo.hpp"
#include "suriax/mir/rutas.hpp"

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

// Profundidad maxima de llamadas. Una recursion sin caso base agotaria la
// pila del PROCESO y se llevaria por delante al que ejecuta; con un limite
// se convierte en un error con posicion, que es lo que hace el interprete.
inline constexpr std::size_t kMaxDepth = 4096;
// Un marco: los slots del programa y los registros virtuales del MIR. Dos
// vectores planos y no un mapa — los indices son densos y consecutivos, que
// es justo la propiedad por la que el MIR usa registros numerados.
struct Frame {
    std::vector<Value> slots;
    std::vector<Value> regs;
    // un byte por slot, solo si la funcion mueve o libera algun local:
    // 0 vivo, 1 movido, 2 liberado (el 'CellState' del interprete)
    std::vector<std::uint8_t> estado;
    const Function* fn = nullptr;
};

}  // namespace suriax::mir::vm
