// Lowering de las llamadas: a funciones, a metodos, a hooks y al host.
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::lower_call(const pb::Expr& e, Reg& dst, bool descartar) {
    // A que llama esto ya lo decidio 'hir/resolve': aqui no se vuelve a
    // buscar. Esa es la razon de que resolve exista antes que el MIR.
    const hir::Call* sitio = resolved_.site_of(e);
    if (sitio == nullptr) {
        fail("esta llamada no se resolvio", e.ln(), e.col());
        return false;
    }
    // VM003: el dueño del hook es un PARAMETRO de tipo de esta unidad, no
    // un tipo: la llamada la prometio una cota (ver 'bound_call_message')
    const std::string& dueno_hook = e.call().hook().owner_type();
    if (sitio->target == hir::CallTarget::Unresolved && !dueno_hook.empty() &&
        declares_type_param(module_, dueno_hook)) {
        fail(bound_call_message(module_.source_file(), dueno_hook), e.ln(), e.col());
        return false;
    }
    Inst inst;
    if (sitio->target == hir::CallTarget::Function) {
        inst.op = Op::Call;
        inst.func = sitio->index;
    } else if (sitio->target == hir::CallTarget::Host) {
        // Un PROTOTIPO lo cumple quien ejecuta. El MIR guarda su nombre y
        // no su cuerpo: es la misma costura que usa el interprete, y la
        // que hara que el backend nativo enlace el simbolo de verdad.
        inst.op = Op::CallHost;
        inst.func = host(resolved_.functions[
            static_cast<std::size_t>(sitio->index)]);
    } else if (sitio->target == hir::CallTarget::Method) {
        // un metodo es una funcion corriente con el receptor de primer
        // argumento; quien es ya lo decidio 'resolve' por (dueno, nombre)
        inst.op = Op::Call;
        inst.func = sitio->index;
    } else if (sitio->target == hir::CallTarget::Hook) {
        int destino = -1;
        if (!hook_function(e.call().hook(), destino)) {
            fail("el hook de esta llamada no esta ligado a ninguna "
                  "funcion de la imagen", e.ln(), e.col());
            return false;
        }
        inst.op = Op::Call;
        inst.func = destino;
    } else if (sitio->target == hir::CallTarget::Native) {
        return lower_native(e, dst);
    } else if (sitio->target == hir::CallTarget::Variant) {
        std::string item;
        const pb::EnumDecl* en = sum_of_member(e.call().callee(), item);
        if (en == nullptr) {
            fail("no se encontro el enum de la variante '" +
                      sitio->name + "'", e.ln(), e.col());
            return false;
        }
        std::vector<Reg> payload;
        for (const pb::Expr& arg : e.call().args()) {
            Reg reg = kNoReg;
            if (!lower_expression(arg, reg, false)) return false;
            if (arg.node_case() == pb::Expr::kMoveExpr && is_owned_value(arg)) {
                fresh(reg);
            }
            copy_if_place(arg, reg);
            pb::Type destino;
            if (payload_type(e, item, static_cast<int>(payload.size()), destino)) {
                box_scalar(destino, arg, reg);
            }
            payload.push_back(reg);
        }
        // la variante es su dueña cuando existe, no antes (ver las llamadas)
        for (const Reg r : payload) consume(r);
        if (!lower_variant(*en, item, payload, e, dst)) return false;
        // descartada ('E.V(R{...});'): muere al cerrar la sentencia
        if (e.call().temp_by_type()) register_temporary_by_type(dst);
        return true;
    } else {
        fail(std::string("esta llamada se resolvio a '") +
                  hir::to_string(sitio->target) +
                  "', que el MIR no baja todavia", e.ln(), e.col());
        return false;
    }
    inst.line = e.ln();
    inst.col = e.col();
    if (inst.op == Op::Call) {
        // la instancia para los tipos concretos de ESTA llamada
        std::vector<pb::Type> tipos;
        std::vector<bool> hay;
        const auto anotar = [&](const pb::Expr& x) {
            pb::Type t;
            hay.push_back(concrete_type_of(x, t));
            tipos.push_back(std::move(t));
        };
        if (sitio->target == hir::CallTarget::Method) {
            anotar(e.call().callee().member().obj());
        }
        for (const pb::Expr& arg : e.call().args()) anotar(arg);
        std::vector<const pb::Type*> args;
        for (std::size_t i = 0; i < tipos.size(); ++i) {
            args.push_back(hay[i] ? &tipos[i] : nullptr);
        }
        pb::Type resultado;
        const bool con_resultado = concrete_type_of(e, resultado);
        inst.func = instancias_.instance_for(inst.func, args,
                                     con_resultado ? &resultado : nullptr);
    } else if (inst.op == Op::CallHost &&
               resolved_.functions[static_cast<std::size_t>(sitio->index)].name ==
                   "__reserve__") {
        // un bloque de objetos: sus celdas son de quien lo reserva, y se
        // copian y se sueltan con el
        pb::Type lower_block;
        if (concrete_type_of(e, lower_block) && lower_block.has_inner() &&
            formas_.is_owned(lower_block.inner())) {
            inst.layout = formas_.shape(lower_block.inner());
        }
        // un bloque de 'byte' es COMPACTO: un byte por celda (imm = 1)
        if (concrete_type_of(e, lower_block) && lower_block.has_inner() &&
            lower_block.inner().kind() == pb::BYTE) {
            inst.imm = 1;
        }
    }
    // 'p.doble()' pasa 'p' de primer argumento: el receptor no viaja en
    // 'args', viaja en el callee.
    if (sitio->target == hir::CallTarget::Method) {
        Reg receptor = kNoReg;
        const pb::Expr& object = e.call().callee().member().obj();
        // un receptor 'T ptr' que vive en una celda (un enum sin
        // payload) recibe el PRESTAMO de la celda, no su valor: como
        // '&e', y como el interprete
        bool prestado = false;
        if (param_is_pointer(inst, 0) && object.node_case() == pb::Expr::kIdentifier) {
            const auto slot = nombres_.find(object.identifier().name());
            if (slot != nombres_.end() && is_cell(slot->second)) {
                receptor = new_reg();
                Inst borrow;
                borrow.op = Op::Borrow;
                borrow.dst = receptor;
                borrow.slot = slot->second;
                borrow.line = object.ln();
                borrow.col = object.col();
                emit(std::move(borrow));
                prestado = true;
            }
        }
        if (!prestado && !lower_expression(object, receptor, false)) return false;
        inst.args.push_back(receptor);
    }
    // El parametro por valor es el nuevo dueño de su argumento, pero
    // recien cuando la llamada ocurre: si un argumento POSTERIOR lanza
    // ('usa(C{...}, falla())'), los anteriores siguen siendo temporales
    // y se liberan por el camino de la excepcion.
    std::vector<Reg> por_consumir;
    for (const pb::Expr& arg : e.call().args()) {
        Reg reg = kNoReg;
        if (!lower_expression(arg, reg, false)) return false;
        // 'move x' deja el valor sin dueño hasta que la llamada ocurre: si
        // un argumento posterior lanza, muere por el camino de la excepcion
        if (arg.node_case() == pb::Expr::kMoveExpr && is_owned_value(arg)) fresh(reg);
        if (!param_is_pointer(inst, inst.args.size())) {
            copy_if_place(arg, reg);
            pb::Type destino;
            if (param_type(inst, inst.args.size(), destino)) {
                box_scalar(destino, arg, reg);
            }
            por_consumir.push_back(reg);
        }
        inst.args.push_back(reg);
    }
    for (const Reg r : por_consumir) consume(r);
    // un resultado que posee recursos se guarda aunque se descarte: es
    // justo el temporal que hay que destruir al cerrar la sentencia
    const bool temporal = e.call().has_temp_drop() &&
                          !e.call().temp_drop().owner_type().empty();
    const bool is_owned = inst.op == Op::Call && is_owned_value(e);
    if (!descartar || temporal || is_owned) {
        dst = new_reg();
        inst.dst = dst;
    }
    emit(std::move(inst));
    if (temporal) register_temporary(dst, e.call().temp_drop());
    else if (is_owned && e.call().temp_by_type()) register_temporary_by_type(dst);
    else if (is_owned) fresh(dst);
    return true;
}

bool Lowering::param_is_pointer(const Inst& inst, std::size_t i) const {
    if (inst.op != Op::Call || inst.func < 0) return false;
    const std::size_t base = instancias_.base_of(static_cast<std::size_t>(inst.func));
    if (base >= resolved_.functions.size()) return false;
    const hir::Function& f = resolved_.functions[base];
    if (f.decl == nullptr || static_cast<int>(i) >= f.decl->params_size()) return false;
    const hir::Unit* suya = unit_of(f.unit);
    if (suya == nullptr) return false;
    const pb::Type* t = Shapes::type_in(suya->module(),
                                        f.decl->params(static_cast<int>(i)).type_id());
    return t != nullptr && t->kind() == pb::POINTER;
}

}  // namespace suriax::mir::lowering
