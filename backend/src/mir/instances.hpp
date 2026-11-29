// La MONOMORFIZACION (Instancias): una funcion del MIR por cada juego de tipos concretos con que se llama a una generica.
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
#include "shapes.hpp"

namespace suriax::mir::lowering {

// MONOMORFIZACION: cada funcion generica se baja una vez por cada juego de
// tipos concretos con que se la llama ('Vector<Punto>.push' y
// 'Vector<int>.push' son dos funciones del MIR), como en C++ y en Rust.
//
// Es lo que deja saber, al compilar, si un 'T' es un objeto propio —que hay
// que copiar al guardarlo y liberar al soltarlo— o un escalar. Sin esto la
// VM bajaba una sola version para todo 'T' y no podia liberar nada de lo que
// un 'Vector<Punto>' guardaba.
//
// Los tipos concretos no viajan en la llamada: se DEDUCEN unificando la
// firma de la funcion con los tipos que el HIR anota en los argumentos y en
// el resultado ('vec.dynamic<C>(4)' devuelve 'Vector<C>', luego T = C).
class Instances {
public:
    Instances(const hir::Image& image, const hir::Program& resolved,
               Program& program, Shapes& formas)
        : image_(image), resolved_(resolved), program_(program), formas_(formas) {}

    struct Pending {
        std::size_t base = 0;
        std::size_t indice = 0;
        Substitution sustitucion;
    };

    // Los parametros de tipo de una funcion: los declarados ('fn f<T>', los
    // del '@impl Vector<T>') y los que su firma usa sin declarar (un hook
    // como '__index__(Vector<T> ptr self, ...)' toma 'T' del receptor).
    const std::vector<std::string>& type_params_of(std::size_t base);

    // El indice de la funcion a llamar: la instancia de 'base' para estos
    // tipos concretos, o 'base' si no es generica o si algun parametro no se
    // pudo deducir (entonces se baja como antes: sin copiar ni liberar 'T').
    int instance_for(int base, const std::vector<const pb::Type*>& args,
             const pb::Type* resultado);

    // Los tipos concretos de una instancia (nullptr si no es una).
    const Substitution* substitution_of(std::size_t indice) const;

    // La funcion base (la del HIR) de un indice del programa.
    std::size_t base_of(std::size_t indice) const;

    // Las instancias pedidas pasan al programa. Se hace ENTRE funciones y
    // nunca a mitad de una: el lowering tiene una referencia a la funcion
    // que baja, y hacer crecer el vector la dejaria colgando.
    void dump();

    bool has_pending() const;
    Pending next_pending();

private:
    // ¿Queda en 't' un nombre suelto que ninguna unidad declara (un 'T')?
    bool has_type_param(const pb::Type& t) const;

    static void add_unique(std::vector<std::string>& ps, const std::string& p);

    // Casa 'patron' (con parametros) contra un tipo concreto y anota lo que
    // deduce. Tolera el prestamo implicito del receptor ('Vector<T> ptr'
    // contra 'Vector<C>') y el nullable ('T?' contra 'C').
    static void unify(const pb::Type& patron, const pb::Type& concrete,
                         const std::vector<std::string>& ps, Substitution& s);

    // Tope de instancias: una recursion polimorfica ('f<T>' que llama a
    // 'f<Caja<T>>') no termina nunca; al llegar aqui se baja la base.
    static constexpr std::size_t kMaxInstancias = 4096;

    const hir::Image& image_;
    const hir::Program& resolved_;
    Program& program_;
    Shapes& formas_;
    std::unordered_map<std::size_t, std::vector<std::string>> parametros_;
    std::unordered_map<std::string, std::size_t> por_clave_;
    std::unordered_map<std::size_t, std::size_t> base_de_;
    std::unordered_map<std::size_t, Substitution> sustitucion_de_;
    std::vector<Function> nuevas_;
    std::deque<Pending> pendientes_;
};
// El '__free__' que declara el tipo 'dueno' (la funcion BASE, sin instanciar),
// o -1. El hook da el nombre; el dueño —el tipo de su primer parametro, en el
// pool de SU unidad— desempata entre dos tipos que declaran el suyo.
int destructor_of(const hir::Image& image, const hir::Program& resolved,
                  const std::string& dueno);

}  // namespace suriax::mir::lowering
