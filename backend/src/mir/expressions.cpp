// Lowering de las expresiones: literales, operadores binarios, logicos y unarios.
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::lower_expression(const pb::Expr& e, Reg& dst, bool descartar) {
    if (e.node_case() == pb::Expr::kLambdaExpr) {
        fail(lambda_message(module_.source_file()), e.ln(), e.col());
        return false;
    }
    // una funcion NOMBRADA como valor ('aplica(doble, 2)') o una llamada a
    // traves de un valor no tienen un slot propio que lo delate
    if (reject_function_value(e.type_id(), e.ln(), e.col())) return false;
    if (e.node_case() == pb::Expr::kCall &&
        reject_function_value(e.call().callee().type_id(), e.ln(), e.col())) {
        return false;
    }
    switch (e.node_case()) {
        case pb::Expr::kLiteral:
            return lower_literal(e, dst);
        case pb::Expr::kIdentifier:
            return lower_identifier(e, dst);
        case pb::Expr::kCastExpr:
            return lower_conversion(e, dst);
        case pb::Expr::kMember:
            return lower_member(e, dst);
        case pb::Expr::kStructLiteral:
            if (!lower_struct_literal(e, dst)) return false;
            if (e.struct_literal().has_temp_drop()) {
                register_temporary(dst, e.struct_literal().temp_drop());
            } else if (e.struct_literal().temp_by_type()) {
                register_temporary_by_type(dst);
            }
            return true;
        case pb::Expr::kInterp:
            return lower_interpolated(e, dst);
        case pb::Expr::kSizeof:
            return lower_sizeof(e, dst);
        case pb::Expr::kBinary:
            return lower_binary(e, dst);
        case pb::Expr::kUnary:
            return lower_unary(e, dst);
        case pb::Expr::kAssignment:
            return lower_assignment(e, dst);
        case pb::Expr::kCall:
            return lower_call(e, dst, descartar);
        case pb::Expr::kAddrOf:
            return lower_address(e, dst);
        case pb::Expr::kIndex:
            return lower_index(e, dst);
        case pb::Expr::kMoveExpr:
            // el ORDEN importa: se lee y luego se cede. Al reves la
            // bandera apagada no cambiaria nada, pero el dia que la
            // verificacion mire el flujo veria la lectura despues del
            // movimiento, que es justo lo que prohibe.
            if (!lower_expression(e.move_expr().operand(), dst, false)) {
                return false;
            }
            return lower_move(e.move_expr().operand());
        default:
            fail("la expresion '" + std::to_string(
                      static_cast<int>(e.node_case())) +
                  "' no se baja todavia al MIR", e.ln(), e.col());
            return false;
    }
}

bool Lowering::lower_literal(const pb::Expr& e, Reg& dst) {
    const pb::Literal& lit = e.literal();
    Inst inst;
    inst.line = e.ln();
    inst.col = e.col();
    if (lit.kind() == "int") {
        inst.op = Op::ConstI;
        inst.imm = lit.int_value();
    } else if (lit.kind() == "bool") {
        inst.op = Op::ConstI;
        inst.imm = lit.bool_value() ? 1 : 0;
    } else if (lit.kind() == "char") {
        // un 'char' es UN code point: su valor es ese entero. El HIR lo
        // trae en UTF-8, asi que 'ñ' son dos bytes y hay que decodificarlos;
        // tomar el primer byte daba 0xC3 en vez de 0xF1.
        inst.op = Op::ConstI;
        inst.imm = static_cast<std::int64_t>(first_code_point(lit.str_value()));
    } else if (lit.kind() == "float") {
        inst.op = Op::ConstF;
        inst.fimm = lit.float_value();
    } else if (lit.kind() == "str") {
        // una cadena constante es el INDICE de su constante: cabe en un
        // registro y se compara como un entero.
        inst.op = Op::ConstStr;
        inst.imm = intern(lit.str_value());
    } else if (lit.kind() == "null") {
        // 'null' solo existe para los 'T?' que son un handle (ver tipo_de):
        // -1 no es ningun handle ni ningun indice de constante.
        inst.op = Op::ConstI;
        inst.imm = -1;
    } else {
        fail("el literal '" + lit.kind() + "' no baja al MIR todavia",
              e.ln(), e.col());
        return false;
    }
    dst = new_reg();
    inst.dst = dst;
    emit(std::move(inst));
    return true;
}

bool Lowering::is_float(const pb::Expr& e) const {
    const std::uint32_t id = e.type_id();
    if (id >= static_cast<std::uint32_t>(module_.types_size())) return false;
    return module_.types(static_cast<int>(id)).kind() == pb::FLOAT;
}

