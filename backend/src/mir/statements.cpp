// Lowering de las sentencias: declaraciones, move/free, return, if, while y saltos de bucle.
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::lower_statement(const pb::Stmt& s) {
    const std::size_t marca = temporales_.size();
    const std::size_t marca_frescos = frescos_.size();
    if (!lower_single_statement(s)) return false;
    drop_fresh_values(marca_frescos);
    return drop_temporaries(marca);
}

bool Lowering::drop_temporaries_on_exit(std::size_t desde) {
    for (std::size_t i = temporales_.size(); i > desde; --i) {
        if (closed()) break;
        if (!destroy_temporary(temporales_[i - 1])) return false;
    }
    return true;
}

bool Lowering::lower_single_statement(const pb::Stmt& s) {
    switch (s.node_case()) {
        case pb::Stmt::kBlock:
            return lower_block(s.block());
        case pb::Stmt::kVarDecl:
            return lower_var_decl(s);
        case pb::Stmt::kMoveStmt:
            return lower_move(s.move_stmt().target());
        case pb::Stmt::kFreeStmt:
            return lower_free(s);
        // Ninguna de las dos produce codigo: 'const type T;' nombra un
        // tipo (y los tipos no llegan a la ejecucion) y un binding de
        // import ya lo resolvio el enlazado de la imagen.
        case pb::Stmt::kTypeDecl:
        case pb::Stmt::kImportBinding:
            return true;
        case pb::Stmt::kThrowStmt:
            return lower_throw(s);
        case pb::Stmt::kTryStmt:
            return lower_try(s);
        case pb::Stmt::kExprStmt: {
            Reg descartado = kNoReg;
            return lower_expression(s.expr_stmt().expr(), descartado, true);
        }
        case pb::Stmt::kReturnStmt:
            return lower_return(s);
        case pb::Stmt::kIfStmt:
            return lower_if(s.if_stmt());
        case pb::Stmt::kWhileStmt:
            return lower_loop(s);
        case pb::Stmt::kBreakStmt:
        case pb::Stmt::kContinueStmt:
            return lower_loop_jump(s);
        case pb::Stmt::kMatchStmt:
            return lower_match(s);
        default:
            fail("la sentencia '" + std::to_string(
                      static_cast<int>(s.node_case())) +
                  "' no se baja todavia al MIR", s.ln(), s.col());
            return false;
    }
}

bool Lowering::lower_var_decl(const pb::Stmt& s) {
    const pb::VarDecl& v = s.var_decl();
    auto cola = pendientes_.find(v.name());
    if (cola != pendientes_.end() && !cola->second.empty()) {
        const Pending is_owned = cola->second.front();
        cola->second.pop_front();
        if (!restauraciones_.empty()) {
            Restoration r;
            r.nombre = v.name();
            const auto antes = nombres_.find(v.name());
            r.habia = antes != nombres_.end();
            if (r.habia) {
                r.slot = antes->second;
                r.tipo = tipos_.count(v.name()) ? tipos_[v.name()] : 0;
            }
            restauraciones_.back().push_back(std::move(r));
        }
        nombres_[v.name()] = is_owned.slot;
        tipos_[v.name()] = is_owned.tipo;
        if (!en_try_.empty()) en_try_.back().push_back(is_owned.slot);
    }
    const auto slot = nombres_.find(v.name());
    if (slot == nombres_.end()) {
        fail("la variable '" + v.name() + "' no tiene slot", s.ln(), s.col());
        return false;
    }
    Reg valor = kNoReg;
    pb::Type declarado;
    const bool con_tipo = type_by_id(v.type_id(), declarado);
    if (v.has_value()) {
        if (!lower_expression(v.value(), valor, false)) return false;
        copy_if_place(v.value(), valor);
        if (con_tipo) box_scalar(declarado, v.value(), valor);
        consume(valor);
    } else if (con_tipo && declarado.kind() == pb::NULLABLE) {
        // un 'T?' sin inicializador vale null (el interprete le da None)
        valor = const_int(-1, s.ln(), s.col());
    } else {
        // Sin inicializador se emite el CERO explicito: un marco no
        // garantiza nada y un 'var' dentro de un bucle se declara en
        // cada vuelta.
        valor = new_reg();
        Inst cero;
        cero.op = fn_.slots[slot->second] == Type::F64 ? Op::ConstF
                                                       : Op::ConstI;
        cero.dst = valor;
        cero.line = s.ln();
        cero.col = s.col();
        emit(std::move(cero));
    }
    if (is_cell(slot->second)) valor = cell_with(valor, s.ln(), s.col());
    Inst store;
    store.op = Op::StoreLocal;
    store.slot = slot->second;
    store.a = valor;
    store.line = s.ln();
    store.col = s.col();
    emit(std::move(store));
    // desde aqui el local POSEE algo: su destructor tiene que correr
    const auto bandera = banderas_.find(slot->second);
    if (bandera != banderas_.end()) set_flag(bandera->second);
    if (is_owned_slot(slot->second) && !propios_.empty()) {
        propios_.back().push_back(slot->second);
    }
    return true;
}

