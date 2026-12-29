#ifndef MONAD_DEBUG_FLAG_H
#define MONAD_DEBUG_FLAG_H

#include <stdbool.h>
#include <stdlib.h>

/* Compiler tracing switches are tested once per syntax node.  The environment
 * does not change during a run, so each site asks for its variable once. */
static inline bool monad_debug_flag(signed char *state, const char *name) {
  if (*state == 0)
    *state = getenv(name) ? 1 : -1;
  return *state > 0;
}

#define MONAD_DEBUG_FLAG(name)                                                 \
  (__extension__({                                                             \
    static signed char monad_debug_flag_state;                                 \
    monad_debug_flag(&monad_debug_flag_state, name);                           \
  }))

#endif
