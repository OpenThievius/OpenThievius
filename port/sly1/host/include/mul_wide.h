/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* The host's include/mul_wide.h, in place of sly1-decomp's: both halves of an unsigned 32 by 32 bit product. */
#ifndef MUL_WIDE_H
#define MUL_WIDE_H

#define MUL_WIDE(high, low, a, b) \
    do { \
        unsigned long long product_ = (unsigned long long)(unsigned)(a) * (unsigned)(b); \
        (low) = (unsigned)product_; \
        (high) = (unsigned)(product_ >> 32); \
    } while (0)

#endif
