// El ABI de la frontera con C++.
#include "abi.hpp"

namespace suriax::mir::lowering {

bool abi_of(const pb::Type& t, Abi& out, std::string& why_not) {
    switch (t.kind()) {
        case pb::VOID: out = Abi::Nada; return true;
        case pb::INT: out = Abi::Entero; return true;
        case pb::FLOAT: out = Abi::Flotante; return true;
        case pb::BOOL: out = Abi::Logico; return true;
        case pb::CHAR: out = Abi::Caracter; return true;
        case pb::BYTE: out = Abi::Byte; return true;
        case pb::STR: out = Abi::Cadena; return true;
        case pb::POINTER: {
            const auto dentro = t.has_inner() ? t.inner().kind() : pb::VOID;
            if (dentro == pb::BYTE) {
                out = Abi::BloqueDeBytes;
                return true;
            }
            out = dentro == pb::INT || dentro == pb::FLOAT || dentro == pb::BOOL
                ? Abi::Bloque : Abi::BloqueSinMaquina;
            return true;
        }
        case pb::NULLABLE:
            why_not = "un nullable: cómo viaja el nulo a C++ todavía no está fijado";
            return false;
        case pb::NOMINAL:
            why_not = "un tipo nominal: su layout en C++ lo decidirá el backend nativo";
            return false;
        case pb::ERROR:
            why_not = "un 'error T': el acarreo del error a C++ no está fijado";
            return false;
        default:
            why_not = "un 'type' de primera clase";
            return false;
    }
}

Firma prototype_signature(const hir::Image& image, const hir::Function& f) {
    Firma firma;
    const pb::Module* modulo = unit_module(image, f.unit);
    if (f.decl == nullptr || modulo == nullptr) {
        firma.sin_abi = "no se conoce su firma";
        return firma;
    }
    const pb::Module& m = *modulo;
    for (const pb::Parameter& p : f.decl->params()) {
        const pb::Type* t = Shapes::type_in(m, p.type_id());
        Abi abi = Abi::Nada;
        std::string why_not = "tipo desconocido";
        if (t == nullptr || !abi_of(*t, abi, why_not) || abi == Abi::Nada) {
            firma.sin_abi = "el parametro '" + p.name() + "' es " + why_not;
            return firma;
        }
        firma.params.push_back(abi);
    }
    const pb::Type* r = Shapes::type_in(m, f.decl->return_type_id());
    std::string why_not = "tipo desconocido";
    if (r == nullptr || !abi_of(*r, firma.retorno, why_not)) {
        firma.sin_abi = "el retorno es " + why_not;
    } else if (firma.retorno == Abi::Cadena) {
        firma.sin_abi = "devuelve 'str': quien libera ese buffer es una pregunta de "
                        "propiedad todavia sin decidir";
    } else if (firma.retorno == Abi::Bloque || firma.retorno == Abi::BloqueSinMaquina ||
               firma.retorno == Abi::BloqueDeBytes) {
        firma.sin_abi = "devuelve un puntero de C++: de quien es esa memoria todavia "
                        "no esta decidido";
    }
    return firma;
}

}  // namespace suriax::mir::lowering
