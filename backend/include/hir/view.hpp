// Vistas del HIR leido (la legible y el resumen, byte-identicas a las de
// Python) y la recogida de los bloques '#extern cpp'.
#pragma once

#include <cstdint>
#include <ostream>
#include <string>
#include <vector>

#include "hir/loader.hpp"

namespace suriax::hir {

// Un nodo que el lector no supo interpretar, con su posicion.
struct Unknown {
    std::string what;  // 'Expr' | 'Stmt' | 'Decl'
    std::string node;  // el caso del oneof, o "vacio" si no habia ninguno
    std::uint32_t line = 0;
    std::uint32_t col = 0;
};

// 'Type' -> notacion de suriaX ('int ptr mutable', 'T?', 'error int',
// 'Vector<int>'), con todo lo que participa de la identidad del tipo. Copia
// de 'compiler/hir/pretty.format_type'.
std::string format_type(const pb::Type& type);

// Identidad estructural de un tipo como cadena canonica (espejo de
// 'runtime/interpreter/hook/dispatch.type_key'): la clave de las
// conversiones.
std::string type_key(const pb::Type& type);

// Escribe la vista legible del modulo en 'out', en streaming. Los nodos no
// reconocidos se acumulan en 'unknown'.
void write_pretty(const pb::Module& module, std::ostream& out,
                  std::vector<Unknown>& unknown);

// Escribe el resumen del modulo: simbolos, hooks e items.
void write_summary(const pb::Module& module, std::ostream& out);

// Un bloque '#extern cpp{ ... }' que cruzo la frontera.
struct ExternBlock {
    std::string unit;    // alias de la unidad ("" = el main)
    std::string source;  // el .srcx de esa unidad, para el '#line'
    std::string target;  // hoy solo "cpp"
    std::string raw;     // el C++ tal cual lo capturo el lexer
    std::uint32_t line = 0;
    std::uint32_t col = 0;
    // Lo que su 'requires(...)' pide para compilar y enlazar ('-lX11').
    std::vector<std::string> banderas;
};

// Los bloques '#extern' de todas las unidades, en el orden en que el
// interprete las inicializa (el main al final).
std::vector<ExternBlock> collect_extern(const Image& image);

// Escribe los bloques como una unidad de traduccion de C++, cada uno tras un
// '#line' que apunta al '.srcx' del usuario. Devuelve false, con el porque en
// 'error', si algun bloque declara un target que no es "cpp".
bool write_extern_cpp(const std::vector<ExternBlock>& blocks, std::ostream& out,
                      std::string& error);

}  // namespace suriax::hir
