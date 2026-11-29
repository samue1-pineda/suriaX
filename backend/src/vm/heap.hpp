// Un objeto del monton de la VM.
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
#include "text.hpp"

namespace suriax::mir::vm {

// Un objeto del monton: los campos de un struct (o las celdas de un bloque de
// 'mem'), por indice.
//
// El valor de un objeto es un HANDLE, no el objeto: asi cabe en un registro y
// se pasa como un entero. El handle son dos mitades:
//
//     bits 0..31   el indice del objeto en el monton
//     bits 32..62  su GENERACION
//
// Liberar un objeto devuelve su hueco a una lista y sube su generacion, asi
// que el hueco se reutiliza sin que un handle viejo lo alcance: el objeto
// nuevo tiene otra generacion y el acceso por el handle viejo es RT003 (uso
// despues de liberar), no una lectura del objeto de otro. La generacion
// empieza en 1: ningun handle vale 0 (una celda sin usar) ni -1 (un campo
// cedido, un 'null'), y un entero pequeno nunca parece un handle.
//
// No hay recolector: cada objeto tiene UN dueno —ligar copia— y muere donde
// muere su dueno. Es el modelo de propiedad del lenguaje; la VM solo cumple
// lo que el MIR le dice ('Free', 'Copy').
struct HeapObject {
    std::vector<Value> campos;
    // Un bloque de 'byte' guarda sus celdas AQUI, una por byte, y no en
    // 'campos' (8 bytes cada una): es lo que hace que un archivo de 1 MB
    // ocupe 1 MB. Es tambien el 'uint8_t*' que ve un '#extern cpp'.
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
