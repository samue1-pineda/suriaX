// La entrada publica: lower() baja la imagen entera (globales, instancias, cada funcion).
#include "lowering.hpp"

namespace suriax::mir {
using namespace suriax::mir::lowering;


// Las variables de nivel de MODULO de toda la imagen. Se recogen ANTES de
// bajar ningun cuerpo porque una funcion puede leer una global declarada mas
// abajo, o de otra unidad.
void collect_globals(const hir::Image& image, const hir::Program& resolved,
                      Program& program, const Shapes& formas) {
    // (unidad, nombre) de todo lo que alguna funcion toma por direccion
    std::set<std::pair<std::string, std::string>> direcciones;
    for (const hir::Function& f : resolved.functions) {
        for (const std::string& n : f.direcciones) direcciones.emplace(f.unit, n);
    }
    const auto de = [&](const pb::Module& m, const std::string& unidad) {
        for (const pb::Decl& decl : m.items()) {
            if (decl.node_case() != pb::Decl::kStatement) continue;
            const pb::Stmt& stmt = decl.statement();
            if (stmt.node_case() != pb::Stmt::kVarDecl) continue;
            Type tipo = Type::I64;
            mir_type_of(m, stmt.var_decl().type_id(), tipo);
            const pb::Type* t = Shapes::type_in(m, stmt.var_decl().type_id());
            const bool celda = t != nullptr && (is_scalar(*t) || t->kind() == pb::STR) &&
                               direcciones.count({unidad, stmt.var_decl().name()}) != 0;
            program.globals.push_back(Global{stmt.var_decl().name(), tipo, unidad,
                                             celda || (t != nullptr && formas.is_owned(*t)),
                                             celda});
        }
    };
    de(image.main().module(), "");
    for (const std::unique_ptr<hir::Unit>& u : image.units()) de(u->module(), u->alias());
}

// El tipo NOMINAL (sin 'ptr' ni '?') del objeto de un '&obj.campo', antes
// de bajar nada. Dentro de un '&' el HIR no anota el tipo del objeto, asi que
// un nombre se busca en los slots de su funcion (o en las globales de su
// unidad) y 'a.b' baja por el campo 'b' que declara el struct de 'a'.
const pb::Type* object_type(const pb::Expr& e, const hir::Function& f,
                                const pb::Module& m, const Shapes& formas) {
    const auto desnudo = [](const pb::Type* t) -> const pb::Type* {
        while (t != nullptr && (t->kind() == pb::POINTER || t->kind() == pb::NULLABLE)) {
            t = t->has_inner() ? &t->inner() : nullptr;
        }
        return t != nullptr && t->kind() == pb::NOMINAL ? t : nullptr;
    };
    if (e.type_id() != 0) return desnudo(Shapes::type_in(m, e.type_id()));
    if (e.node_case() == pb::Expr::kIdentifier) {
        const std::string& nombre = e.identifier().name();
        for (const hir::Slot& s : f.slots) {
            if (s.name != nombre) continue;
            if (const pb::Type* t = desnudo(Shapes::type_in(m, s.type_id))) return t;
        }
        for (const pb::Decl& d : m.items()) {
            if (d.node_case() == pb::Decl::kStatement &&
                d.statement().node_case() == pb::Stmt::kVarDecl &&
                d.statement().var_decl().name() == nombre) {
                return desnudo(Shapes::type_in(m, d.statement().var_decl().type_id()));
            }
        }
        return nullptr;
    }
    if (e.node_case() == pb::Expr::kMember) {
        const pb::Type* base = object_type(e.member().obj(), f, m, formas);
        if (base == nullptr) return nullptr;
        const Shapes::Declaration d = formas.declaration(base->name());
        if (d.estructura == nullptr) return nullptr;
        for (const pb::Field& campo : d.estructura->fields()) {
            if (campo.name() == e.member().member()) {
                return desnudo(Shapes::type_in(*d.modulo, campo.type_id()));
            }
        }
    }
    return nullptr;
}

Program lower(const hir::Image& image, const hir::Program& resolved) {
    Program program;
    // VM002: un enum GENERICO ('enum Res<T, E> { Ok(T), Err(E) }') lleva
    // payloads de tipo 'T' que la VM no sustituye (el ancho, la destruccion y
    // el texto saldrian del 'T' sin ligar). Se rechaza donde se declara, en
    // cualquier unidad cargada.
    {
        std::vector<const hir::Unit*> todas;
        for (const std::unique_ptr<hir::Unit>& u : image.units()) todas.push_back(u.get());
        todas.push_back(&image.main());
        for (const hir::Unit* unidad : todas) {
            for (const pb::Decl& d : unidad->module().items()) {
                if (d.node_case() != pb::Decl::kEnumDecl ||
                    d.enum_decl().type_params_size() == 0) {
                    continue;
                }
                program.unsupported.push_back(Unsupported{
                    option_message(unidad->module().source_file(),
                                   "declara el enum generico '" +
                                       d.enum_decl().name() + "'"),
                    d.ln(), d.col()});
            }
        }
    }
    Shapes formas(image, program);
    Instances instancias(image, resolved, program, formas);
    program.entry = resolved.entry;
    collect_globals(image, resolved, program, formas);
    // los campos escalares tomados por direccion, ANTES de calcular ninguna
    // forma: la forma de su struct los cuenta como propios
    for (const hir::Function& f : resolved.functions) {
        if (f.direcciones_de_campo.empty()) continue;
        const pb::Module& m = module_of(image, f.unit);
        for (const pb::Expr* acceso : f.direcciones_de_campo) {
            const pb::Type* t = object_type(acceso->member().obj(), f, m, formas);
            if (t == nullptr) continue;
            const Shapes::Declaration d = formas.declaration(t->name());
            if (d.estructura == nullptr) continue;
            for (int i = 0; i < d.estructura->fields_size(); ++i) {
                if (d.estructura->fields(i).name() != acceso->member().member()) continue;
                const pb::Type* campo = Shapes::type_in(*d.modulo, d.estructura->fields(i).type_id());
                if (campo != nullptr && (is_scalar(*campo) || campo->kind() == pb::STR)) {
                    formas.mark_cell(d.estructura, i);
                }
            }
        }
    }

    for (const hir::Function& origen : resolved.functions) {
        Function fn;
        fn.unit = origen.unit;
        fn.name = origen.name;
        fn.prototype = origen.prototype;
        program.index.emplace(hir::Program::key(fn.unit, fn.name),
                              program.functions.size());
        program.functions.push_back(std::move(fn));
    }

    // Las sentencias de nivel de MODULO -> una funcion sintetica que la VM
    // corre antes de la entrada. Librerias primero y el main al final: el
    // MISMO orden que el interprete, porque una global puede depender de otra
    // de otra unidad.
    //
    // Sin esto las globales existian pero nadie las inicializaba: 'const int
    // DOBLE = BASE * 2' valia cero.
    {
        Function init;
        init.name = "__module_init";
        init.result = Type::Void;
        program.init = static_cast<int>(program.functions.size());
        program.functions.push_back(std::move(init));
    }

    for (std::size_t i = 0; i < resolved.functions.size(); ++i) {
        const hir::Function& origen = resolved.functions[i];
        if (origen.decl == nullptr || origen.prototype) continue;
        Function& destino = program.functions[i];
        // El pool de tipos es el de la UNIDAD de la funcion: un 'type_id' no
        // significa lo mismo en dos unidades distintas.
        const pb::Module& module = module_of(image, origen.unit);
        Lowering lowering(module, resolved, destino, program, image, origen.unit,
                          formas, instancias);
        if (!lowering.run(*origen.decl, origen.slots, origen.line,
                          origen.col, origen.direcciones)) {
            destino.blocks.clear();
        }
        instancias.dump();
    }

    if (program.init >= 0) {
        Function& init = program.functions[
            static_cast<std::size_t>(program.init)];
        std::vector<const hir::Unit*> unidades;
        for (const std::unique_ptr<hir::Unit>& u : image.units()) {
            unidades.push_back(u.get());
        }
        unidades.push_back(&image.main());
        bool ok = true;
        for (const hir::Unit* unidad : unidades) {
            Lowering lowering(unidad->module(), resolved, init, program, image,
                              unidad == &image.main() ? std::string() : unidad->alias(),
                              formas, instancias);
            if (!lowering.module_level(unidad->module())) ok = false;
            if (unidad == unidades.back()) lowering.close_init();
        }
        if (!ok) init.blocks.clear();
        instancias.dump();
    }

    // Las INSTANCIAS de los genericos, hasta que no quede ninguna pedida:
    // bajar una puede pedir otras ('dynamic<C>' llama a 'reserve<C>').
    const auto bajar_instancias = [&]() {
        while (instancias.has_pending()) {
            const Instances::Pending p = instancias.next_pending();
            const hir::Function& origen = resolved.functions[p.base];
            Function& destino = program.functions[p.indice];
            destino.prototype = false;
            const pb::Module& module = module_of(image, origen.unit);
            Lowering lowering(module, resolved, destino, program, image, origen.unit,
                              formas, instancias, &p.sustitucion);
            if (!lowering.run(*origen.decl, origen.slots, origen.line, origen.col,
                              origen.direcciones)) {
                destino.blocks.clear();
            }
            instancias.dump();
        }
    };
    bajar_instancias();
    // Cada FORMA sabe su '__free__': la instancia para su tipo concreto
    // ('Caja<R>' corre el '__free__' de 'Caja' instanciado con 'R'). Lo usa
    // 'Destruir'. Pedir una instancia puede bajar funciones que crean formas
    // nuevas: hasta que no quede ninguna sin mirar.
    for (std::size_t hecha = 0;;) {
        for (; hecha < program.layouts.size(); ++hecha) {
            pb::Type tipo;
            if (!formas.shape_type(hecha, tipo) || tipo.kind() != pb::NOMINAL) continue;
            const int base = destructor_of(image, resolved, tipo.name());
            if (base >= 0) {
                program.layouts[hecha].destructor = instancias.instance_for(base, {&tipo}, nullptr);
            }
        }
        instancias.dump();
        if (!instancias.has_pending()) break;
        bajar_instancias();
    }
    // Todo PROTOTIPO de la imagen es una primitiva, aunque nadie lo llame:
    // '#extern cpp' dice de cada uno si se liga o por que no, como el
    // interprete (que los recorre todos al ligar).
    for (const hir::Function& f : resolved.functions) {
        if (!f.prototype || f.decl == nullptr) continue;
        if (std::find(program.hosts.begin(), program.hosts.end(), f.name) != program.hosts.end()) {
            continue;
        }
        program.hosts.push_back(f.name);
        program.firmas_host.push_back(prototype_signature(image, f));
    }
    return program;
}

}  // namespace suriax::mir
