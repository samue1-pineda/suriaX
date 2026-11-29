// La entrada publica: run() ejecuta un programa del MIR.
#include "machine.hpp"

namespace suriax::mir {
using namespace suriax::mir::vm;


RunStatus run(const Program& program, std::uint64_t step_limit,
              std::ostream* traza, std::vector<std::string> argumentos,
              Memoria* memoria, const std::vector<FuncionExterna>* externos,
              std::uint64_t limite_bytes) {
    if (program.entry < 0) {
        return RunStatus::failure("el programa no declara 'main'", 0, 0);
    }
    Machine machine(program, step_limit, traza, std::move(argumentos), externos,
                    limite_bytes);
    // las estadisticas de memoria salen por TODAS las salidas de 'run'
    struct AlSalir {
        Machine& m;
        Memoria* destino;
        ~AlSalir() {
            if (destino == nullptr) return;
            m.final_sweep();
            *destino = m.memory_stats();
        }
    } al_salir{machine, memoria};
    Value salida{0};
    // La INICIALIZACION de las globales corre antes de la entrada: es lo que
    // hace el interprete, y sin ella una global calculada valdria cero.
    if (program.init >= 0 &&
        !program.functions[static_cast<std::size_t>(program.init)]
             .blocks.empty()) {
        Value ignorado{0};
        const RunStatus init = machine.call(
            static_cast<std::size_t>(program.init), {}, ignorado);
        if (!init.ok) return init;
    }
    RunStatus status =
        machine.call(static_cast<std::size_t>(program.entry), {}, salida);
    if (status.thrown) {
        // escapo de todo 'try': el interprete lo llama asi y sale con 70.
        std::string raise_exception;
        if (machine.describe_exception(status.thrown_value, raise_exception)) {
            return RunStatus::failure("excepción no capturada — " + raise_exception, 0, 0);
        }
        return RunStatus::failure(
            "error no capturado — RT020: throw " +
                machine.describe_thrown(status.thrown_value, status.thrown_tag),
            0, 0);
    }
    if (status.ok) {
        status.exit = salida.i;
        machine.release_globals();
    }
    return status;
}

}  // namespace suriax::mir
