// El DESPACHO: ejecuta una instruccion del MIR.
#include "machine.hpp"

namespace suriax::mir::vm {

RunStatus Machine::execute_inst(const Inst& inst, Frame& frame) {
    const auto reg = [&frame](Reg r) -> Value& { return frame.regs[r]; };

    switch (inst.op) {
        case Op::ConstI: reg(inst.dst).i = inst.imm; return RunStatus{};
        case Op::ConstF: reg(inst.dst).f = inst.fimm; return RunStatus{};
        // una cadena es el INDICE de su constante: comparar dos cadenas
        // constantes es comparar dos enteros, y da la respuesta correcta
        // porque se internan por texto.
        case Op::ConstStr: reg(inst.dst).i = inst.imm; return RunStatus{};
        case Op::LoadGlobal:
            reg(inst.dst) = globales_[inst.slot];
            return RunStatus{};
        case Op::StoreGlobal:
            globales_[inst.slot] = reg(inst.a);
            return RunStatus{};

        case Op::IntToFloat:
            reg(inst.dst).f = static_cast<double>(reg(inst.a).i);
            return RunStatus{};
        case Op::NarrowI:
            reg(inst.dst).i = narrow_int(reg(inst.a).i, inst.imm);
            return RunStatus{};
        case Op::NarrowF:
            reg(inst.dst).f = inst.imm == 16 ? to_binary16(reg(inst.a).f)
                                             : to_binary32(reg(inst.a).f);
            return RunStatus{};
        case Op::FloatToInt: {
            // SATURA en vez de desbordar: convertir un NaN o un infinito
            // con 'static_cast' es comportamiento indefinido en C++, y un
            // 'cast' no deberia poder producir basura. Es la misma
            // decision que el target web ('i64.trunc_sat_f64_s').
            const double v = reg(inst.a).f;
            if (std::isnan(v)) reg(inst.dst).i = 0;
            else if (v >= 9223372036854775808.0) {
                reg(inst.dst).i = std::numeric_limits<std::int64_t>::max();
            } else if (v <= -9223372036854775808.0) {
                reg(inst.dst).i = std::numeric_limits<std::int64_t>::min();
            } else {
                reg(inst.dst).i = static_cast<std::int64_t>(v);
            }
            return RunStatus{};
        }

        case Op::Alloc:
            reg(inst.dst).i = new_object(static_cast<std::size_t>(inst.imm),
                                           inst.layout);
            return RunStatus{};
        case Op::GetField: {
            HeapObject* obj = nullptr;
            RunStatus estado = check_field(inst, reg(inst.a).i, obj);
            if (!estado.ok) return estado;
            reg(inst.dst) = obj->campos[static_cast<std::size_t>(inst.imm)];
            return RunStatus{};
        }
        case Op::SetField: {
            HeapObject* obj = nullptr;
            RunStatus estado = check_field(inst, reg(inst.a).i, obj);
            if (!estado.ok) return estado;
            obj->campos[static_cast<std::size_t>(inst.imm)] = reg(inst.b);
            return RunStatus{};
        }
        case Op::Copy: {
            const std::int64_t origen = reg(inst.a).i;
            // copiar un 'T?' que vale null da null: no hay objeto
            if (origen == -1) {
                reg(inst.dst).i = -1;
                return RunStatus{};
            }
            if (object(origen) == nullptr) {
                return not_an_object(inst, origen, "copiar");
            }
            reg(inst.dst).i = copy_object(origen);
            return RunStatus{};
        }
        case Op::Free:
            release(reg(inst.a).i);
            return RunStatus{};
        case Op::Fallar: {
            const std::string* texto = string_of(inst.imm);
            return RunStatus::failure(texto != nullptr ? *texto : "fallo",
                                      inst.line, inst.col);
        }
        case Op::FreeLanzado: {
            const std::int64_t valor = reg(inst.a).i;
            if (is_thrown_object(valor, reg(inst.b).i)) release(valor);
            return RunStatus{};
        }
        case Op::Destruir: {
            const std::int64_t valor = reg(inst.a).i;
            if (inst.b != kNoReg && !is_thrown_object(valor, reg(inst.b).i)) {
                return RunStatus{};
            }
            if (inst.imm == 1) {
                const HeapObject* obj = object(valor);
                if (obj == nullptr || !obj->block) return RunStatus{};
            }
            return destroy(valor, inst);
        }

        case Op::GetIndex: {
            HeapObject* obj = nullptr;
            RunStatus estado = check_cell(inst, reg(inst.a).i,
                                            reg(inst.b).i, obj);
            if (!estado.ok || estado.thrown) return estado;
            const auto i = static_cast<std::size_t>(reg(inst.b).i);
            if (obj->de_bytes) {
                reg(inst.dst).i = obj->octetos[i];
            } else {
                reg(inst.dst) = obj->campos[i];
            }
            return RunStatus{};
        }
        case Op::SetIndex: {
            HeapObject* obj = nullptr;
            RunStatus estado = check_cell(inst, reg(inst.a).i,
                                            reg(inst.b).i, obj);
            if (!estado.ok || estado.thrown) return estado;
            const auto i = static_cast<std::size_t>(reg(inst.b).i);
            if (obj->de_bytes) {
                obj->octetos[i] = static_cast<std::uint8_t>(reg(inst.c).i & 0xFF);
            } else {
                obj->campos[i] = reg(inst.c);
            }
            return RunStatus{};
        }

        case Op::CallHost:
            return host_call(inst, frame);
        case Op::Move: reg(inst.dst) = reg(inst.a); return RunStatus{};
        case Op::LoadLocal:
            if (!frame.estado.empty() && frame.estado[inst.slot] != 0 &&
                !inst.synthetic) {
                return invalid_use(frame, inst, "se usa");
            }
            reg(inst.dst) = frame.slots[inst.slot];
            return RunStatus{};
        case Op::StoreLocal:
            if (!frame.estado.empty()) {
                if (frame.estado[inst.slot] == 2 && !inst.synthetic) {
                    return invalid_use(frame, inst, "se escribe");
                }
                // escribir REVIVE un slot movido: un valor nuevo no esta
                // movido (la regla de 'Cell.write')
                frame.estado[inst.slot] = 0;
            }
            frame.slots[inst.slot] = reg(inst.a);
            return RunStatus{};

        // Los enteros ENVUELVEN. En C++ el desbordamiento con signo es
        // comportamiento indefinido, asi que se hace la cuenta en el tipo
        // SIN signo —donde envolver esta definido— y se vuelve. Sin esto
        // el compilador podria optimizar asumiendo que no desborda, y el
        // resultado dejaria de coincidir con el del interprete.
        case Op::AddI:
            reg(inst.dst).i = static_cast<std::int64_t>(
                static_cast<std::uint64_t>(reg(inst.a).i) +
                static_cast<std::uint64_t>(reg(inst.b).i));
            return RunStatus{};
        case Op::SubI:
            reg(inst.dst).i = static_cast<std::int64_t>(
                static_cast<std::uint64_t>(reg(inst.a).i) -
                static_cast<std::uint64_t>(reg(inst.b).i));
            return RunStatus{};
        case Op::MulI:
            reg(inst.dst).i = static_cast<std::int64_t>(
                static_cast<std::uint64_t>(reg(inst.a).i) *
                static_cast<std::uint64_t>(reg(inst.b).i));
            return RunStatus{};
        case Op::DivI:
            if (reg(inst.b).i == 0) {
                return raise_exception("DivisionPorCero", "EXC001",
                                 "división por cero", inst.line, inst.col);
            }
            reg(inst.dst).i = div_trunc(reg(inst.a).i, reg(inst.b).i);
            return RunStatus{};
        case Op::RemI:
            if (reg(inst.b).i == 0) {
                return raise_exception("DivisionPorCero", "EXC001",
                                 "resto de una división por cero",
                                 inst.line, inst.col);
            }
            reg(inst.dst).i = rem_trunc(reg(inst.a).i, reg(inst.b).i);
            return RunStatus{};

        // Entre FLOTANTES dividir por cero NO es un error: IEEE-754 dice
        // '+inf', y eso es lo que hace la FPU y lo que hace el interprete.
        case Op::AddF: reg(inst.dst).f = reg(inst.a).f + reg(inst.b).f; return RunStatus{};
        case Op::SubF: reg(inst.dst).f = reg(inst.a).f - reg(inst.b).f; return RunStatus{};
        case Op::MulF: reg(inst.dst).f = reg(inst.a).f * reg(inst.b).f; return RunStatus{};
        case Op::DivF: reg(inst.dst).f = reg(inst.a).f / reg(inst.b).f; return RunStatus{};
        // el resto de C ('fmod'): lo que hace el interprete. Con divisor
        // cero da NaN, como IEEE-754, y no lanza.
        case Op::RemF: reg(inst.dst).f = std::fmod(reg(inst.a).f, reg(inst.b).f); return RunStatus{};

        case Op::EqI: reg(inst.dst).i = reg(inst.a).i == reg(inst.b).i; return RunStatus{};
        case Op::NeI: reg(inst.dst).i = reg(inst.a).i != reg(inst.b).i; return RunStatus{};
        case Op::LtI: reg(inst.dst).i = reg(inst.a).i < reg(inst.b).i; return RunStatus{};
        case Op::LeI: reg(inst.dst).i = reg(inst.a).i <= reg(inst.b).i; return RunStatus{};
        case Op::GtI: reg(inst.dst).i = reg(inst.a).i > reg(inst.b).i; return RunStatus{};
        case Op::GeI: reg(inst.dst).i = reg(inst.a).i >= reg(inst.b).i; return RunStatus{};

        case Op::EqF: reg(inst.dst).i = reg(inst.a).f == reg(inst.b).f; return RunStatus{};
        case Op::NeF: reg(inst.dst).i = reg(inst.a).f != reg(inst.b).f; return RunStatus{};
        case Op::LtF: reg(inst.dst).i = reg(inst.a).f < reg(inst.b).f; return RunStatus{};
        case Op::LeF: reg(inst.dst).i = reg(inst.a).f <= reg(inst.b).f; return RunStatus{};
        case Op::GtF: reg(inst.dst).i = reg(inst.a).f > reg(inst.b).f; return RunStatus{};
        case Op::GeF: reg(inst.dst).i = reg(inst.a).f >= reg(inst.b).f; return RunStatus{};

        case Op::AndI: reg(inst.dst).i = reg(inst.a).i & reg(inst.b).i; return RunStatus{};
        case Op::OrI: reg(inst.dst).i = reg(inst.a).i | reg(inst.b).i; return RunStatus{};
        case Op::XorI: reg(inst.dst).i = reg(inst.a).i ^ reg(inst.b).i; return RunStatus{};
        case Op::NotI: reg(inst.dst).i = ~reg(inst.a).i; return RunStatus{};
        case Op::ShlI:
        case Op::ShrI: {
            const std::int64_t n = reg(inst.b).i;
            if (n < 0 || n > 63) {
                return raise_exception("DesplazamientoInvalido", "EXC005",
                                 "desplazamiento de " + std::to_string(n) +
                                     " bits fuera de [0, 64)",
                                 inst.line, inst.col);
            }
            // '<<' sobre el sin signo: envuelve sin comportamiento
            // indefinido. '>>' de un con signo es aritmetico desde C++20.
            reg(inst.dst).i = inst.op == Op::ShlI
                ? static_cast<std::int64_t>(static_cast<std::uint64_t>(reg(inst.a).i) << n)
                : reg(inst.a).i >> n;
            return RunStatus{};
        }
        case Op::NegI:
            reg(inst.dst).i = static_cast<std::int64_t>(
                0u - static_cast<std::uint64_t>(reg(inst.a).i));
            return RunStatus{};
        case Op::NegF: reg(inst.dst).f = -reg(inst.a).f; return RunStatus{};
        case Op::Not: reg(inst.dst).i = reg(inst.a).i == 0; return RunStatus{};

        // 'len(s)' y 's[i]': una cadena es el indice de su constante, y
        // sus caracteres se cuentan en CODE POINTS y no en bytes — es lo
        // que cuenta 'len' en el interprete, y contar dos cosas distintas
        // con la misma cadena habria sido la trampa.
        case Op::LenStr: {
            const std::string* texto = string_of(reg(inst.a).i);
            if (texto == nullptr) {
                return RunStatus::failure(
                    "'len' sobre algo que no es una cadena del programa",
                    inst.line, inst.col);
            }
            reg(inst.dst).i = static_cast<std::int64_t>(
                code_points_of(reg(inst.a).i, *texto).largo);
            return RunStatus{};
        }
        case Op::IndexStr: {
            const std::string* texto = string_of(reg(inst.a).i);
            if (texto == nullptr) {
                return RunStatus::failure(
                    "indexar algo que no es una cadena del programa",
                    inst.line, inst.col);
            }
            const CodePoints& puntos = code_points_of(reg(inst.a).i, *texto);
            const std::int64_t i = reg(inst.b).i;
            if (i < 0 || static_cast<std::size_t>(i) >= puntos.largo) {
                // la misma excepcion del programa que el interprete
                return raise_exception("IndiceFueraDeRango", "EXC002",
                                 "indice " + std::to_string(i) +
                                     " fuera de la cadena (longitud " +
                                     std::to_string(puntos.largo) + ")",
                                 inst.line, inst.col);
            }
            const auto k = static_cast<std::size_t>(i);
            reg(inst.dst).i = puntos.ascii
                ? static_cast<unsigned char>((*texto)[k])
                : puntos.puntos[k];
            return RunStatus{};
        }
        case Op::ConcatStr: {
            const std::string* a = string_of(reg(inst.a).i);
            const std::string* b = string_of(reg(inst.b).i);
            if (a == nullptr || b == nullptr) {
                return RunStatus::failure(
                    "concatenar algo que no es una cadena", inst.line,
                    inst.col);
            }
            reg(inst.dst).i = internal_error(*a + *b);
            return RunStatus{};
        }
        case Op::ToStr: {
            std::string texto;
            RunStatus estado = write_value(reg(inst.a), inst.imm, inst, texto);
            if (!estado.ok) return estado;
            reg(inst.dst).i = internal_error(texto);
            return RunStatus{};
        }
        case Op::Formatear: {
            if (inst.imm < 0 ||
                static_cast<std::size_t>(inst.imm) >= program_.formatos.size()) {
                return RunStatus::failure("formato desconocido", inst.line, inst.col);
            }
            const Formato& f = program_.formatos[static_cast<std::size_t>(inst.imm)];
            std::string texto;
            RunStatus estado = write_value(reg(inst.a), f.modo, inst, texto, f.repr);
            if (!estado.ok) return estado;
            reg(inst.dst).i = internal_error(formatted(reg(inst.a), f, std::move(texto)));
            return RunStatus{};
        }
        case Op::Hash: {
            reg(inst.dst).i = hash_of(reg(inst.a), inst.imm);
            return RunStatus{};
        }
        case Op::EqStr:
        case Op::NeStr: {
            const std::string* a = string_of(reg(inst.a).i);
            const std::string* b = string_of(reg(inst.b).i);
            if (a == nullptr || b == nullptr) {
                return RunStatus::failure(
                    "comparar algo que no es una cadena", inst.line,
                    inst.col);
            }
            const bool iguales = *a == *b;
            reg(inst.dst).i =
                (inst.op == Op::EqStr ? iguales : !iguales) ? 1 : 0;
            return RunStatus{};
        }
        case Op::LtStr:
        case Op::LeStr:
        case Op::GtStr:
        case Op::GeStr: {
            const std::string* a = string_of(reg(inst.a).i);
            const std::string* b = string_of(reg(inst.b).i);
            if (a == nullptr || b == nullptr) {
                return RunStatus::failure(
                    "ordenar algo que no es una cadena", inst.line,
                    inst.col);
            }
            // char_traits<char> compara como 'unsigned char': el orden de
            // los bytes UTF-8 es el de los puntos de codigo
            const int c = a->compare(*b);
            bool r = false;
            switch (inst.op) {
                case Op::LtStr: r = c < 0; break;
                case Op::LeStr: r = c <= 0; break;
                case Op::GtStr: r = c > 0; break;
                default: r = c >= 0; break;
            }
            reg(inst.dst).i = r ? 1 : 0;
            return RunStatus{};
        }
        case Op::EqCaja: {
            const std::int64_t a = reg(inst.a).i;
            const std::int64_t b = reg(inst.b).i;
            if (a == -1 || b == -1) {
                reg(inst.dst).i = a == b ? 1 : 0;
                return RunStatus{};
            }
            const HeapObject* x = object(a);
            const HeapObject* y = object(b);
            if (x == nullptr || x->campos.empty()) return not_an_object(inst, a, "comparar");
            if (y == nullptr || y->campos.empty()) return not_an_object(inst, b, "comparar");
            reg(inst.dst).i = inst.imm == 1
                ? (x->campos[0].f == y->campos[0].f ? 1 : 0)
                : (x->campos[0].i == y->campos[0].i ? 1 : 0);
            return RunStatus{};
        }
        // La transferencia no mueve nada en ejecucion: el valor ya esta
        // donde esta. Lo unico que cambia es que su ambito deja de
        // destruirlo.
        case Op::MarkMoved:
            if (!frame.estado.empty()) {
                const std::uint8_t antes = frame.estado[inst.slot];
                const std::string nombre = slot_name(frame, inst.slot);
                if (antes == 2) {
                    return RunStatus::failure(
                        std::string("RT003: ") +
                            (inst.libera ? "doble 'free' sobre '"
                                         : "'move' sobre '") +
                            nombre + (inst.libera ? "'" : "' ya liberado"),
                        inst.line, inst.col);
                }
                if (antes == 1 && !inst.libera) {
                    return RunStatus::failure(
                        "RT002: '" + nombre + "' ya fue movido",
                        inst.line, inst.col);
                }
                frame.estado[inst.slot] = inst.libera ? 2 : 1;
            }
            if (inst.imm >= 0) {
                frame.slots[static_cast<std::size_t>(inst.imm)].i = 0;
            }
            return RunStatus{};
        case Op::Borrow:
            if (!frame.estado.empty() && frame.estado[inst.slot] != 0 &&
                !inst.synthetic) {
                return invalid_use(frame, inst, "se usa");
            }
            reg(inst.dst) = frame.slots[inst.slot];
            return RunStatus{};
        case Op::Call: {
            if (inst.func < 0 ||
                static_cast<std::size_t>(inst.func) >=
                    program_.functions.size()) {
                return RunStatus::failure("llamada a una funcion que no "
                                          "esta en el programa",
                                          inst.line, inst.col);
            }
            std::vector<Value> args;
            args.reserve(inst.args.size());
            for (Reg r : inst.args) args.push_back(frame.regs[r]);
            // Un destructor sobre algo que YA se destruyo no corre: un
            // 'free p' por un puntero destruye el objeto, y su dueño,
            // al cerrar su ambito, ya no tiene nada que destruir (el
            // interprete tampoco lo repite)
            if (inst.destructor && !args.empty() && object(args[0].i) == nullptr) {
                return RunStatus{};
            }
            Value salida{0};
            RunStatus status =
                call(static_cast<std::size_t>(inst.func), args, salida);
            // Un destructor que lanza TERMINA el programa: si subiera,
            // durante un desenrollado habria dos excepciones en vuelo y el
            // 'catch' se quedaria con la segunda. Es la regla de C++ y la
            // del interprete ('_destruir').
            if (status.thrown && inst.destructor) {
                const Function& destructor =
                    program_.functions[static_cast<std::size_t>(inst.func)];
                return RunStatus::failure(
                    "RT021: el " + destructor.name +
                        (destructor.unit.empty() ? std::string()
                                                 : " de '" + destructor.unit + "'") +
                        " lanzo: un destructor nunca puede lanzar. Si "
                        "liberar puede fallar, registra el fallo y deja "
                        "que el __free__ termine normalmente",
                    inst.line, inst.col);
            }
            // una excepcion del callee sube tal cual: quien decide si se
            // atrapa es el BLOQUE, que sabe si hay un 'try' alrededor.
            if (status.thrown) return status;
            if (!status.ok) {
                // la posicion del sitio de LLAMADA si el fallo no traia
                // una suya: sin ella el error apunta al vacio.
                if (status.line == 0) {
                    status.line = inst.line;
                    status.col = inst.col;
                }
                return status;
            }
            if (inst.dst != kNoReg) reg(inst.dst) = salida;
            return RunStatus{};
        }
    }
    return RunStatus::failure("instruccion desconocida", inst.line,
                              inst.col);
}

}  // namespace suriax::mir::vm
