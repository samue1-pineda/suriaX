// Lowering de la asignacion (a un nombre, a un campo, a un elemento).
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::lower_assignment(const pb::Expr& e, Reg& dst) {
    const pb::Assignment& nodo = e.assignment();

    // 'p.x = v': escritura de campo. El indice del campo lo da el struct
    // que declara el tipo del objeto, no el nombre — los nombres no
    // llegan al MIR.
    if (nodo.target().node_case() == pb::Expr::kMember) {
        Reg object = kNoReg;
        if (!lower_expression(nodo.target().member().obj(), object, false)) {
            return false;
        }
        int indice = 0;
        if (!field_of(nodo.target(), indice)) return false;
        Reg valor = kNoReg;
        if (!lower_expression(nodo.value(), valor, false)) return false;
        copy_if_place(nodo.value(), valor);
        pb::Type destino;
        if (concrete_type_of(nodo.target(), destino)) box_scalar(destino, nodo.value(), valor);
        consume(valor);
        if (is_cell_field(nodo.target(), indice)) {
            // la celda del campo sigue: cambia lo que guarda
            Reg celda = new_reg();
            Inst get;
            get.op = Op::GetField;
            get.dst = celda;
            get.a = object;
            get.imm = indice;
            get.line = e.ln();
            get.col = e.col();
            emit(std::move(get));
            write_cell(celda, valor, e.ln(), e.col());
            dst = valor;
            return true;
        }
        if (is_owned_value(nodo.target())) {
            // el objeto que habia en el campo era del struct: muere (por
            // su tipo, si el frontend lo pide: su '__free__' tambien)
            Reg viejo = new_reg();
            Inst get;
            get.op = Op::GetField;
            get.dst = viejo;
            get.a = object;
            get.imm = indice;
            get.synthetic = true;
            emit(std::move(get));
            if (nodo.drops_old()) emit_destroy(viejo);
            else emit_free(viejo);
        }
        Inst set;
        set.op = Op::SetField;
        set.a = object;
        set.b = valor;
        set.imm = indice;
        set.line = e.ln();
        set.col = e.col();
        emit(std::move(set));
        dst = valor;
        return true;
    }

    if (nodo.target().node_case() == pb::Expr::kIndex) {
        return lower_index_assignment(e, dst);
    }

    if (nodo.target().node_case() != pb::Expr::kIdentifier) {
        fail("asignar a algo que no es una variable ni un campo no baja "
              "al MIR", e.ln(), e.col());
        return false;
    }
    const std::string& nombre = nodo.target().identifier().name();
    Reg valor = kNoReg;
    const auto slot = nombres_.find(nombre);
    pb::Type destino;
    const bool con_destino = concrete_type_of(e, destino);
    if (slot != nombres_.end()) {
        if (!lower_expression(nodo.value(), valor, false)) return false;
        copy_if_place(nodo.value(), valor);
        if (con_destino) box_scalar(destino, nodo.value(), valor);
        consume(valor);
        if (is_cell(slot->second)) {
            // la celda sigue: cambia lo que guarda
            Reg celda = load_slot(slot->second, e.ln(), e.col());
            write_cell(celda, valor, e.ln(), e.col());
            dst = valor;
            return true;
        }
        release_if_alive(slot->second, nodo.drops_old());   // el valor viejo muere
        emit_store(slot->second, valor, e);
        // ...y el local vuelve a ser dueño de algo (tambien despues de un
        // 'move': antes la bandera quedaba apagada y su destructor ya no
        // corria)
        const auto bandera = banderas_.find(slot->second);
        if (bandera != banderas_.end()) set_flag(bandera->second);
        dst = valor;
        return true;
    }
    const int g = global_index(nombre);
    if (g < 0) {
        fail("'" + nombre + "' no esta en alcance", e.ln(), e.col());
        return false;
    }
    if (!lower_expression(nodo.value(), valor, false)) return false;
    copy_if_place(nodo.value(), valor);
    if (con_destino) box_scalar(destino, nodo.value(), valor);
    consume(valor);
    if (global_in_cell(g)) {
        Reg celda = new_reg();
        Inst load;
        load.op = Op::LoadGlobal;
        load.dst = celda;
        load.slot = static_cast<std::uint32_t>(g);
        load.line = e.ln();
        load.col = e.col();
        emit(std::move(load));
        write_cell(celda, valor, e.ln(), e.col());
        dst = valor;
        return true;
    }
    if (is_owned_value(nodo.target())) {
        Reg viejo = new_reg();
        Inst load;
        load.op = Op::LoadGlobal;
        load.dst = viejo;
        load.slot = static_cast<std::uint32_t>(g);
        load.synthetic = true;
        emit(std::move(load));
        if (nodo.drops_old()) emit_destroy(viejo);
        else emit_free(viejo);
    }
    Inst store;
    store.op = Op::StoreGlobal;
    store.slot = static_cast<std::uint32_t>(g);
    store.a = valor;
    store.line = e.ln();
    store.col = e.col();
    emit(std::move(store));
    dst = valor;
    return true;
}

}  // namespace suriax::mir::lowering
