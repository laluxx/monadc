#ifndef MONAD_LISP_LOWERING_H
#define MONAD_LISP_LOWERING_H

#include "../reader.h"

/* Rewrite one parsed top-level form so that core Monad gives it the meaning it
 * has in Lisp.  Used for sources evaluated by an embedding host; compiled
 * modules keep Monad's own rules.
 *
 *   (and a b) (or a b)   return the deciding operand, not a Bool
 *   (if c a)             returns nil when C is false
 *   (if c a b1 b2 ...)   evaluates every else form
 *   (not x)              is true of nil and False only
 *   (setq x v)           assigns the lexical variable X when one is in scope
 *   (set! x v)           may store a value of another type in a local X */
void lisp_lower_form(AST **form);

/* The name a top-level definition defines, or NULL. */
const char *lisp_defined_name(const AST *form);

#endif
