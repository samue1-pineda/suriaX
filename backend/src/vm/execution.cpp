// Llamadas y el recorrido de los bloques de una funcion.
#include "machine.hpp"

namespace suriax::mir::vm {

RunStatus Machine::call(std::size_t indice, const std::vector<Value>& args,
               Value& salida) {
    const Function& fn = program_.functions[indice];
    if (depth_ >= kMaxDepth) {
        // Las mismas palabras que el interprete.
        return RunStatus::failure(
            "RT019: desbordamiento de pila al llamar a '" + fn.name + "': " +
                std::to_string(depth_) + " llamadas anidadas (¿una recursión "
                "sin caso base?)", 0, 0);
    }
    if (fn.blocks.empty()) {
        return RunStatus::failure(
            "la funcion '" + fn.name + "' no tiene cuerpo en el MIR" +
                (fn.prototype ? " (es un prototipo: lo aporta el host, y "
                                "la VM todavia no liga prototipos)" : ""),
            0, 0);
    }

    Frame frame;
    frame.fn = &fn;
    frame.slots.assign(fn.slots.size(), Value{0});
    frame.regs.assign(fn.regs, Value{0});
    if (fn.vigila_estado) frame.estado.assign(fn.slots.size(), 0);
    for (std::size_t i = 0; i < args.size() && i < fn.params; ++i) {
        frame.slots[i] = args[i];
    }

    if (traza_ != nullptr) {
        *traza_ << "[call] " << fn.name << " (" << depth_ << ")\n";
    }
    ++depth_;
    marcos_.push_back(&frame);
    const RunStatus status = execute(fn, frame, salida);
    marcos_.pop_back();
    --depth_;
    if (traza_ != nullptr) {
        *traza_ << "[ret ] " << fn.name
                << (status.thrown ? "  (lanza)" : "") << "\n";
    }
    return status;
}

RunStatus Machine::execute(const Function& fn, Frame& frame, Value& salida) {
    BlockId actual = 0;
    while (true) {
        // El inicio de un bloque es un punto seguro para recoger cadenas:
        // ninguna instruccion esta a medias con una cadena en la mano.
        if (barrido_pendiente_) sweep_strings();
        if (actual >= fn.blocks.size()) {
            return RunStatus::failure("salto a un bloque que no existe",
                                      0, 0);
        }
        const Block& block = fn.blocks[actual];
        bool atrapada = false;
        for (const Inst& inst : block.insts) {
            if (limite_ != 0 && ++pasos_ > limite_) {
                return RunStatus::failure(
                    "RT010: limite de pasos alcanzado (" +
                        std::to_string(limite_) + "): el programa no "
                        "termina o hace falta subir el limite",
                    inst.line, inst.col);
            }
            RunStatus status = execute_inst(inst, frame);
            // Se reporta la instruccion que se paso de la memoria, despues de
            // recoger las cadenas que nadie usa (un programa correcto no
            // debe fallar por basura que el barrido no paso a buscar). Si la
            // instruccion lanzo, el valor viaja en 'status' y no se barre.
            if (excedida_ && status.ok && !status.thrown) {
                sweep_strings();
                if (memoria_.bytes <= limite_bytes_) excedida_ = false;
            }
            if (excedida_ && status.ok && !status.thrown) {
                return RunStatus::failure(
                    "RT023: memoria maxima alcanzada (" +
                        std::to_string(limite_bytes_) + " bytes): el programa "
                        "llego a usar " + std::to_string(memoria_.bytes) +
                        "; sube --memoria-max o revisa que no acumule",
                    inst.line, inst.col);
            }
            if (status.thrown) {
                // Una llamada lanzo: si este bloque esta protegido, el control
                // salta a su pad con el valor y su etiqueta.
                if (block.handler < 0) return status;
                frame.slots[static_cast<std::size_t>(fn.throw_slot)]
                    .i = status.thrown_value;
                frame.slots[static_cast<std::size_t>(fn.tag_slot)]
                    .i = status.thrown_tag;
                atrapada = true;
                break;
            }
            if (!status.ok) return status;
        }

        if (atrapada) {
            actual = static_cast<BlockId>(block.handler);
            continue;
        }

        switch (block.term) {
            case Term::Jump:
                actual = block.target;
                break;
            case Term::Branch:
                actual = frame.regs[block.cond].i != 0 ? block.target
                                                        : block.otherwise;
                break;
            case Term::Return:
                salida = block.has_value ? frame.regs[block.value]
                                          : Value{0};
                return RunStatus{};
            case Term::Throw: {
                const std::int64_t valor = frame.regs[block.value].i;
                // -1 = relanzar lo que ya viajaba, con su etiqueta original.
                const std::int64_t tag =
                    block.tag >= 0
                        ? block.tag
                        : frame.slots[static_cast<std::size_t>(
                              fn.tag_slot)].i;
                if (block.handler >= 0) {
                    frame.slots[static_cast<std::size_t>(fn.throw_slot)]
                        .i = valor;
                    frame.slots[static_cast<std::size_t>(fn.tag_slot)]
                        .i = tag;
                    actual = static_cast<BlockId>(block.handler);
                    break;
                }
                RunStatus fuera;
                fuera.thrown = true;
                fuera.thrown_value = valor;
                fuera.thrown_tag = tag;
                return fuera;
            }
            case Term::Unreachable:
                return RunStatus::failure(
                    "se alcanzo un bloque sin terminador: el lowering "
                    "dejo el grafo abierto", 0, 0);
        }
    }
}

}  // namespace suriax::mir::vm
