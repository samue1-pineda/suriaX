// Verificacion de propiedad sobre el CFG del MIR: analisis de flujo hacia
// adelante con un reticulo por slot (NoInicializado -> Vivo -> Movido, y
// QuizaMovido como union). Los prestamos se siguen dentro de un bloque.
#pragma once

#include <cstdint>
#include <ostream>
#include <string>
#include <vector>

#include "mir/mir.hpp"

namespace suriax::mir {

// Un problema encontrado, redactado. 'certain' distingue "pasa siempre" de
// "pasa por algun camino".
struct Finding {
    std::string function;
    std::string what;
    std::uint32_t line = 0;
    std::uint32_t col = 0;
    bool certain = true;
};

// Recorre el programa entero. Lista vacia = el MIR respeta la propiedad.
std::vector<Finding> verify(const Program& program);

void write_findings(const std::vector<Finding>& findings, std::ostream& out);

}  // namespace suriax::mir
