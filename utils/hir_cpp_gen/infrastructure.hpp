// --- infraestructura: lectura del formato y contenedores ---------------------

namespace detalle {

// Lee el formato de protobuf (varints, 64/32 bits fijos, bloques con longitud).
// Todas las lecturas comprueban el límite: un .phir truncado o corrupto hace
// fallar la lectura, nunca lee fuera del búfer.
class Lector {
 public:
    Lector(const unsigned char* datos, std::size_t largo) : datos_(datos), largo_(largo) {}

    std::size_t pos() const { return pos_; }

    bool varint(std::uint64_t& valor) {
        valor = 0;
        for (int corrimiento = 0; corrimiento < 64; corrimiento += 7) {
            if (pos_ >= largo_) return false;
            const unsigned char byte = datos_[pos_++];
            valor |= static_cast<std::uint64_t>(byte & 0x7F) << corrimiento;
            if ((byte & 0x80) == 0) return true;
        }
        return false;
    }

    bool fijo64(std::uint64_t& valor) {
        if (largo_ - pos_ < 8) return false;
        valor = 0;
        for (int i = 0; i < 8; ++i) {
            valor |= static_cast<std::uint64_t>(datos_[pos_ + static_cast<std::size_t>(i)]) << (8 * i);
        }
        pos_ += 8;
        return true;
    }

    bool fijo32(std::uint32_t& valor) {
        if (largo_ - pos_ < 4) return false;
        valor = 0;
        for (int i = 0; i < 4; ++i) {
            valor |= static_cast<std::uint32_t>(datos_[pos_ + static_cast<std::size_t>(i)]) << (8 * i);
        }
        pos_ += 4;
        return true;
    }

    // Un bloque con longitud: deja en 'hasta' dónde termina (sin pasar de 'fin').
    bool largo(std::size_t& hasta, std::size_t fin) {
        std::uint64_t n;
        if (!varint(n) || n > fin - pos_) return false;
        hasta = pos_ + static_cast<std::size_t>(n);
        return true;
    }

    bool texto(std::string& destino, std::size_t fin) {
        std::size_t hasta;
        if (!largo(hasta, fin)) return false;
        destino.assign(reinterpret_cast<const char*>(datos_ + pos_), hasta - pos_);
        pos_ = hasta;
        return true;
    }

    // Un campo que el esquema no conoce: se salta, no se inventa (wire.py hace
    // lo mismo). Un tipo de wire desconocido es un archivo corrupto.
    bool salta(int tipo) {
        std::uint64_t basura;
        switch (tipo) {
            case 0: return varint(basura);
            case 1: return fijo64(basura);
            case 5: { std::uint32_t b32; return fijo32(b32); }
            case 2: {
                std::size_t hasta;
                if (!largo(hasta, largo_)) return false;
                pos_ = hasta;
                return true;
            }
            default: return false;
        }
    }

 private:
    const unsigned char* datos_;
    std::size_t largo_;
    std::size_t pos_ = 0;
};

// Un mensaje singular: puede faltar. Se copia en profundidad (los mensajes son
// valores, como en protoc) y permite tipos recursivos (Expr dentro de Expr).
template <class T>
class Caja {
 public:
    Caja() = default;
    Caja(const Caja& otra) : p_(otra.p_ ? std::make_unique<T>(*otra.p_) : nullptr) {}
    Caja& operator=(const Caja& otra) {
        if (this != &otra) p_ = otra.p_ ? std::make_unique<T>(*otra.p_) : nullptr;
        return *this;
    }
    Caja(Caja&&) noexcept = default;
    Caja& operator=(Caja&&) noexcept = default;
    ~Caja() = default;

    bool hay() const { return p_ != nullptr; }
    const T& valor() const { return *p_; }
    T& crea() {
        if (!p_) p_ = std::make_unique<T>();
        return *p_;
    }
    void borra() { p_.reset(); }

 private:
    std::unique_ptr<T> p_;
};

// map<string, M>: claves en orden (determinista, a diferencia de protobuf, cuyo
// orden de iteración no está definido). Guarda los valores en un vector para
// admitir tipos recursivos (Symbol dentro de Symbol).
template <class V>
class Mapa {
 public:
    using value_type = std::pair<const std::string&, const V&>;

    class iterator {
     public:
        using iterator_category = std::forward_iterator_tag;
        using difference_type = std::ptrdiff_t;
        using value_type = Mapa::value_type;
        using pointer = void;
        using reference = value_type;

        struct Flecha {
            value_type par;
            const value_type* operator->() const { return &par; }
        };

        iterator(const Mapa* mapa, std::map<std::string, std::size_t>::const_iterator it)
            : mapa_(mapa), it_(it) {}
        value_type operator*() const { return {it_->first, mapa_->valores_[it_->second]}; }
        Flecha operator->() const { return Flecha{**this}; }
        iterator& operator++() { ++it_; return *this; }
        iterator operator++(int) { iterator copia = *this; ++it_; return copia; }
        bool operator==(const iterator& otro) const { return it_ == otro.it_; }
        bool operator!=(const iterator& otro) const { return it_ != otro.it_; }

     private:
        const Mapa* mapa_;
        std::map<std::string, std::size_t>::const_iterator it_;
    };
    using const_iterator = iterator;

    bool empty() const { return indice_.empty(); }
    std::size_t size() const { return indice_.size(); }
    iterator begin() const { return iterator(this, indice_.begin()); }
    iterator end() const { return iterator(this, indice_.end()); }
    iterator find(const std::string& clave) const { return iterator(this, indice_.find(clave)); }
    std::size_t count(const std::string& clave) const { return indice_.count(clave); }
    bool contains(const std::string& clave) const { return indice_.count(clave) != 0; }
    const V& at(const std::string& clave) const {
        const auto it = indice_.find(clave);
        if (it == indice_.end()) throw std::out_of_range("clave ausente en el mapa del HIR: " + clave);
        return valores_[it->second];
    }

    // Para el lector: la entrada de 'clave' (una clave repetida: gana la última,
    // como en protobuf).
    V& inserta(const std::string& clave) {
        const auto it = indice_.find(clave);
        if (it != indice_.end()) return valores_[it->second];
        indice_.emplace(clave, valores_.size());
        return valores_.emplace_back();
    }

 private:
    std::map<std::string, std::size_t> indice_;
    std::vector<V> valores_;
};

}  // namespace detalle
