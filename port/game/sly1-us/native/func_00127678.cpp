// SPDX-License-Identifier: AGPL-3.0-or-later
// Native implementation of the object's local-velocity property getter.
#include "common.h"
#include "placed_object.h"
#include "vu0.h"

void func_00127678(PlacedObject* self, Vec4* out)
{
    Vec4 velocity;
    self->desc02()->m20(self, &velocity);
    Vu0::Q(*out) = Vu0::RotateTransposed(self->rot, Vu0::Q(velocity));
}
