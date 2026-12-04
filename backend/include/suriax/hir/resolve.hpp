// Resolucion del HIR: cada funcion con sus slots, a que se resuelve cada
// llamada y que destructor corre cada bloque. Apunta al arbol de la 'Image';
// lo que no se resuelve se acumula con su posicion.
#pragma once

#include <cstdint>
#include <ostream>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "suriax/hir/loader.hpp"

namespace suriax::hir {

// A que se resolvio un sitio de llamada.
enum class CallTarget {
    // Funcion con cuerpo en alguna unidad: 'index' la nombra.
    Function,
    // Prototipo sin cuerpo ('fn __write__(str) -> void;'): lo aporta quien
    // ejecuta. No es un fallo.
    Host,
    // Despacha por hook ('print(x)', 'x[i]'): el nodo trae su 'HookRef'.
    Hook,
    // Metodo de un tipo ('v.push(x)'), indexado por (dueno, nombre).
    Method,
    // Hook nativo de un primitivo ('len(s)', 's[i]'): lo implementa el
    // backend (SEM006: ninguna unidad puede declararlo).
    Native,
    // Constructor de una variante con payload ('Nodo.Literal(5)').
    Variant,
    // No se pudo decidir.
    Unresolved,
};

const char* to_string(CallTarget target);

// Un slot del marco: parametros primero y locales despues, en un solo
// espacio de indices.
struct Slot {
    std::string name;
    std::uint32_t type_id = 0;
    bool parameter = false;
};

// Un sitio de llamada ya decidido.
struct Call {
    //: el nodo 'Call' del HIR (propiedad de la Unit): la identidad del sitio.
    //: La posicion no basta: en un f-string todas las llamadas llevan la del
    //: f-string.
    const pb::Expr* node = nullptr;
    std::uint32_t line = 0;
    std::uint32_t col = 0;
    std::string name;               // como se escribio ('stdp.println')
    CallTarget target = CallTarget::Unresolved;
    // Indice en 'Program::functions' si 'target' es Function; -1 si no.
    int index = -1;
    std::string detail;             // por que, cuando no se resolvio
};

// Una destruccion que el frontend inserto al cerrar un bloque.
struct Drop {
    std::string path;               // 'caja.dentro'
    // El hook que la ejecuta, como se lee: 'R.__free__'.
    std::string hook;
    bool bound = false;             // ¿esta en la tabla de la imagen?
};

// Una funcion de la imagen, con lo que el MIR necesita saber de ella.
struct Function {
    std::string unit;               // alias de la unidad ('IO.stdp'); "" = main
    std::string name;
    const pb::FunctionDecl* decl = nullptr;   // propiedad de la Unit
    // Posicion de la declaracion (vive en el 'Decl' que la envuelve).
    std::uint32_t line = 0;
    std::uint32_t col = 0;
    std::vector<Slot> slots;
    std::uint32_t result_type = 0;
    bool prototype = false;         // sin cuerpo: lo aporta el host
    std::vector<Call> calls;
    std::vector<Drop> drops;
    // Los nombres a los que el cuerpo les toma la direccion ('&n'): si son
    // escalares, el backend los guarda en una celda.
    std::vector<std::string> direcciones;
    // Los campos a los que el cuerpo les toma la direccion ('&p.x'): el
    // operando de cada '&', propiedad de la Unit.
    std::vector<const pb::Expr*> direcciones_de_campo;
};

// La imagen entendida.
struct Program {
    std::vector<Function> functions;
    // 'unidad::nombre' -> indice en 'functions' (la clave la construye 'key').
    std::unordered_map<std::string, std::size_t> index;
    // '(dueno, metodo)' -> indice: dos tipos pueden declarar 'get'. La misma
    // clave que 'SymbolTable.dunders'.
    std::unordered_map<std::string, std::size_t> methods;
    // Entrada del programa, o -1 si la imagen no declara 'main'.
    int entry = -1;
    // Lo que no se pudo resolver, con su posicion.
    std::vector<Call> unresolved;
    // Nodo 'Call' -> (funcion, sitio), para encontrar un sitio en O(1). Se
    // llena al terminar 'resolve'.
    std::unordered_map<const pb::Expr*, std::pair<std::size_t, std::size_t>>
        sites;

    static std::string key(const std::string& unit, const std::string& name);
    // El sitio ya decidido de ese nodo, o nullptr si 'resolve' no lo vio.
    const Call* site_of(const pb::Expr& node) const;
};

// Nombre local -> alias de la unidad que nombra, en 'unit': la resolucion de
// imports que hizo la Semantica ('ImportDirective.binding'/'unit').
using Bindings = std::unordered_map<std::string, std::string>;
Bindings bindings_of(const Unit& unit);

// Recorre la imagen y devuelve el programa resuelto. No falla: lo que no se
// entiende queda en 'unresolved'.
Program resolve(const Image& image);

// El programa resuelto en texto: una linea por funcion con sus slots, sus
// llamadas y sus destrucciones.
void write_resolved(const Program& program, std::ostream& out);

}  // namespace suriax::hir