bool Lowering::lower_move(const pb::Expr& objetivo, bool libera) {
    if (objetivo.node_case() == pb::Expr::kMember) return move_field(objetivo);
    if (objetivo.node_case() != pb::Expr::kIdentifier) return true;
    const auto slot = nombres_.find(objetivo.identifier().name());
    if (slot == nombres_.end()) return true;
    const auto bandera = banderas_.find(slot->second);
    fn_.vigila_estado = true;
    Inst marca;
    marca.op = Op::MarkMoved;
    marca.slot = slot->second;
    marca.libera = libera;
    // mover un escalar no se lleva su celda: la celda muere con su ambito
    marca.imm = bandera == banderas_.end() || is_cell(slot->second)
        ? -1 : static_cast<std::int64_t>(bandera->second);
    marca.line = objetivo.ln();
    marca.col = objetivo.col();
    emit(std::move(marca));
    return true;
}

bool Lowering::lower_free(const pb::Stmt& s) {
    const pb::FreeStmt& nodo = s.free_stmt();
    Reg valor = kNoReg;
    if (!lower_expression(nodo.target(), valor, false)) return false;
    int destino = -1;
    // 'free &x' libera lo que es de 'x' y deja a 'x' LIBERADO: el '&' es
    // la forma de nombrarlo, no otra cosa que liberar. Sin desenvolverlo,
    // 'x' seguia vivo: su destructor podia volver a correr al cerrar el
    // ambito y usarlo despues no era RT003.
    const pb::Expr& liberado = nodo.target().node_case() == pb::Expr::kAddrOf
        ? nodo.target().addr_of().operand()
        : nodo.target();
    // 'free p' con 'p' un PUNTERO destruye lo apuntado: su memoria tambien
    // (antes solo se marcaba 'p', y usar despues el dueño no era RT003)
    pb::Type tipo_liberado;
    const bool por_puntero = concrete_type_of(liberado, tipo_liberado) &&
                             tipo_liberado.kind() == pb::POINTER;
    const bool is_owned = is_owned_value(liberado) || por_puntero;
    if (nodo.hook().owner_type().empty() ||
        !hook_function(nodo.hook(), destino)) {
        // sin '__free__' ligado 'free' solo invalida (y suelta la
        // memoria): no hay destructor que llamar.
        if (is_owned) emit_free(valor);
        return lower_move(liberado, true);
    }
    Inst llamar;
    llamar.op = Op::Call;
    llamar.func = destino;
    llamar.args.push_back(valor);
    llamar.line = s.ln();
    llamar.col = s.col();
    llamar.destructor = true;
    emit(std::move(llamar));
    if (is_owned) emit_free(valor);
    return lower_move(liberado, true);
}

bool Lowering::lower_return(const pb::Stmt& s) {
    Reg valor = kNoReg;
    bool trae = s.return_stmt().has_value();
    if (trae && !lower_expression(s.return_stmt().value(), valor, false)) {
        return false;
    }
    // devolver un CAMPO o una CELDA entrega una copia (el objeto sigue
    // siendo de quien lo tenia); devolver un local lo cede ('transfers')
    if (trae) {
        const pb::Expr& v = s.return_stmt().value();
        const bool local = v.node_case() == pb::Expr::kIdentifier &&
                           nombres_.count(v.identifier().name()) != 0;
        if (!local) copy_if_place(v, valor);
        box_scalar(retorno_, v, valor);
        consume(valor);
    }
    // 'return t' de un local que POSEE recursos: su propiedad pasa al
    // llamador (el frontend lo marca en 'transfers'), asi que el ambito
    // ya no lo destruye. Sin esto 't' moria aqui y el llamador recibia
    // un valor ya destruido, que volvia a destruir.
    // El frontend marca 'transfers' en lo que tiene DESTRUCTOR; para la
    // memoria, cualquier objeto propio devuelto desde un local cambia de
    // dueño igual (si no, se liberaba aqui y el llamador recibia un
    // objeto muerto).
    if (trae && (s.return_stmt().transfers() ||
                 is_owned_local(s.return_stmt().value())) &&
        !yield_on_return(s.return_stmt().value())) {
        return false;
    }
    // los ambitos abiertos mueren ANTES de devolver: el valor ya esta
    // calculado, asi que destruir no se lo lleva por delante.
    if (!drop_temporaries_on_exit(0)) return false;
    drop_fresh_on_exit(0);
    if (!destroy_until(0)) return false;
    release_params();
    if (closed()) return true;
    Block& b = current_block();
    b.term = Term::Return;
    b.value = valor;
    b.has_value = trae;
    return true;
}

