// Las llamadas al host (prototipos de la libreria) y a C++ ('#extern cpp').
#include "machine.hpp"

namespace suriax::mir::vm {

RunStatus Machine::host_call(const Inst& inst, Frame& frame) {
    if (inst.func < 0 ||
        static_cast<std::size_t>(inst.func) >= program_.hosts.size()) {
        return RunStatus::failure("primitiva del host desconocida",
                                  inst.line, inst.col);
    }
    const std::string& nombre = program_.hosts[
        static_cast<std::size_t>(inst.func)];
    // lo que cumple el C++ del programa ('#extern cpp') va primero: es lo
    // que el programa declaro, como en el interprete
    if (externos_ != nullptr &&
        static_cast<std::size_t>(inst.func) < externos_->size() &&
        (*externos_)[static_cast<std::size_t>(inst.func)] != nullptr) {
        return call_cpp(inst, frame);
    }
    if (nombre == "__write__" && inst.args.size() == 1) {
        const std::string* texto = string_of(frame.regs[inst.args[0]].i);
        if (texto == nullptr) {
            return RunStatus::failure(
                "'__write__' recibio algo que no es una cadena",
                inst.line, inst.col);
        }
        std::fputs(texto->c_str(), stdout);
        if (inst.dst != kNoReg) frame.regs[inst.dst].i = 0;
        return RunStatus{};
    }
    // Las primitivas de MEMORIA ('stdlib/mem'). La VM es el host aqui, y su
    // monton es el asignador: un bloque de n celdas es un objeto de n
    // campos, el mismo que usa un struct. No son instrucciones del MIR a
    // proposito — ver 'GetIndex' en 'mir.hpp'.
    if (nombre == "__reserve__" && inst.args.size() == 1) {
        const std::int64_t n = frame.regs[inst.args[0]].i;
        if (n < 0) {
            return raise_exception("IndiceFueraDeRango", "EXC002",
                             "__reserve__ requiere un tamaño entero >= 0 "
                             "(recibió " + std::to_string(n) + ")",
                             inst.line, inst.col);
        }
        const bool de_bytes = inst.imm == 1;
        const std::int64_t block = new_object(de_bytes ? 0 : static_cast<std::size_t>(n), -1);
        object(block)->block = true;
        object(block)->elem_layout = inst.layout;
        if (de_bytes) {
            object(block)->de_bytes = true;
            object(block)->octetos.assign(static_cast<std::size_t>(n), 0);
            add_bytes(static_cast<std::uint64_t>(n));
        }
        if (inst.dst != kNoReg) frame.regs[inst.dst].i = block;
        return RunStatus{};
    }
    if (nombre == "__copy__" && inst.args.size() == 3) {
        return copy_blocks(inst, frame);
    }
    if (nombre == "__release__" && inst.args.size() == 1) {
        const std::int64_t block = frame.regs[inst.args[0]].i;
        if (object(block) == nullptr) {
            return not_an_object(inst, block, "'__release__' sobre");
        }
        // Soltar el bloque DESTRUYE lo que tiene (sus celdas no vacias,
        // por su tipo) y lo libera. Un acceso posterior por el mismo
        // puntero es RT003, como en el interprete, que marca sus celdas
        // liberadas.
        RunStatus estado = destroy(block, inst);
        if (!estado.ok) return estado;
        if (inst.dst != kNoReg) frame.regs[inst.dst].i = 0;
        return RunStatus{};
    }
    // '__take__(bloque, i)': SACA el valor de la celda; queda vacia (0)
    if (nombre == "__take__" && inst.args.size() == 2) {
        HeapObject* obj = nullptr;
        const std::int64_t block = frame.regs[inst.args[0]].i;
        const std::int64_t i = frame.regs[inst.args[1]].i;
        RunStatus estado = check_cell(inst, block, i, obj);
        if (!estado.ok || estado.thrown) return estado;
        Value v{};
        if (obj->de_bytes) {
            v.i = obj->octetos[static_cast<std::size_t>(i)];
            obj->octetos[static_cast<std::size_t>(i)] = 0;
        } else {
            v = obj->campos[static_cast<std::size_t>(i)];
            obj->campos[static_cast<std::size_t>(i)].i = 0;
        }
        if (inst.dst != kNoReg) frame.regs[inst.dst] = v;
        return RunStatus{};
    }
    if (nombre == "__move__" && inst.args.size() == 3) {
        return move_blocks(inst, frame);
    }
    if (RunStatus status; text_call(nombre, inst, frame, status)) {
        return status;
    }
    if (RunStatus status; system_call(nombre, inst, frame, status)) {
        return status;
    }
    return RunStatus::failure(
        "RT008: la VM no cumple la primitiva '" + nombre + "': es un prototipo, "
        "y quien ejecuta tiene que aportarlo (el C++ de un '#extern cpp', o la "
        "propia VM)", inst.line, inst.col);
}

RunStatus Machine::call_cpp(const Inst& inst, Frame& frame) {
    static_assert(sizeof(Value) == 8, "un bloque cruza a C++ como un buffer de 8 bytes por celda");
    const std::size_t h = static_cast<std::size_t>(inst.func);
    const Firma& firma = program_.firmas_host[h];
    std::vector<Crudo> args;
    args.reserve(inst.args.size());
    for (std::size_t k = 0; k < inst.args.size() && k < firma.params.size(); ++k) {
        const Value v = frame.regs[inst.args[k]];
        Crudo c;
        switch (firma.params[k]) {
            case Abi::Flotante:
                c.f = v.f;
                c.flotante = true;
                break;
            case Abi::Cadena: {
                const std::string* s = string_of(v.i);
                if (s == nullptr) {
                    return RunStatus::failure("pasar a C++ algo que no es una cadena",
                                              inst.line, inst.col);
                }
                c.i = static_cast<std::int64_t>(reinterpret_cast<std::intptr_t>(s->c_str()));
                break;
            }
            case Abi::Bloque: {
                HeapObject* obj = object(v.i);
                if (obj == nullptr) return not_an_object(inst, v.i, "pasar a C++");
                c.i = static_cast<std::int64_t>(
                    reinterpret_cast<std::intptr_t>(obj->campos.data()));
                break;
            }
            case Abi::BloqueDeBytes: {
                // el buffer compacto de la VM: C++ escribe en los MISMOS bytes
                HeapObject* obj = object(v.i);
                if (obj == nullptr) return not_an_object(inst, v.i, "pasar a C++");
                if (!obj->de_bytes) {
                    return RunStatus::failure("pasar a C++ como 'byte ptr' algo que "
                                              "no es un bloque de 'byte'",
                                              inst.line, inst.col);
                }
                c.i = static_cast<std::int64_t>(
                    reinterpret_cast<std::intptr_t>(obj->octetos.data()));
                break;
            }
            case Abi::BloqueSinMaquina:
                return RunStatus::failure(
                    "RT018: este bloque de memoria no puede cruzar a '#extern cpp': "
                    "sus elementos no tienen representacion de maquina (solo 'int', "
                    "'float' y 'byte' cruzan como buffer)", inst.line, inst.col);
            default:
                c.i = v.i;
                break;
        }
        args.push_back(c);
    }
    // lo que la VM ya escribio sale antes que lo que escriba C++
    std::fflush(stdout);
    const Value salida = llamar_externo((*externos_)[h], firma.retorno, args);
    if (inst.dst != kNoReg) frame.regs[inst.dst] = salida;
    return RunStatus{};
}

std::size_t Machine::byte_of(const std::string& s, std::size_t cp) {
    std::size_t i = 0;
    std::size_t visto = 0;
    while (i < s.size() && visto < cp) {
        ++i;
        while (i < s.size() && (static_cast<unsigned char>(s[i]) & 0xC0u) == 0x80u) ++i;
        ++visto;
    }
    return i;
}

std::size_t Machine::chars_until(const std::string& s, std::size_t bytes) {
    std::size_t n = 0;
    for (std::size_t i = 0; i < bytes && i < s.size(); ++i) {
        if ((static_cast<unsigned char>(s[i]) & 0xC0u) != 0x80u) ++n;
    }
    return n;
}

}  // namespace suriax::mir::vm
