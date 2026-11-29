// El catalogo de FORMAS (Formas): que campos de cada tipo concreto son objetos propios.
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
#include "types.hpp"

namespace suriax::mir::lowering {

// El catalogo de FORMAS de la imagen: para cada tipo CONCRETO, que campos de
// sus objetos son objetos propios (ver 'Layout'). Uno solo para todo el
// programa: la forma de 'Vector<Punto>' es la misma desde cualquier funcion.
class Shapes {
public:
    Shapes(const hir::Image& image, Program& program)
        : image_(image), program_(program) {}

    // La declaracion de un tipo nominal por su nombre canonico. Suelto = del
    // programa principal; 'unidad.Nombre' = de esa libreria.
    struct Declaration {
        const pb::Module* modulo = nullptr;
        const pb::StructDecl* estructura = nullptr;
        const pb::EnumDecl* enumeracion = nullptr;
    };

    Declaration declaration(const std::string& nombre) const;

    // Un campo ESCALAR al que alguien le toma la direccion ('&p.x') guarda
    // una CELDA en todas las instancias de su struct: leerlo y escribirlo
    // pasa por ella, y es un objeto propio del struct (se copia y se libera
    // con el). Se decide para todo el programa antes de bajar nada.
    void mark_cell(const pb::StructDecl* st, int campo);
    bool field_in_cell(const pb::StructDecl* st, int campo) const;

    static bool is_sum(const pb::EnumDecl& en);

    // ¿Un valor de este tipo es un OBJETO PROPIO (un handle del que alguien
    // es dueno)? Un struct por valor o un enum suma, tambien envueltos en '?'
    // o en 'error'. Un puntero es un prestamo, una cadena se recoge aparte y
    // un parametro de tipo sin sustituir no se sabe (no se trata como propio:
    // no copiarlo ni liberarlo es lo que ya hacia la VM).
    bool is_owned(const pb::Type& t) const;

    // La forma de los objetos de un tipo concreto, o -1 si no es un objeto
    // propio o ninguno de sus campos lo es.
    std::int32_t shape(const pb::Type& t);

    static const pb::Type* type_in(const pb::Module& m, std::uint32_t id);

    // El modo de 'ToStr' de un tipo (ver 'Op::ToStr'), o -1 si no se sabe
    // escribir. Un enum SIN payload es un entero con nombre y se escribe como
    // su numero (lo que hace el interprete); uno con payload, 'Nodo(3, x)'.
    // 'error T' se escribe como T: si hubo error, el valor nunca llego.
    //
    // Un enum se escribe por el NOMBRE de su variante ('Verde', 'OK',
    // 'Circulo(2.5)'), como en el interprete.
    int text_mode(const pb::Type& t);

    // La tabla de nombres de un enum sin payload (ver 'NombresEnum'), una
    // por enum. Los valores se numeran como en el interprete: seguidos, y un
    // valor escrito ('OK = 200') reinicia la cuenta.
    std::int64_t names(const std::string& canonico, const pb::EnumDecl& en);

    // El tipo concreto de la forma 'id' (una copia: el vector crece).
    bool shape_type(std::size_t id, pb::Type& out) const;

private:
    const hir::Image& image_;
    Program& program_;
    //: paralelo a 'Program::layouts': el tipo de cada forma
    std::vector<pb::Type> tipos_;
    std::unordered_map<std::string, std::int32_t> memo_;
    std::unordered_map<std::string, std::int64_t> nombres_;
    std::set<std::pair<const pb::StructDecl*, int>> celdas_;
};

}  // namespace suriax::mir::lowering