bool Lowering::lower_binary(const pb::Expr& e, Reg& dst) {
    const pb::BinaryOp& nodo = e.binary();
    const std::string& op = nodo.op();

    // 'and'/'or' CORTOCIRCUITAN: no son una instruccion sino una rama, y
    // aqui se ve por que el CFG explicito paga. El resultado se acumula
    // en un local temporal porque el MIR no tiene phi.
    if (op == "and" || op == "or") return lower_logical(e, dst);
    if (op == "??") {
        fail(option_message(module_.source_file(),
                             "desenvuelve un 'T?' con '?\?'"),
              e.ln(), e.col());
        return false;
    }

    Reg izq = kNoReg;
    Reg der = kNoReg;
    if (!lower_expression(nodo.left(), izq, false)) return false;
    if (!lower_expression(nodo.right(), der, false)) return false;

    // 'a == b' con un 'T?' de un escalar: se comparan los VALORES de las
    // celdas (el escalar del otro lado se encaja, y la celda fresca muere
    // al terminar la expresion). Comparar handles diria "distintos" a dos
    // celdas con el mismo numero.
    if (op == "==" || op == "!=") {
        pb::Type ti;
        pb::Type td;
        const bool hay_i = concrete_type_of(nodo.left(), ti);
        const bool hay_d = concrete_type_of(nodo.right(), td);
        const bool caja_i = hay_i && is_box(ti);
        if (caja_i || (hay_d && is_box(td))) {
            const pb::Type caja = caja_i ? ti : td;
            box_scalar(caja, nodo.left(), izq);
            box_scalar(caja, nodo.right(), der);
            dst = new_reg();
            Inst eq;
            eq.op = Op::EqCaja;
            eq.dst = dst;
            eq.a = izq;
            eq.b = der;
            eq.imm = caja.inner().kind() == pb::FLOAT ? 1 : 0;
            eq.line = e.ln();
            eq.col = e.col();
            emit(std::move(eq));
            if (op == "!=") {
                Reg no = new_reg();
                Inst neg;
                neg.op = Op::Not;
                neg.dst = no;
                neg.a = dst;
                neg.line = e.ln();
                neg.col = e.col();
                emit(std::move(neg));
                dst = no;
            }
            return true;
        }
    }

    // 'a == b' entre structs con '__eq__': lo decide el hook, como en el
    // interprete. Sin hook es identidad, que es la comparacion de
    // handles de abajo (cada copia es un objeto nuevo en los dos lados).
    if (op == "==" || op == "!=") {
        bool hecho = false;
        if (!hook_equality(e, izq, der, dst, hecho)) return false;
        if (hecho) return true;
    }

    // el ancho lo dan los OPERANDOS: en 'a < b' el resultado es bool
    // pero la instruccion depende de si a y b son enteros o flotantes.
    const bool flotante = is_float(nodo.left()) || is_float(nodo.right());
    // Una cadena no es un entero por mas que viaje como uno: '+' las pega
    // y '==' compara su texto. Con las instrucciones de entero saldrian
    // sumas e igualdades de INDICES, que es lo que hacia falta evitar.
    const bool string_of = as_text(type_id_of(nodo.left())) == 4 &&
                        as_text(type_id_of(nodo.right())) == 4;
    Op codigo;
    if (string_of && op == "+") codigo = Op::ConcatStr;
    else if (string_of && op == "==") codigo = Op::EqStr;
    else if (string_of && op == "!=") codigo = Op::NeStr;
    else if (string_of && op == "<") codigo = Op::LtStr;
    else if (string_of && op == "<=") codigo = Op::LeStr;
    else if (string_of && op == ">") codigo = Op::GtStr;
    else if (string_of && op == ">=") codigo = Op::GeStr;
    else if (string_of) {
        fail("el operador '" + op + "' entre cadenas no baja al MIR",
              e.ln(), e.col());
        return false;
    }
    else if (op == "+") codigo = flotante ? Op::AddF : Op::AddI;
    else if (op == "-") codigo = flotante ? Op::SubF : Op::SubI;
    else if (op == "*") codigo = flotante ? Op::MulF : Op::MulI;
    else if (op == "/") codigo = flotante ? Op::DivF : Op::DivI;
    else if (op == "%") codigo = flotante ? Op::RemF : Op::RemI;
    else if (op == "&") codigo = Op::AndI;
    else if (op == "|") codigo = Op::OrI;
    else if (op == "^") codigo = Op::XorI;
    else if (op == "<<") codigo = Op::ShlI;
    else if (op == ">>") codigo = Op::ShrI;
    else if (op == "==") codigo = flotante ? Op::EqF : Op::EqI;
    else if (op == "!=") codigo = flotante ? Op::NeF : Op::NeI;
    else if (op == "<") codigo = flotante ? Op::LtF : Op::LtI;
    else if (op == "<=") codigo = flotante ? Op::LeF : Op::LeI;
    else if (op == ">") codigo = flotante ? Op::GtF : Op::GtI;
    else if (op == ">=") codigo = flotante ? Op::GeF : Op::GeI;
    else {
        fail("el operador '" + op + "' no baja al MIR todavia",
              e.ln(), e.col());
        return false;
    }

    dst = new_reg();
    Inst inst;
    inst.op = codigo;
    inst.dst = dst;
    inst.a = izq;
    inst.b = der;
    inst.line = e.ln();
    inst.col = e.col();
    emit(std::move(inst));
    return true;
}

