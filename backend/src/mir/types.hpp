// Consultas sobre los tipos del HIR: su tipo de registro en el MIR, si son escalares o cajas, la sustitucion de parametros de tipo y la unidad de un modulo.
#pragma once

#include "suriax/hir/view.hpp"
#include "suriax/mir/mir.hpp"

#include <algorithm>
#include <deque>
#include <unordered_set>
#include <map>
#include <set>
#include <unordered_map>
#include <memory>
#include <utility>
#include "diagnostics.hpp"

namespace suriax::mir::lowering {

// ¿'name' es un PARAMETRO de tipo de alguna declaracion del modulo ('T' de
// 'fn f<T>', de un '@impl Caja<T>' o de 'struct ... Caja<T>')?
bool declares_type_param(const pb::Module& module, const std::string& name);
// TypeKind del esquema -> tipo del MIR. Solo importa el ANCHO: 'bool', 'char'
// y un 'enum' sin payload son enteros en la maquina, y la distincion del
// lenguaje ya la verifico el frontend.
bool mir_type_of(const pb::Type& t, Type& out);
bool mir_type_of(const pb::Module& module, std::uint32_t type_id, Type& out);
// Un escalar del lenguaje: vive en un registro, no en el monton.
bool is_scalar(const pb::Type& t);
// 'T?' de un escalar: su valor es una CELDA (o -1, null).
bool is_box(const pb::Type& t);
// El primer code point de un texto UTF-8 (0 si esta vacio).
std::uint32_t first_code_point(const std::string& texto);
// Una SUSTITUCION de parametros de tipo: 'T' -> 'Punto'. Vacia fuera de un
// generico. Es lo que hace concreta una instancia (ver 'Instances').
using Substitution = std::map<std::string, pb::Type>;
// 'T' -> su tipo concreto, en profundidad ('T ptr mutable' -> 'Punto ptr
// mutable', 'Vector<T>' -> 'Vector<Punto>'). Los nombres del HIR ya son
// CANONICOS —los de una libreria llevan su unidad ('punto.Punto') y los del
// programa van sueltos— asi que un tipo sustituido se puede usar en
// cualquier unidad sin reescribirlo.
pb::Type substitute(const pb::Type& t, const Substitution& s);
// ¿El alias de una unidad ('array.vector') nombra la unidad 'prefijo'
// ('vector')? Se compara el ultimo tramo: la identidad de un tipo la pone el
// '#export' de su archivo, sin el paquete que lo contiene.
bool alias_is(const std::string& alias, const std::string& prefijo);
// La unidad (y su modulo) de una funcion resuelta.
const pb::Module* unit_module(const hir::Image& image, const std::string& alias);
// El pool de tipos es el de la UNIDAD de la funcion: un 'type_id' no
// significa lo mismo en dos unidades distintas, y bajar con el pool
// equivocado produciria un MIR con los tipos cambiados.
const pb::Module& module_of(const hir::Image& image, const std::string& unit);

}  // namespace suriax::mir::lowering
