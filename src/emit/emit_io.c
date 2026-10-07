/* Text writer, bounded error reporting, and trace hook for the emit layer.
 * Ported from Nytrix's native support routines (MIT, Copyright (c) 2026 x3ric). */
#include "emit_internal.h"
#include "emit_compat.h"

#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <strings.h>

bool native_writer_reserve(native_writer_t *w, size_t extra) {
  if (!w || extra == 0)
    return true;
  size_t needed = 0;
  if (!native_size_mul_ok(0, 0, &needed) || w->len > SIZE_MAX - extra)
    return false;
  needed = w->len + extra + 1;
  if (needed <= w->cap)
    return true;
  size_t cap = w->cap ? w->cap : 256;
  while (cap < needed) {
    if (cap > SIZE_MAX / 2) {
      cap = needed;
      break;
    }
    cap *= 2;
  }
  char *grown = realloc(w->data, cap);
  if (!grown)
    return false;
  w->data = grown;
  w->cap = cap;
  return true;
}

bool native_put(native_writer_t *w, const char *s) {
  if (!w || !s)
    return false;
  size_t len = strlen(s);
  if (!native_writer_reserve(w, len))
    return false;
  memcpy(w->data + w->len, s, len);
  w->len += len;
  w->data[w->len] = '\0';
  return true;
}

bool native_printf(native_writer_t *w, const char *fmt, ...) {
  if (!w || !fmt)
    return false;
  va_list args;
  va_start(args, fmt);
  va_list copy;
  va_copy(copy, args);
  int needed = vsnprintf(NULL, 0, fmt, copy);
  va_end(copy);
  if (needed < 0 || !native_writer_reserve(w, (size_t)needed)) {
    va_end(args);
    return false;
  }
  vsnprintf(w->data + w->len, (size_t)needed + 1, fmt, args);
  va_end(args);
  w->len += (size_t)needed;
  return true;
}

void native_writer_free(native_writer_t *w) {
  if (!w)
    return;
  free(w->data);
  w->data = NULL;
  w->len = 0;
  w->cap = 0;
}

void native_set_err(char *err, size_t err_len, const char *fmt, ...) {
  if (!err || err_len == 0)
    return;
  va_list args;
  va_start(args, fmt);
  vsnprintf(err, err_len, fmt, args);
  va_end(args);
}

/*
 * Channel-aware trace gate. A channel fires when either its own variable or
 * the shared TRACE_EMIT switch is set, so "TRACE_EMIT=1 ./monad test" lights
 * up every emitter trace while a narrow "TRACE_VECTORIZE=1" run stays quiet
 * everywhere else.
 */
bool trace_enabled(const char *channel) {
  if (channel && channel[0]) {
    if (emit_env_truthy(getenv("TRACE_EMIT")))
      return true;
    const char *flag = getenv(channel);
    if (emit_env_truthy(flag))
      return true;
    /* A channel given as "TRACE_X" is also gated by "TRACE_X=1" written
     * without the prefix split, e.g. DEVIRT=1 for TRACE_DEVIRT. */
    if (strncmp(channel, "TRACE_", 6) == 0)
      return emit_env_truthy(getenv(channel + 6));
    return false;
  }
  return emit_env_truthy(getenv("TRACE_EMIT"));
}

void trace_line(const char *tag, const char *fmt, ...) {
  if (!trace_enabled(NULL))
    return;
  char msg[1024];
  va_list args;
  va_start(args, fmt);
  vsnprintf(msg, sizeof(msg), fmt, args);
  va_end(args);
  fprintf(stderr, "[trace %s] %s\n", tag ? tag : "emit", msg);
}

native_profile_kind_t native_profile_kind_from_name(const char *profile_name) {
  if (!profile_name || !*profile_name)
    return NATIVE_PROFILE_DEFAULT;
  if (strcasecmp(profile_name, "default") == 0)
    return NATIVE_PROFILE_DEFAULT;
  if (strcasecmp(profile_name, "speed") == 0)
    return NATIVE_PROFILE_SPEED;
  if (strcasecmp(profile_name, "peak") == 0)
    return NATIVE_PROFILE_PEAK;
  if (strcasecmp(profile_name, "balanced") == 0)
    return NATIVE_PROFILE_BALANCED;
  if (strcasecmp(profile_name, "compile") == 0)
    return NATIVE_PROFILE_COMPILE;
  if (strcasecmp(profile_name, "none") == 0)
    return NATIVE_PROFILE_NONE;
  if (strcasecmp(profile_name, "size") == 0)
    return NATIVE_PROFILE_SIZE;
  return NATIVE_PROFILE_CUSTOM;
}