bool Lowering::lower_logical(const pb::Expr& e, Reg& dst) {
    const pb::BinaryOp& nodo = e.binary();
    const bool es_and = nodo.op() == "and";

    // el resultado vive en un SLOT y no en un registro porque llega por
    // dos caminos distintos del grafo, y sin phi un registro solo puede
    // definirse en uno.
    const std::uint32_t slot = new_slot(Type::I64, "<corto>");

    Reg izq = kNoReg;
    if (!lower_expression(nodo.left(), izq, false)) return false;

    const BlockId evaluar = new_block();
    const BlockId short_name = new_block();
    const BlockId despues = new_block();
    branch(izq, es_and ? evaluar : short_name, es_and ? short_name : evaluar);

    actual_ = evaluar;
    Reg der = kNoReg;
    const std::size_t marca = frescos_.size();
    if (!lower_expression(nodo.right(), der, false)) return false;
    drop_fresh_values(marca);   // solo existen en este camino
    emit_store(slot, der, e);
    jump(despues);

    actual_ = short_name;
    Reg constante = new_reg();
    Inst cte;
    cte.op = Op::ConstI;
    cte.dst = constante;
    cte.imm = es_and ? 0 : 1;
    cte.line = e.ln();
    cte.col = e.col();
    emit(std::move(cte));
    emit_store(slot, constante, e);
    jump(despues);

    actual_ = despues;
    dst = new_reg();
    Inst load;
    load.op = Op::LoadLocal;
    load.dst = dst;
    load.slot = slot;
    load.line = e.ln();
    load.col = e.col();
    emit(std::move(load));
    return true;
}

void Lowering::emit_store(std::uint32_t slot, Reg valor, const pb::Expr& e) {
    Inst store;
    store.op = Op::StoreLocal;
    store.slot = slot;
    store.a = valor;
    store.line = e.ln();
    store.col = e.col();
    emit(std::move(store));
}

Reg Lowering::mask_byte(Reg valor, const pb::Expr& e) {
    Reg mascara = const_int(0xFF, e.ln(), e.col());
    Reg r = new_reg();
    Inst y;
    y.op = Op::AndI;
    y.dst = r;
    y.a = valor;
    y.b = mascara;
    y.line = e.ln();
    y.col = e.col();
    emit(std::move(y));
    return r;
}

bool Lowering::lower_unary(const pb::Expr& e, Reg& dst) {
    const pb::UnaryOp& nodo = e.unary();
    Reg operando = kNoReg;
    if (!lower_expression(nodo.operand(), operando, false)) return false;
    Op codigo;
    if (nodo.op() == "not" || nodo.op() == "!") codigo = Op::Not;
    else if (nodo.op() == "~") codigo = Op::NotI;
    else if (nodo.op() == "-") {
        codigo = is_float(nodo.operand()) ? Op::NegF : Op::NegI;
    } else {
        fail("el operador unario '" + nodo.op() + "' no baja al MIR",
              e.ln(), e.col());
        return false;
    }
    dst = new_reg();
    Inst inst;
    inst.op = codigo;
    inst.dst = dst;
    inst.a = operando;
    inst.line = e.ln();
    inst.col = e.col();
    emit(std::move(inst));
    // '~' de un 'byte' no tiene signo: los 8 bits de abajo
    pb::Type tipo;
    if (codigo == Op::NotI && concrete_type_of(nodo.operand(), tipo) &&
        tipo.kind() == pb::BYTE) {
        dst = mask_byte(dst, e);
    }
    return true;
}

}  // namespace suriax::mir::lowering
