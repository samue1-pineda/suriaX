// Los code points de una cadena UTF-8 (el 'char' de suriaX es un punto de codigo).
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
#include "numeric.hpp"

namespace suriax::mir::vm {

// Los CODE POINTS de una cadena UTF-8. El 'char' de suriaX es un punto de
// codigo, no un byte: 'len' cuenta puntos y 's[i]' devuelve el i-esimo, y las
// dos preguntas tienen que contar lo mismo.
inline std::vector<std::uint32_t> code_points(const std::string& texto) {
    std::vector<std::uint32_t> salida;
    for (std::size_t i = 0; i < texto.size();) {
        const unsigned char c = static_cast<unsigned char>(texto[i]);
        std::size_t largo = 1;
        std::uint32_t punto = c;
        if ((c & 0xE0u) == 0xC0u) { largo = 2; punto = c & 0x1Fu; }
        else if ((c & 0xF0u) == 0xE0u) { largo = 3; punto = c & 0x0Fu; }
        else if ((c & 0xF8u) == 0xF0u) { largo = 4; punto = c & 0x07u; }
        for (std::size_t j = 1; j < largo && i + j < texto.size(); ++j) {
            punto = (punto << 6) |
                    (static_cast<unsigned char>(texto[i + j]) & 0x3Fu);
        }
        salida.push_back(punto);
        i += largo;
    }
    return salida;
}
// Una cadena vista como code points (ver 'Machine::puntos_').
struct CodePoints {
    bool ascii = true;
    std::size_t largo = 0;
    std::vector<std::uint32_t> puntos;   // vacio si 'ascii'
};

}  // namespace suriax::mir::vm
