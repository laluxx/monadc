#ifndef MONAD_PRINTF_FORMAT_H
#define MONAD_PRINTF_FORMAT_H

/* MinGW's `printf` archetype means the legacy MSVCRT dialect, which rejects
 * C99 conversions such as %zu. The runtime we link accepts the C99 set. */
#if defined(__MINGW32__) && !defined(__clang__)
#define MONAD_PRINTF gnu_printf
#else
#define MONAD_PRINTF printf
#endif

#endif
