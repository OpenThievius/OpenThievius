// SPDX-License-Identifier: AGPL-3.0-or-later
// The host's include/varargs.h, in place of sly1-decomp's: the same two macros over the compiler's own va_list. A function that
// used them by hand needs its va_list ended only where the ABI asks for it, and no supported one does.
#ifndef VARARGS_H
#define VARARGS_H

#include <stdarg.h>

#endif
