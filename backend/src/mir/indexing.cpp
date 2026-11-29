// Lectura y escritura por indice.
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::lower_index(const pb::Expr& e, Reg& dst) {
    Reg base = kNoReg;
    if (!lower_expression(e.index().obj(), base, false)) return false;
    Reg indice = kNoReg;
    if (!lower_expression(e.index().index(), indice, false)) return false;

    // El nodo 'Index' no lleva HookRef: la clave se arma con el tipo
    // ESTATICO del objeto, que es la misma que uso el frontend para
    // indexar el hook (dueno + INDEX).
    int destino = -1;
    const pb::Type* dueno = nominal_of(type_id_of(e.index().obj()));
    pb::HookRef ref;
    if (dueno != nullptr) {
        ref.set_owner_type(dueno->name());
        ref.set_kind(pb::INDEX);
    }
    // igual que al escribir: el hook manda, y si no lo hay se indexa el
    // bloque crudo
    if (dueno != nullptr && hook_function(ref, destino)) {
        destino = hook_instance(destino, e.index().obj(), &e);
        dst = new_reg();
        Inst llamar;
        llamar.op = Op::Call;
        llamar.func = destino;
        llamar.dst = dst;
        llamar.args.push_back(base);
        llamar.args.push_back(indice);
        llamar.line = e.ln();
        llamar.col = e.col();
        emit(std::move(llamar));
        if (is_owned_value(e)) fresh(dst);   // '__index__' devuelve una copia
        return true;
    }

    // Sobre un PUNTERO es el indexado crudo de un bloque, no el de una
    // cadena: son dos cosas distintas que se escriben igual, y bajar la
    // una como la otra leeria una tabla de constantes en vez de memoria.
    dst = new_reg();
    Inst inst;
    inst.op = is_pointer(type_id_of(e.index().obj())) ? Op::GetIndex
                                                      : Op::IndexStr;
    inst.dst = dst;
    inst.a = base;
    inst.b = indice;
    inst.line = e.ln();
    inst.col = e.col();
    emit(std::move(inst));
    return true;
}

bool Lowering::lower_index_assignment(const pb::Expr& e, Reg& dst) {
    const pb::Expr& objetivo = e.assignment().target();
    Reg base = kNoReg;
    if (!lower_expression(objetivo.index().obj(), base, false)) return false;
    Reg indice = kNoReg;
    if (!lower_expression(objetivo.index().index(), indice, false)) return false;
    Reg valor = kNoReg;
    if (!lower_expression(e.assignment().value(), valor, false)) return false;
    copy_if_place(e.assignment().value(), valor);
    consume(valor);

    // Primero el hook, y si no lo hay, el bloque crudo. Es el orden del
    // interprete, y hace falta que sea el mismo: 'self.datos[i]' dentro
    // de un vector generico apunta a 'T', que es una VARIABLE de tipo y
    // no declara ningun hook — ahi la escritura es cruda.
    int destino = -1;
    const pb::Type* dueno = nominal_of(type_id_of(objetivo.index().obj()));
    if (dueno != nullptr) {
        pb::HookRef ref;
        ref.set_owner_type(dueno->name());
        ref.set_kind(pb::INDEX_SET);
        if (hook_function(ref, destino)) {
            destino = hook_instance(destino, objetivo.index().obj(), nullptr);
            Inst llamar;
            llamar.op = Op::Call;
            llamar.func = destino;
            llamar.args.push_back(base);
            llamar.args.push_back(indice);
            llamar.args.push_back(valor);
            llamar.line = e.ln();
            llamar.col = e.col();
            emit(std::move(llamar));
            dst = valor;
            return true;
        }
    }

    if (!is_pointer(type_id_of(objetivo.index().obj()))) {
        fail("escribir por indice solo baja sobre un bloque o sobre un "
              "tipo con '__index_set__'", e.ln(), e.col());
        return false;
    }
    if (is_owned_value(objetivo)) {
        // la celda era dueña de lo que tenia: muere (una celda sin usar
        // vale 0, que no es ningun objeto)
        Reg viejo = new_reg();
        Inst get;
        get.op = Op::GetIndex;
        get.dst = viejo;
        get.a = base;
        get.b = indice;
        get.line = e.ln();
        get.col = e.col();
        get.synthetic = true;
        emit(std::move(get));
        if (e.assignment().drops_old()) emit_destroy(viejo);
        else emit_free(viejo);
    }
    Inst inst;
    inst.op = Op::SetIndex;
    inst.a = base;
    inst.b = indice;
    inst.c = valor;
    inst.line = e.ln();
    inst.col = e.col();
    emit(std::move(inst));
    dst = valor;
    return true;
}

}  // namespace suriax::mir::lowering