bool Lowering::yield_on_return(const pb::Expr& valor) {
    if (valor.node_case() == pb::Expr::kMember) return move_field(valor);
    // un temporal o un 'move x' ya no tienen dueño en este marco
    if (valor.node_case() != pb::Expr::kIdentifier) return true;
    const auto slot = nombres_.find(valor.identifier().name());
    if (slot == nombres_.end()) return true;
    const auto bandera = banderas_.find(slot->second);
    if (bandera != banderas_.end()) clear_flag(bandera->second);
    return true;
}

bool Lowering::lower_if(const pb::IfStmt& nodo) {
    Reg cond = kNoReg;
    const std::size_t marca = frescos_.size();
    const std::size_t marca_temporales = temporales_.size();
    if (!lower_expression(nodo.condition(), cond, false)) return false;
    drop_fresh_values(marca);   // la condicion ya dio su bool
    if (!drop_temporaries(marca_temporales)) return false;

    const BlockId entonces = new_block();
    const bool hay_else =
        nodo.else_branch_case() != pb::IfStmt::ELSE_BRANCH_NOT_SET;
    const BlockId si_no = hay_else ? new_block() : 0;
    const BlockId despues = new_block();
    branch(cond, entonces, hay_else ? si_no : despues);

    actual_ = entonces;
    if (!lower_block(nodo.then_block())) return false;
    jump(despues);

    if (hay_else) {
        actual_ = si_no;
        if (nodo.else_branch_case() == pb::IfStmt::kElseBlock) {
            if (!lower_block(nodo.else_block())) return false;
        } else {
            if (!lower_if(nodo.else_if())) return false;
        }
        jump(despues);
    }
    actual_ = despues;
    return true;
}

bool Lowering::lower_loop(const pb::Stmt& s) {
    const BlockId cabecera = new_block();
    const BlockId cuerpo = new_block();
    const BlockId salida = new_block();
    jump(cabecera);

    actual_ = cabecera;
    Reg cond = kNoReg;
    const std::size_t marca = frescos_.size();
    const std::size_t marca_temporales = temporales_.size();
    if (!lower_expression(s.while_stmt().condition(), cond, false)) return false;
    drop_fresh_values(marca);   // una vez por vuelta, no al salir del bucle
    // lo mismo con los temporales con destructor: mueren al terminar la
    // condicion, como en C++ al final de la expresion completa (antes el
    // slot se pisaba en cada vuelta y solo moria el de la ultima)
    if (!drop_temporaries(marca_temporales)) return false;
    branch(cond, cuerpo, salida);

    actual_ = cuerpo;
    bucles_.push_back({cabecera, salida, ambitos_.size(), temporales_.size()});
    const bool bien = lower_block(s.while_stmt().body());
    bucles_.pop_back();
    if (!bien) return false;
    jump(cabecera);

    actual_ = salida;
    return true;
}

bool Lowering::lower_loop_jump(const pb::Stmt& s) {
    if (bucles_.empty()) {
        // el frontend ya lo rechaza; aqui es defensa en profundidad,
        // porque sin bucle no hay bloque al que saltar.
        fail("'break'/'continue' fuera de un bucle", s.ln(), s.col());
        return false;
    }
    const Loop& b = bucles_.back();
    // salir del bucle destruye lo que nacio DENTRO de el
    if (!drop_temporaries_on_exit(b.temporales)) return false;
    if (!destroy_until(b.ambitos)) return false;
    jump(s.node_case() == pb::Stmt::kBreakStmt ? b.salida : b.cabecera);
    // lo que siga en este bloque es inalcanzable: se abre uno nuevo para
    // que el codigo posterior tenga donde vivir sin colgar del grafo.
    actual_ = new_block();
    return true;
}

}  // namespace suriax::mir::lowering
