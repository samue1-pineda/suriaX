// Núcleo de memoria lógica de suriaX en C++ puro: celdas con estado LIVE/MOVED/FREED.
//
// No depende de pybind11 ni de Python: lo no primitivo llega como un id
// EXTERN opaco que administra el host.
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace suriax_mem {

enum Tag : int32_t {
    T_NULL = 0,
    T_INT = 1,     // usa 'i'
    T_FLOAT = 2,   // usa 'f'
    T_BOOL = 3,    // usa 'i' (0/1)
    T_EXTERN = 4,  // usa 'i' como id opaco del host (str/struct/puntero/...)
};

// Misma semántica que CellState de runtime/interpreter/memory/pointer.py.
enum State : int32_t {
    S_LIVE = 0,   // legible / escribible
    S_MOVED = 1,  // su valor fue transferido con 'move'
    S_FREED = 2,  // liberada con 'free'
};

// Resultado de una operación. Por valor y no con excepciones, para no atar a
// quien lo enlace al runtime de excepciones de C++.
enum Status : int32_t {
    OK = 0,
    USE_AFTER_MOVE = 1,  // leer/mover una celda MOVED
    USE_AFTER_FREE = 2,  // acceder a una celda FREED
    DOUBLE_MOVE = 3,     // 'move' sobre una ya MOVED
    DOUBLE_FREE = 4,     // 'free' sobre una ya FREED
    BAD_HANDLE = 5,      // handle fuera de rango (nunca deberia pasar)
};

struct Value {
    int32_t tag = T_NULL;
    int64_t i = 0;
    double f = 0.0;
};

struct Cell {
    Value value;
    int32_t state = S_LIVE;
};

struct Read {
    int32_t status;
    Value value;
};

// Índice en el slab. Monotónico dentro de un run (sin reuso no hay "stale
// handle"); 'reset()' recicla todo entre runs.
using Handle = uint64_t;

// Dueño de las celdas de un run; las operaciones informan con un Status.

class Manager {
public:
    Handle create(const Value& v) {
        cells_.push_back(Cell{v, S_LIVE});
        return static_cast<Handle>(cells_.size() - 1);
    }

    Read read(Handle h) const {
        if (h >= cells_.size()) return {BAD_HANDLE, Value{}};
        const Cell& c = cells_[h];
        if (c.state == S_MOVED) return {USE_AFTER_MOVE, Value{}};
        if (c.state == S_FREED) return {USE_AFTER_FREE, Value{}};
        return {OK, c.value};
    }

    // Revive una celda MOVED (como la reasignación en el análisis estático);
    // una FREED no.
    int32_t write(Handle h, const Value& v) {
        if (h >= cells_.size()) return BAD_HANDLE;
        Cell& c = cells_[h];
        if (c.state == S_FREED) return USE_AFTER_FREE;
        c.value = v;
        c.state = S_LIVE;
        return OK;
    }

    Read move_out(Handle h) {
        if (h >= cells_.size()) return {BAD_HANDLE, Value{}};
        Cell& c = cells_[h];
        if (c.state == S_MOVED) return {DOUBLE_MOVE, Value{}};
        if (c.state == S_FREED) return {USE_AFTER_FREE, Value{}};
        Value v = c.value;
        c.value = Value{};
        c.state = S_MOVED;
        return {OK, v};
    }

    int32_t free_cell(Handle h) {
        if (h >= cells_.size()) return BAD_HANDLE;
        Cell& c = cells_[h];
        if (c.state == S_FREED) return DOUBLE_FREE;
        c.value = Value{};
        c.state = S_FREED;
        return OK;
    }

    // Lectura cruda, sin mirar el estado: para reprs y trazas, no es una
    // instrucción del lenguaje. Null si el handle no es válido.
    Value peek(Handle h) const {
        return h < cells_.size() ? cells_[h].value : Value{};
    }

    int32_t state_of(Handle h) const {
        return h < cells_.size() ? cells_[h].state : -1;
    }

    std::size_t total() const { return cells_.size(); }

    std::size_t live_count() const {
        std::size_t n = 0;
        for (const Cell& c : cells_) if (c.state == S_LIVE) ++n;
        return n;
    }

    void reset() { cells_.clear(); }

private:
    std::vector<Cell> cells_;
};

}  // namespace suriax_mem
