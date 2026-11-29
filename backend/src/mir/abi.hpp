// Como cruza a C++ un tipo de la frontera ('#extern cpp'): su ABI y la firma de un prototipo del host.
#pragma once

#include "suriax/hir/view.hpp"
#include "suriax/mir/mir.hpp"

#include <algorithm>
#include <deque>
#include <unordered_set>
#include <map>
#include <set>
#include <unordered_map>
#include <memory>
#include <utility>
#include "instances.hpp"

namespace suriax::mir::lowering {

// Como cruza a C++ un tipo de la frontera, o el porque de que no cruce
// (las palabras de '_SIN_ABI' de 'runtime/extern_cpp.py').
bool abi_of(const pb::Type& t, Abi& out, std::string& why_not);
Firma prototype_signature(const hir::Image& image, const hir::Function& f);

}  // namespace suriax::mir::lowering
