// SPDX-License-Identifier: AGPL-3.0-or-later
// The host's include/fpu.h, in place of sly1-decomp's: the root of |x| under the console's float rules (vu0_math.h).
#ifndef FPU_H
#define FPU_H

#include <cmath>

#include "common.h"
#include "vu0_math.h"

struct Fpu {
    static f32 Sqrt(f32 x) { return sly1_vu0::Fix(std::sqrt(std::fabs(x))); }
};

#endif
