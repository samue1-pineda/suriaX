// Structs: acceso a campos, direcciones ('&x.campo') y literales.
#include "lowering.hpp"

namespace suriax::mir::lowering {

const pb::Type* Lowering::written_nominal(const pb::Expr& e) const {
    if (e.node_case() != pb::Expr::kIdentifier) return nullptr;
    const auto it = escritos_.find(e.identifier().name());
    if (it == escritos_.end()) return nullptr;
    const pb::Type* t = it->second;
    for (int i = 0; i < 8 && t != nullptr &&
                    (t->kind() == pb::POINTER || t->kind() == pb::NULLABLE); ++i) {
        t = t->has_inner() ? &t->inner() : nullptr;
    }
    return t != nullptr && t->kind() == pb::NOMINAL ? t : nullptr;
}

bool Lowering::field_of(const pb::Expr& acceso, int& indice) {
    const std::uint32_t id = type_id_of(acceso.member().obj());
    const pb::Type* tipo = nominal_of(id);
    if (tipo == nullptr) tipo = written_nominal(acceso.member().obj());
    if (tipo == nullptr) {
        fail("el acceso a miembro solo baja sobre un tipo con nombre",
              acceso.ln(), acceso.col());
        return false;
    }
    int encontrado = field_order(tipo->name(),
                                     acceso.member().member());
    if (encontrado < 0) {
        fail("'" + tipo->name() + "' no declara el campo '" +
                  acceso.member().member() + "'",
              acceso.ln(), acceso.col());
        return false;
    }
    indice = encontrado;
    return true;
}

int Lowering::field_order(const std::string& tipo, const std::string& campo) const {
    // El TIPO llega con su identidad completa ('vector.Vector'), pero el
    // 'StructDecl' guarda el nombre con el que se ESCRIBIO la
    // declaracion ('Vector') — dentro de su propia unidad nadie se
    // califica a si mismo. Aqui se cruzan los dos: el nombre suelto
    // decide que declaracion es, y el prefijo, en que unidad buscarla.
    //
    // El prefijo se compara contra el ULTIMO tramo del alias de la
    // unidad porque son dos formas del mismo nombre: la identidad la
    // pone el '#export' de la libreria ('vector') y el alias de la
    // imagen lleva ademas su paquete ('array.vector').
    const std::size_t punto = tipo.rfind('.');
    const std::string nombre =
        punto == std::string::npos ? tipo : tipo.substr(punto + 1);
    const std::string prefijo =
        punto == std::string::npos ? "" : tipo.substr(0, punto);

    const auto buscar = [&](const pb::Module& m) -> int {
        for (const pb::Decl& decl : m.items()) {
            if (decl.node_case() != pb::Decl::kStructDecl) continue;
            if (decl.struct_decl().name() != nombre) continue;
            for (int i = 0; i < decl.struct_decl().fields_size(); ++i) {
                if (decl.struct_decl().fields(i).name() == campo) return i;
            }
        }
        return -1;
    };

    if (const int aqui = buscar(module_); aqui >= 0) return aqui;
    for (const std::unique_ptr<hir::Unit>& u : image_.units()) {
        if (!prefijo.empty() && !unit_is(u->alias(), prefijo)) continue;
        if (const int alli = buscar(u->module()); alli >= 0) return alli;
    }
    return -1;
}

bool Lowering::unit_is(const std::string& alias,
                      const std::string& prefijo) {
    if (alias == prefijo) return true;
    return alias.size() > prefijo.size() &&
           alias.compare(alias.size() - prefijo.size(), prefijo.size(),
                         prefijo) == 0 &&
           alias[alias.size() - prefijo.size() - 1] == '.';
}

bool Lowering::lower_member(const pb::Expr& e, Reg& dst) {
    // 'tk.TType.PLUS' o 'constants.PI': algo de OTRA unidad nombrado por
    // el alias de su import. El objeto no es un valor (el alias no vive
    // en ningun slot), asi que se resuelve la RUTA entera.
    switch (route_to_other_unit(e, dst)) {
        case Route::Resuelta: return true;
        case Route::Fallo: return false;
        case Route::NoEsRuta: break;
    }
    // 'Dato.Vacio' de un enum SUMA: un objeto con su etiqueta.
    std::string item;
    if (const pb::EnumDecl* en = sum_of_member(e, item)) {
        return lower_variant(*en, item, {}, e, dst);
    }
    // 'Color.ROJO': un item de enum es una constante, no una lectura.
    if (e.member().obj().node_case() == pb::Expr::kIdentifier) {
        std::int64_t valor = 0;
        if (enum_item_of(e.member().obj().identifier().name(),
                            e.member().member(), valor)) {
            dst = new_reg();
            Inst cte;
            cte.op = Op::ConstI;
            cte.dst = dst;
            cte.imm = valor;
            cte.line = e.ln();
            cte.col = e.col();
            emit(std::move(cte));
            return true;
        }
    }
    Reg object = kNoReg;
    if (!lower_expression(e.member().obj(), object, false)) return false;
    int indice = 0;
    if (!field_of(e, indice)) return false;
    dst = new_reg();
    Inst get;
    get.op = Op::GetField;
    get.dst = dst;
    get.a = object;
    get.imm = indice;
    get.line = e.ln();
    get.col = e.col();
    emit(std::move(get));
    if (is_cell_field(e, indice)) dst = read_cell(dst, e.ln(), e.col());
    return true;
}

bool Lowering::lower_address(const pb::Expr& e, Reg& dst) {
    const pb::Expr& operando = e.addr_of().operand();
    // un escalar en su celda: la direccion es el handle de la celda
    if (operando.node_case() == pb::Expr::kIdentifier) {
        const auto slot = nombres_.find(operando.identifier().name());
        if (slot != nombres_.end() && is_cell(slot->second)) {
            dst = new_reg();
            Inst inst;
            inst.op = Op::Borrow;
            inst.dst = dst;
            inst.slot = slot->second;
            inst.line = e.ln();
            inst.col = e.col();
            emit(std::move(inst));
            return true;
        }
        const int g = slot == nombres_.end() ? global_index(operando.identifier().name()) : -1;
        if (g >= 0 && global_in_cell(g)) {
            dst = new_reg();
            Inst load;
            load.op = Op::LoadGlobal;
            load.dst = dst;
            load.slot = static_cast<std::uint32_t>(g);
            load.line = e.ln();
            load.col = e.col();
            emit(std::move(load));
            return true;
        }
    }
    // un campo escalar en celda: su direccion es el handle de la celda
    if (operando.node_case() == pb::Expr::kMember) {
        int indice = 0;
        if (nominal_of(type_id_of(operando.member().obj())) != nullptr &&
            field_of(operando, indice) && is_cell_field(operando, indice)) {
            Reg object = kNoReg;
            if (!lower_expression(operando.member().obj(), object, false)) return false;
            dst = new_reg();
            Inst get;
            get.op = Op::GetField;
            get.dst = dst;
            get.a = object;
            get.imm = indice;
            get.line = e.ln();
            get.col = e.col();
            emit(std::move(get));
            return true;
        }
    }
    // '&b[i]': el PRESTAMO de un elemento. Si el elemento es un OBJETO,
    // su handle ya es el prestamo (lo que usa 'Vector.at'). La direccion
    // de un escalar necesitaria un puntero interior (bloque +
    // desplazamiento): falla al EJECUTARLA con RT011, como en el
    // interprete.
    if (operando.node_case() == pb::Expr::kIndex) {
        if (is_pointer(type_id_of(operando.index().obj())) && is_owned_value(operando)) {
            Reg base = kNoReg;
            if (!lower_expression(operando.index().obj(), base, false)) return false;
            Reg indice = kNoReg;
            if (!lower_expression(operando.index().index(), indice, false)) return false;
            dst = new_reg();
            Inst get;
            get.op = Op::GetIndex;
            get.dst = dst;
            get.a = base;
            get.b = indice;
            get.line = e.ln();
            get.col = e.col();
            emit(std::move(get));
            return true;
        }
        Inst fallar;
        fallar.op = Op::Fallar;
        fallar.imm = intern("RT011: '&' sobre un elemento que no es un objeto: la "
                             "dirección de un escalar dentro de un bloque no tiene "
                             "soporte de ejecución");
        fallar.line = e.ln();
        fallar.col = e.col();
        emit(std::move(fallar));
        dst = const_int(0, e.ln(), e.col());
        return true;
    }
    if (nominal_of(type_id_of(operando)) == nullptr) {
        fail("'&' sobre este escalar no baja al MIR: solo sobre una "
              "variable, un parametro, una global o un campo",
              e.ln(), e.col());
        return false;
    }
    if (operando.node_case() == pb::Expr::kIdentifier) {
        const auto slot = nombres_.find(operando.identifier().name());
        if (slot != nombres_.end()) {
            dst = new_reg();
            Inst inst;
            inst.op = Op::Borrow;
            inst.dst = dst;
            inst.slot = slot->second;
            inst.line = e.ln();
            inst.col = e.col();
            emit(std::move(inst));
            return true;
        }
    }
    return lower_expression(operando, dst, false);
}

bool Lowering::lower_struct_literal(const pb::Expr& e, Reg& dst) {
    const pb::StructLiteral& nodo = e.struct_literal();
    const int campos = nodo.values_size();
    // Los campos se calculan ANTES de reservar el objeto: si uno lanza,
    // mueren los ya calculados (frescos, cada uno por su tipo) y no un
    // objeto a medias. Un objeto a medias no es un valor de su tipo, y
    // correrle su '__free__' seria destruir algo que nunca existio (C++
    // tampoco lo hace); es lo que hace el interprete.
    std::vector<std::pair<int, Reg>> escritos;
    for (int i = 0; i < campos; ++i) {
        Reg valor = kNoReg;
        if (!lower_expression(nodo.values(i), valor, false)) return false;
        if (nodo.values(i).node_case() == pb::Expr::kMoveExpr &&
            is_owned_value(nodo.values(i))) {
            fresh(valor);
        }
        copy_if_place(nodo.values(i), valor);
        // el literal escribe los campos EN EL ORDEN DECLARADO, no en el
        // que se escribieron: 'P{ y: 2, x: 1 }' tiene que dar lo mismo.
        const int orden = i < nodo.field_names_size()
            ? field_order(nodo.type_name(), nodo.field_names(i))
            : i;
        pb::Type campo;
        if (field_type(e, orden < 0 ? i : orden, campo)) {
            box_scalar(campo, nodo.values(i), valor);
        }
        // se consume al escribirse en el objeto, al final
        {
            pb::Type t;
            if (concrete_type_of(e, t) && t.kind() == pb::NOMINAL) {
                const Shapes::Declaration d = formas_.declaration(t.name());
                if (d.estructura != nullptr &&
                    formas_.field_in_cell(d.estructura, orden < 0 ? i : orden)) {
                    valor = cell_with(valor, e.ln(), e.col());
                    fresh(valor);
                }
            }
        }
        escritos.emplace_back(orden < 0 ? i : orden, valor);
    }
    dst = new_reg();
    Inst alloc;
    alloc.op = Op::Alloc;
    alloc.dst = dst;
    alloc.imm = campos;
    alloc.layout = shape_of(e);
    alloc.line = e.ln();
    alloc.col = e.col();
    emit(std::move(alloc));
    for (const auto& [campo, valor] : escritos) {
        Inst set;
        set.op = Op::SetField;
        set.a = dst;
        set.b = valor;
        set.imm = campo;
        set.line = e.ln();
        set.col = e.col();
        emit(std::move(set));
        consume(valor);
    }
    fresh(dst);
    return true;
}

}  // namespace suriax::mir::lowering
