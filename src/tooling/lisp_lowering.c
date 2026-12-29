#include "lisp_lowering.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Lexical variables visible at a point of the form, innermost first. */
typedef struct Scope {
  const struct Scope *outer;
  const char **names;
  size_t count, capacity;
} Scope;

typedef enum { VALUE, TEST } Use; /* TEST: only the truth of the value matters */

static void lower(AST **slot, const Scope *scope, Use use);
static AST *begin_from(AST *form, size_t start);

/// Helpers

static const char *head_symbol(const AST *form) {
  return form && form->type == AST_LIST && form->list.count > 0 &&
                 form->list.items[0] && form->list.items[0]->type == AST_SYMBOL
             ? form->list.items[0]->symbol
             : NULL;
}

static bool one_of(const char *name, const char *const *names) {
  for (; *names; names++)
    if (strcmp(name, *names) == 0)
      return true;
  return false;
}

static void scope_add(Scope *scope, const char *name) {
  if (!name)
    return;
  if (scope->count == scope->capacity) {
    size_t capacity = scope->capacity ? scope->capacity * 2 : 8;
    const char **names = realloc(scope->names, capacity * sizeof(*names));
    if (!names)
      return;
    scope->names = names;
    scope->capacity = capacity;
  }
  scope->names[scope->count++] = name;
}

static bool scope_has(const Scope *scope, const char *name) {
  for (; scope; scope = scope->outer)
    for (size_t i = 0; i < scope->count; i++)
      if (strcmp(scope->names[i], name) == 0)
        return true;
  return false;
}

/* A list at the position of ORIGIN, holding the NULL-terminated ITEMS. */
static AST *list_at(const AST *origin, AST *const *items) {
  AST *list = ast_new_list();
  list->line = origin->line;
  list->column = origin->column;
  list->end_column = origin->end_column;
  for (; *items; items++)
    ast_list_append(list, *items);
  return list;
}

#define LIST(origin, ...) list_at((origin), (AST *const[]){__VA_ARGS__, NULL})

static AST *symbol_at(const AST *origin, const char *name) {
  AST *symbol = ast_new_symbol(name);
  symbol->line = origin->line;
  symbol->column = origin->column;
  symbol->end_column = origin->end_column;
  return symbol;
}

/* Take item INDEX out of LIST, which no longer owns it. */
static AST *take(AST *list, size_t index) {
  AST *item = list->list.items[index];
  list->list.items[index] = NULL;
  return item;
}

static void free_shell(AST *list) {
  size_t kept = 0;
  for (size_t i = 0; i < list->list.count; i++)
    if (list->list.items[i])
      list->list.items[kept++] = list->list.items[i];
  list->list.count = kept;
  ast_free(list);
}

/* EXPRESSION as a boxed value whose static type is unknown. */
static AST *dynamic_value(AST *expression) {
  return LIST(expression, symbol_at(expression, "__lisp_value"), expression);
}

static bool yields_bool(const AST *expression) {
  static const char *const predicates[] = {
      "=",      "/=",    "<",    ">",       "<=",       ">=",      "eq?",
      "eqv?",   "equal?", "not", "null?",   "nil?",     "pair?",   "string=?",
      "symbol?", "string?", "number?", "procedure?", "zero?", NULL};
  const char *head = head_symbol(expression);
  return (head && one_of(head, predicates)) ||
         (expression->type == AST_SYMBOL &&
          (strcmp(expression->symbol, "True") == 0 ||
           strcmp(expression->symbol, "False") == 0));
}

/// Assignment to locals

static bool is_integer_literal(const AST *form) {
  return form->type == AST_NUMBER && form->number == (double)(long long)form->number &&
         !(form->literal_str && strpbrk(form->literal_str, ".eE") &&
           strncmp(form->literal_str, "0x", 2) != 0);
}

/* Is FORM surely an integer, given that NAME is one? */
static bool is_integer_step(const AST *form, const char *name) {
  if (is_integer_literal(form))
    return true;
  if (form->type == AST_SYMBOL)
    return strcmp(form->symbol, name) == 0;
  static const char *const operators[] = {"+", "-", "*", NULL};
  const char *head = head_symbol(form);
  if (!head)
    return false;
  if (strcmp(head, "string-length") == 0)
    return form->list.count == 2;
  /* A remainder cannot fail when the divisor is a positive literal. */
  if (strcmp(head, "%") == 0)
    return form->list.count == 3 && is_integer_step(form->list.items[1], name) &&
           is_integer_literal(form->list.items[2]) &&
           form->list.items[2]->number > 0;
  if (!one_of(head, operators))
    return false;
  for (size_t i = 1; i < form->list.count; i++)
    if (!is_integer_step(form->list.items[i], name))
      return false;
  return true;
}

/* How NAME is used in a body.  A variable both assigned and used inside a
 * closure lives in a cell, since closures copy what they capture. */
typedef struct Usage {
  bool assigned;
  bool all_integer; /* every assigned value is integer arithmetic on NAME */
  bool captured;
} Usage;

static bool lambda_binds(const AST *lambda, const char *name) {
  for (int i = 0; i < lambda->lambda.param_count; i++)
    if (lambda->lambda.params[i].name &&
        strcmp(lambda->lambda.params[i].name, name) == 0)
      return true;
  return false;
}

static void find_usage(const AST *form, const char *name, bool in_closure,
                       Usage *found) {
  if (!form)
    return;
  if (form->type == AST_SYMBOL) {
    found->captured |= in_closure && strcmp(form->symbol, name) == 0;
  } else if (form->type == AST_LIST) {
    const char *head = head_symbol(form);
    if (head && strcmp(head, "quote") == 0)
      return;
    if (head && strcmp(head, "set!") == 0 && form->list.count == 3 &&
        form->list.items[1]->type == AST_SYMBOL &&
        strcmp(form->list.items[1]->symbol, name) == 0) {
      found->assigned = true;
      if (!is_integer_step(form->list.items[2], name))
        found->all_integer = false;
    }
    for (size_t i = 0; i < form->list.count; i++) {
      const AST *item = form->list.items[i];
      if (i == 0 && item->type == AST_LAMBDA) {
        /* `let': its body runs in this procedure. */
        if (!lambda_binds(item, name))
          for (int k = 0; k < item->lambda.body_count; k++)
            find_usage(item->lambda.body_exprs[k], name, in_closure, found);
      } else {
        find_usage(item, name, in_closure, found);
      }
    }
  } else if (form->type == AST_LAMBDA) {
    if (!lambda_binds(form, name))
      for (int i = 0; i < form->lambda.body_count; i++)
        find_usage(form->lambda.body_exprs[i], name, true, found);
  } else if (form->type == AST_ARRAY) {
    for (size_t i = 0; i < form->array.element_count; i++)
      find_usage(form->array.elements[i], name, in_closure, found);
  }
}

static Usage usage_in_body(const AST *lambda, const char *name) {
  Usage found = {.all_integer = true};
  for (int i = 0; i < lambda->lambda.body_count; i++)
    find_usage(lambda->lambda.body_exprs[i], name, false, &found);
  return found;
}

static char *fresh_name(const char *purpose) {
  static unsigned serial;
  char name[48];
  snprintf(name, sizeof(name), "__%s_%u", purpose, serial++);
  return strdup(name);
}

/* (let ((NAME value)) body) */
static AST *let_at(AST *origin, char *name, AST *value, AST *body) {
  ASTParam *param = calloc(1, sizeof(*param));
  AST **forms = malloc(sizeof(*forms));
  if (!param || !forms)
    abort();
  param->name = name;
  forms[0] = body;
  AST *lambda =
      ast_new_lambda(param, 1, NULL, NULL, NULL, false, body, forms, 1);
  lambda->line = origin->line;
  lambda->column = origin->column;
  return LIST(origin, lambda, value);
}

static AST *cell_get(const AST *origin, const char *name) {
  return LIST(origin, symbol_at(origin, "__lisp_cell_get"),
              symbol_at(origin, name));
}

/* Make every reference to the variable NAME go through its cell. */
static void use_cell(AST **slot, const char *name) {
  AST *form = *slot;
  if (!form)
    return;
  if (form->type == AST_SYMBOL) {
    if (strcmp(form->symbol, name) == 0) {
      *slot = cell_get(form, name);
      ast_free(form);
    }
  } else if (form->type == AST_LAMBDA) {
    if (lambda_binds(form, name))
      return;
    for (int i = 0; i < form->lambda.body_count; i++)
      use_cell(&form->lambda.body_exprs[i], name);
    if (form->lambda.body_count > 0)
      form->lambda.body = form->lambda.body_exprs[form->lambda.body_count - 1];
  } else if (form->type == AST_ARRAY) {
    for (size_t i = 0; i < form->array.element_count; i++)
      use_cell(&form->array.elements[i], name);
  } else if (form->type == AST_LIST && form->list.count > 0) {
    const char *head = head_symbol(form);
    if (head && strcmp(head, "quote") == 0)
      return;
    if (head && strcmp(head, "set!") == 0 && form->list.count == 3 &&
        form->list.items[1]->type == AST_SYMBOL &&
        strcmp(form->list.items[1]->symbol, name) == 0) {
      use_cell(&form->list.items[2], name);
      ast_free(form->list.items[0]);
      form->list.items[0] = symbol_at(form, "__lisp_cell_set");
      return;
    }
    if (head && strcmp(head, name) == 0) {
      /* Calling the variable: a parenthesized head means grouping. */
      char *callee = fresh_name("callee");
      ast_free(form->list.items[0]);
      form->list.items[0] = symbol_at(form, callee);
      for (size_t i = 1; i < form->list.count; i++)
        use_cell(&form->list.items[i], name);
      *slot = let_at(form, callee, cell_get(form, name), form);
      return;
    }
    for (size_t i = head ? 1 : 0; i < form->list.count; i++)
      use_cell(&form->list.items[i], name);
  }
}

static void use_cell_in_body(AST *lambda, const char *name) {
  for (int i = 0; i < lambda->lambda.body_count; i++)
    use_cell(&lambda->lambda.body_exprs[i], name);
  if (lambda->lambda.body_count > 0)
    lambda->lambda.body =
        lambda->lambda.body_exprs[lambda->lambda.body_count - 1];
}

/// Bodies and binding forms

/* Names defined directly in a body, including those of a nested `begin'. */
static void scope_add_definitions(Scope *scope, AST *const *forms,
                                  size_t count) {
  for (size_t i = 0; i < count; i++) {
    const AST *form = forms[i];
    const char *head = head_symbol(form);
    if (!head)
      continue;
    if (strcmp(head, "begin") == 0) {
      scope_add_definitions(scope, form->list.items + 1, form->list.count - 1);
    } else if ((strcmp(head, "define") == 0 || strcmp(head, "def") == 0) &&
               form->list.count > 1) {
      const AST *name = form->list.items[1];
      if (name->type == AST_LIST && name->list.count > 0)
        name = name->list.items[0];
      if (name->type == AST_SYMBOL)
        scope_add(scope, name->symbol);
    }
  }
}

/* Forms that describe a procedure rather than run in it stay in front. */
static int body_prologue(const AST *lambda) {
  int index = 0;
  while (index < lambda->lambda.body_count - 1) {
    const AST *form = lambda->lambda.body_exprs[index];
    const char *head = head_symbol(form);
    if (form->type != AST_STRING && !(head && strcmp(head, "interactive") == 0))
      break;
    index++;
  }
  return index;
}

/* The initial value of a variable that is assigned later. */
static AST *assigned_variable(AST *lambda, const char *name, Usage usage,
                              AST *value) {
  if (!usage.captured)
    return usage.all_integer && is_integer_literal(value)
               ? value
               : dynamic_value(value);
  use_cell_in_body(lambda, name);
  return LIST(value, symbol_at(value, "__lisp_cell"), value);
}

/* Give the assigned parameters of a procedure storage of their own, by
 * wrapping its body in (let ((p (__lisp_value p))) ...). */
static void widen_assigned_parameters(AST *lambda) {
  ASTParam *params = NULL;
  AST **values = NULL;
  int count = 0;
  for (int i = 0; i < lambda->lambda.param_count; i++) {
    const ASTParam *param = &lambda->lambda.params[i];
    if (!param->name || param->type_name)
      continue;
    Usage usage = usage_in_body(lambda, param->name);
    if (!usage.assigned)
      continue;
    ASTParam *more_params = realloc(params, (count + 1) * sizeof(*params));
    if (more_params)
      params = more_params;
    AST **more_values = realloc(values, (count + 1) * sizeof(*values));
    if (more_values)
      values = more_values;
    if (!more_params || !more_values)
      break;
    params[count] = (ASTParam){.name = strdup(param->name)};
    values[count++] = assigned_variable(lambda, param->name, usage,
                                        symbol_at(lambda, param->name));
  }
  if (count > 0) {
    int kept = body_prologue(lambda);
    int moved = lambda->lambda.body_count - kept;
    AST **body = malloc((size_t)moved * sizeof(*body));
    if (body) {
      memcpy(body, lambda->lambda.body_exprs + kept,
             (size_t)moved * sizeof(*body));
      AST *inner = ast_new_lambda(params, count, NULL, NULL, NULL, false,
                                  body[moved - 1], body, moved);
      inner->line = lambda->line;
      inner->column = lambda->column;
      AST *call = LIST(lambda, inner);
      for (int i = 0; i < count; i++)
        ast_list_append(call, values[i]);
      lambda->lambda.body_exprs[kept] = call;
      lambda->lambda.body_count = kept + 1;
      lambda->lambda.body = call;
      free(values);
      return;
    }
  }
  free(params);
  free(values);
}

/* (A &optional B &rest C): the host passes everything after A as one list, and
 * the body starts by taking it apart. */
static void expand_lambda_list(AST *lambda) {
  int count = lambda->lambda.param_count, first = -1;
  ASTParam *params = lambda->lambda.params;
  for (int i = 0; i < count && first < 0; i++)
    if (params[i].name && (strcmp(params[i].name, "&optional") == 0 ||
                           strcmp(params[i].name, "&rest") == 0))
      first = i;
  if (first < 0)
    return;

  bool has_rest = count - first >= 2 && params[count - 1].name &&
                  params[count - 2].name &&
                  strcmp(params[count - 2].name, "&rest") == 0;
  int optionals_end = has_rest ? count - 2 : count;
  char *rest = has_rest ? strdup(params[count - 1].name) : fresh_name("rest");

  int kept = body_prologue(lambda);
  AST *forms = ast_new_list();
  for (int i = kept; i < lambda->lambda.body_count; i++)
    ast_list_append(forms, lambda->lambda.body_exprs[i]);
  AST *body = begin_from(forms, 0);
  free_shell(forms);
  for (int i = optionals_end - 1; i > first; i--) {
    body = let_at(lambda, strdup(rest),
                  LIST(lambda, symbol_at(lambda, "cdr"),
                       symbol_at(lambda, rest)),
                  body);
    body = let_at(lambda, strdup(params[i].name),
                  LIST(lambda, symbol_at(lambda, "car"),
                       symbol_at(lambda, rest)),
                  body);
  }
  for (int i = first; i < count; i++) {
    free(params[i].name);
    free(params[i].type_name);
    free(params[i].effect_name);
  }
  params[first] = (ASTParam){.name = rest, .is_rest = true};
  lambda->lambda.param_count = first + 1;
  lambda->lambda.body_exprs[kept] = body;
  lambda->lambda.body_count = kept + 1;
  lambda->lambda.body = body;
}

static void lower_lambda(AST *lambda, const Scope *outer) {
  expand_lambda_list(lambda);
  Scope scope = {.outer = outer};
  for (int i = 0; i < lambda->lambda.param_count; i++)
    scope_add(&scope, lambda->lambda.params[i].name);
  scope_add_definitions(&scope, lambda->lambda.body_exprs,
                        (size_t)lambda->lambda.body_count);
  for (int i = 0; i < lambda->lambda.body_count; i++)
    lower(&lambda->lambda.body_exprs[i], &scope, VALUE);
  if (lambda->lambda.body_count > 0)
    lambda->lambda.body = lambda->lambda.body_exprs[lambda->lambda.body_count - 1];
  free(scope.names);
}

/* ((lambda (x ...) body) init ...), the expansion of `let'. */
static void lower_let(AST *form, const Scope *scope) {
  AST *lambda = form->list.items[0];
  lower_lambda(lambda, scope);
  for (size_t i = 1; i < form->list.count; i++) {
    lower(&form->list.items[i], scope, VALUE);
    int index = (int)i - 1;
    if (index >= lambda->lambda.param_count)
      continue;
    const ASTParam *param = &lambda->lambda.params[index];
    if (!param->name || param->type_name)
      continue;
    Usage usage = usage_in_body(lambda, param->name);
    if (usage.assigned)
      form->list.items[i] = assigned_variable(lambda, param->name, usage,
                                              form->list.items[i]);
  }
}

/// Control structures

/* (lambda (NAMES...) FORMS...) with the forms from START on of FORM. */
static AST *lambda_from(AST *form, size_t start, const char *const *names) {
  int params = 0;
  while (names && names[params])
    params++;
  ASTParam *param = calloc((size_t)params + 1, sizeof(*param));
  size_t count = form->list.count > start ? form->list.count - start : 0;
  AST **body = malloc((count + 1) * sizeof(*body));
  if (!param || !body)
    abort();
  for (int i = 0; i < params; i++)
    param[i].name = strdup(names[i]);
  for (size_t i = 0; i < count; i++)
    body[i] = take(form, start + i);
  if (count == 0)
    body[count++] = symbol_at(form, "nil");
  AST *lambda = ast_new_lambda(param, params, NULL, NULL, NULL, false,
                               body[count - 1], body, (int)count);
  lambda->line = form->line;
  lambda->column = form->column;
  return lambda;
}

/* (begin FORMS...) with the forms from START on of FORM. */
static AST *begin_from(AST *form, size_t start) {
  AST *begin = LIST(form, symbol_at(form, "begin"));
  for (size_t i = start; i < form->list.count; i++)
    ast_list_append(begin, take(form, i));
  if (begin->list.count == 1)
    ast_list_append(begin, symbol_at(form, "nil"));
  return begin;
}

static AST *number_at(const AST *origin, long long value) {
  AST *number = ast_new_number((double)value, NULL);
  number->line = origin->line;
  number->column = origin->column;
  return number;
}

/* (condition-case VAR BODY (CONDITION FORMS...)...) ->
 * (condition-case-call (lambda () BODY) '(CONDITION ...)
 *   (lambda (clause VAR) (if (= clause 0) (begin FORMS...) ...))) */
static AST *condition_case(AST *form) {
  size_t count = form->list.count;
  char *clause = fresh_name("clause");
  char *unused = fresh_name("error");
  const char *variable = form->list.items[1]->type == AST_SYMBOL &&
                                 strcmp(form->list.items[1]->symbol, "nil") != 0
                             ? form->list.items[1]->symbol
                             : unused;
  AST *conditions = ast_new_list();
  AST *choose = symbol_at(form, "nil");
  for (size_t i = count; i-- > 3;) {
    AST *handler = form->list.items[i];
    AST *is_clause =
        LIST(handler, symbol_at(handler, "="), symbol_at(handler, clause),
             number_at(handler, (long long)i - 3));
    choose = LIST(handler, symbol_at(handler, "if"), is_clause,
                  begin_from(handler, 1), choose);
  }
  for (size_t i = 3; i < count; i++)
    ast_list_append(conditions, take(form->list.items[i], 0));
  AST *handlers = LIST(form, choose);
  AST *handler =
      lambda_from(handlers, 0, (const char *const[]){clause, variable, NULL});
  free_shell(handlers);
  AST *protected = LIST(form, take(form, 2));
  AST *body = lambda_from(protected, 0, NULL);
  free_shell(protected);
  AST *result = LIST(form, symbol_at(form, "condition-case-call"), body,
                     LIST(form, symbol_at(form, "quote"), conditions), handler);
  free(clause);
  free(unused);
  for (size_t i = 3; i < count; i++)
    free_shell(take(form, i));
  free_shell(form);
  return result;
}

static bool is_handler_list(const AST *form) {
  for (size_t i = 3; i < form->list.count; i++)
    if (form->list.items[i]->type != AST_LIST ||
        form->list.items[i]->list.count == 0)
      return false;
  return true;
}

/* (dolist (VAR LIST RESULT) BODY...) and (dotimes (VAR COUNT RESULT) ...) */
static AST *counted_loop(AST *form, bool over_list) {
  AST *spec = form->list.items[1];
  const char *name = spec->list.items[0]->symbol;
  AST *result = spec->list.count > 2 ? take(spec, 2) : symbol_at(form, "nil");
  AST *over = take(spec, 1);
  AST *loop;
  if (over_list) {
    AST *each = lambda_from(form, 2, (const char *const[]){name, NULL});
    loop = LIST(form, symbol_at(form, "begin"),
                LIST(form, symbol_at(form, "for-each"), each, over), result);
  } else {
    char *limit = fresh_name("limit");
    AST *next = LIST(form, symbol_at(form, "set!"), symbol_at(form, name),
                     LIST(form, symbol_at(form, "+"), symbol_at(form, name),
                          number_at(form, 1)));
    loop = LIST(form, symbol_at(form, "while"),
                LIST(form, symbol_at(form, "<"), symbol_at(form, name),
                     symbol_at(form, limit)),
                begin_from(form, 2), next);
    loop = LIST(form, symbol_at(form, "begin"), loop, result);
    loop = let_at(form, strdup(name), number_at(form, 0), loop);
    loop = let_at(form, limit, over, loop);
  }
  free_shell(form);
  return loop;
}

static bool is_loop_spec(const AST *spec) {
  return spec->type == AST_LIST && spec->list.count >= 2 &&
         spec->list.count <= 3 && spec->list.items[0]->type == AST_SYMBOL;
}

/* The equivalent of a control structure of Lisp in terms of procedures, which
 * is still to be lowered, or NULL if FORM is something else. */
static AST *expand_control_structure(AST *form, const char *head) {
  size_t count = form->list.count;
  AST *result = NULL;
  if (strcmp(head, "condition-case") == 0) {
    return count >= 3 && is_handler_list(form) ? condition_case(form) : NULL;
  } else if (strcmp(head, "dolist") == 0 || strcmp(head, "dotimes") == 0) {
    return count >= 2 && is_loop_spec(form->list.items[1])
               ? counted_loop(form, strcmp(head, "dolist") == 0)
               : NULL;
  } else if (strcmp(head, "progn") == 0) {
    result = begin_from(form, 1);
  } else if (strcmp(head, "prog1") == 0 && count >= 2) {
    char *first = fresh_name("first");
    AST *value = take(form, 1);
    AST *body = begin_from(form, 2);
    ast_list_append(body, symbol_at(form, first));
    result = let_at(form, first, dynamic_value(value), body);
  } else if (strcmp(head, "ignore-errors") == 0) {
    AST *handler = LIST(form, symbol_at(form, "error"), symbol_at(form, "nil"));
    result = condition_case(LIST(form, symbol_at(form, "condition-case"),
                                 symbol_at(form, "nil"), begin_from(form, 1),
                                 handler));
  } else if (strcmp(head, "unwind-protect") == 0 && count >= 2) {
    AST *protected = LIST(form, take(form, 1));
    AST *body = lambda_from(protected, 0, NULL);
    free_shell(protected);
    result = LIST(form, symbol_at(form, "unwind-protect-call"), body,
                  lambda_from(form, 2, NULL));
  } else if (strcmp(head, "catch") == 0 && count >= 2 &&
             head_symbol(form->list.items[1]) &&
             strcmp(head_symbol(form->list.items[1]), "quote") == 0) {
    /* (catch 'TAG FORM...); another TAG means (catch KEY THUNK HANDLER) */
    AST *tag = take(form, 1);
    result = LIST(form, symbol_at(form, "catch-call"), tag,
                  lambda_from(form, 2, NULL));
  } else if (strcmp(head, "with-current-buffer") == 0 && count >= 2) {
    AST *buffer = take(form, 1);
    result = LIST(form, symbol_at(form, "with-current-buffer-call"), buffer,
                  lambda_from(form, 2, NULL));
  } else if (strcmp(head, "save-current-buffer") == 0) {
    result = LIST(form, symbol_at(form, "with-current-buffer-call"),
                  symbol_at(form, "nil"), lambda_from(form, 1, NULL));
  } else if (strcmp(head, "function") == 0 && count == 2) {
    result = take(form, 1);
  } else if (strcmp(head, "save-match-data") == 0) {
    result = LIST(form, symbol_at(form, "save-match-data-call"),
                  lambda_from(form, 1, NULL));
  } else if (strcmp(head, "save-restriction") == 0) {
    result = LIST(form, symbol_at(form, "save-restriction-call"),
                  lambda_from(form, 1, NULL));
  } else if (strcmp(head, "save-window-excursion") == 0) {
    result = LIST(form, symbol_at(form, "save-window-excursion-call"),
                  lambda_from(form, 1, NULL));
  } else if (strcmp(head, "with-temp-buffer") == 0) {
    result = LIST(form, symbol_at(form, "with-temp-buffer-call"),
                  lambda_from(form, 1, NULL));
  } else if (strcmp(head, "save-excursion") == 0) {
    result = LIST(form, symbol_at(form, "save-excursion-call"),
                  lambda_from(form, 1, NULL));
  } else {
    return NULL;
  }
  free_shell(form);
  return result;
}

/// Conditionals

/* (if c a) -> (if c a nil); (if c a b ...) -> (if c a (begin b ...)) */
static AST *lower_if(AST *form, const Scope *scope) {
  if (form->list.count < 3)
    return form;
  bool subtype_test = form->list.count >= 5 &&
                      form->list.items[2]->type == AST_SYMBOL &&
                      strcmp(form->list.items[2]->symbol, "<:") == 0;
  if (subtype_test) {
    for (size_t i = 4; i < form->list.count; i++)
      lower(&form->list.items[i], scope, VALUE);
    return form;
  }
  if (form->list.count == 3) {
    ast_list_append(form, symbol_at(form, "nil"));
  } else if (form->list.count > 4) {
    AST *rest = LIST(form->list.items[3], symbol_at(form, "begin"));
    for (size_t i = 3; i < form->list.count; i++)
      ast_list_append(rest, form->list.items[i]);
    form->list.items[3] = rest;
    form->list.count = 4;
  }
  lower(&form->list.items[1], scope, TEST);
  lower(&form->list.items[2], scope, VALUE);
  lower(&form->list.items[3], scope, VALUE);
  return form;
}

/* (and a b c) -> (if (and a b) c nil) */
static AST *lower_and(AST *form) {
  size_t count = form->list.count;
  if (count < 2)
    return symbol_at(form, "True");
  AST *last = take(form, count - 1);
  form->list.count = count - 1;
  if (count == 2) {
    free_shell(form);
    return last;
  }
  AST *test = form;
  if (count == 3) {
    test = take(form, 1);
    free_shell(form);
  }
  return LIST(last, symbol_at(last, "if"), test, last, symbol_at(last, "nil"));
}

/* (or a b) -> (let ((v a)) (if v v b)), evaluated once and right to left */
static AST *lower_or(AST *form) {
  size_t count = form->list.count;
  if (count < 2)
    return symbol_at(form, "nil");
  AST *result = take(form, count - 1);
  for (size_t i = count - 1; i-- > 1;) {
    AST *operand = take(form, i);
    if (yields_bool(operand)) {
      result = LIST(operand, symbol_at(operand, "if"), operand,
                    symbol_at(operand, "True"), result);
      continue;
    }
    char *name = fresh_name("or");
    AST *choose = LIST(operand, symbol_at(operand, "if"),
                       symbol_at(operand, name), symbol_at(operand, name),
                       result);
    result = let_at(operand, name, dynamic_value(operand), choose);
  }
  free_shell(form);
  return result;
}

/// Dispatch

static void lower_unquoted(AST *form, const Scope *scope) {
  if (!form || form->type != AST_LIST)
    return;
  const char *head = head_symbol(form);
  bool unquote = head && (strcmp(head, "unquote") == 0 ||
                          strcmp(head, "unquote-splicing") == 0);
  for (size_t i = 0; i < form->list.count; i++) {
    if (unquote && i > 0)
      lower(&form->list.items[i], scope, VALUE);
    else
      lower_unquoted(form->list.items[i], scope);
  }
}

/* (append a b c) -> (__rt_concat a (__rt_concat b c)).  The class method that
 * `append' names outside the dialect needs argument types to choose an
 * instance, and Lisp variables have none. */
static AST *lower_append(AST *form) {
  size_t count = form->list.count;
  if (count < 2)
    return symbol_at(form, "nil");
  AST *result = take(form, count - 1);
  for (size_t i = count - 1; i-- > 1;)
    result = LIST(result, symbol_at(form, "__rt_concat"), take(form, i),
                  result);
  free_shell(form);
  return result;
}

static bool is_dotted(const AST *list) {
  size_t count = list->list.count;
  return count >= 3 && list->list.items[count - 2]->type == AST_SYMBOL &&
         strcmp(list->list.items[count - 2]->symbol, ".") == 0;
}

static bool contains_dotted(const AST *datum) {
  if (datum->type != AST_LIST)
    return false;
  if (is_dotted(datum))
    return true;
  for (size_t i = 0; i < datum->list.count; i++)
    if (contains_dotted(datum->list.items[i]))
      return true;
  return false;
}

/* An expression for DATUM, whose dotted lists end in a pair: '(a b . c) is
 * (cons 'a (cons 'b 'c)). */
static AST *quoted_datum(AST *datum) {
  if (datum->type != AST_LIST && datum->type != AST_SYMBOL &&
      datum->type != AST_LAMBDA)
    return datum;
  if (!contains_dotted(datum))
    return LIST(datum, symbol_at(datum, "quote"), datum);
  size_t count = datum->list.count;
  bool dotted = is_dotted(datum);
  AST *result = dotted ? quoted_datum(take(datum, count - 1))
                       : symbol_at(datum, "nil");
  for (size_t i = dotted ? count - 2 : count; i-- > 0;)
    result = LIST(datum, symbol_at(datum, "cons"),
                  quoted_datum(take(datum, i)), result);
  free_shell(datum);
  return result;
}

static AST *builtin_function(const AST *origin, const char *name);

/* Express what the compiler has no operation for: (1+ X), (1- X), (null X), and
 * arithmetic on fewer than two numbers, which it takes as a partial
 * application. */
static void simplify_builtin_call(AST *form, const char *head) {
  static const char *const arithmetic[] = {"+", "-", "*", "/", NULL};
  size_t count = form->list.count;
  AST *function = NULL;
  if (strcmp(head, "null") == 0 && count == 2) {
    function = symbol_at(form, "not");
  } else if (strcmp(head, "buffer-file-name") == 0) {
    /* The variable of this name is not the function. */
    function = builtin_function(form, head);
  } else if ((strcmp(head, "1+") == 0 || strcmp(head, "1-") == 0) &&
             count == 2) {
    char operator[2] = {head[1], '\0'};
    function = symbol_at(form, operator);
    ast_list_append(form, number_at(form, 1));
  } else if (strcmp(head, "%") == 0 && count == 3 &&
             !(is_integer_literal(form->list.items[2]) &&
               form->list.items[2]->number != 0)) {
    function = builtin_function(form, head); // The divisor may be zero
  } else if ((one_of(head, arithmetic) && count < 3) ||
             strcmp(head, "mod") == 0 || // Monad's is a remainder
             strcmp(head, "assoc") == 0 || // that is for its maps
             (strcmp(head, "filter") == 0 && count == 3) || // and types
             (strcmp(head, "reverse") == 0 && count == 2) || // keeps no objects
             strcmp(head, "concat") == 0) { // and that joins just two
    function = builtin_function(form, head);
  }
  if (function) {
    ast_free(form->list.items[0]);
    form->list.items[0] = function;
  }
}

static AST *lower_call(AST *form, const Scope *scope, Use use) {
  /* Syntax and declarations: their contents are not evaluated here. */
  static const char *const opaque[] = {
      "quote",  "syntax-quote",  "define-syntax", "module",   "import",
      "type",   "data",          "class",         "instance", "layout",
      "tests",  "include",       "syntax",        "infix",    "infixl",
      "infixr", "law",           NULL};
  const char *head = head_symbol(form);
  size_t count = form->list.count;
  if (head && !scope_has(scope, head)) {
    /* A keyword evaluates to itself, and so does nil. */
    if (strcmp(head, "quote") == 0 && count == 2 &&
        (form->list.items[1]->type == AST_KEYWORD ||
         (form->list.items[1]->type == AST_SYMBOL &&
          strcmp(form->list.items[1]->symbol, "nil") == 0))) {
      AST *constant = take(form, 1);
      free_shell(form);
      return constant;
    }
    if (strcmp(head, "quote") == 0 && count == 2 &&
        contains_dotted(form->list.items[1])) {
      AST *datum = take(form, 1);
      free_shell(form);
      return quoted_datum(datum);
    }
    /* The host reads this from the source and records it with the command. */
    if (strcmp(head, "interactive") == 0) {
      AST *nothing = symbol_at(form, "nil");
      ast_free(form);
      return nothing;
    }
    if (one_of(head, opaque))
      return form;
    if (strcmp(head, "quasiquote") == 0) {
      for (size_t i = 1; i < count; i++)
        lower_unquoted(form->list.items[i], scope);
      return form;
    }
    simplify_builtin_call(form, head);
    head = head_symbol(form);
    AST *expanded = expand_control_structure(form, head);
    if (expanded) {
      lower(&expanded, scope, use);
      return expanded;
    }
    if (strcmp(head, "if") == 0)
      return lower_if(form, scope);
    bool is_and = strcmp(head, "and") == 0;
    if (is_and || strcmp(head, "or") == 0) {
      for (size_t i = 1; i < count; i++)
        lower(&form->list.items[i], scope,
              use == TEST || (is_and && i + 1 < count) ? TEST : VALUE);
      if (use == TEST && count > 2)
        return form;
      return is_and ? lower_and(form) : lower_or(form);
    }
    if (strcmp(head, "not") == 0 && count == 2) {
      AST *operand = take(form, 1);
      free_shell(form);
      lower(&operand, scope, TEST);
      return LIST(operand, symbol_at(operand, "if"), operand,
                  symbol_at(operand, "False"), symbol_at(operand, "True"));
    }
    if (strcmp(head, "when") == 0 || strcmp(head, "unless") == 0 ||
        strcmp(head, "while") == 0) {
      Scope body = {.outer = scope};
      if (count > 2)
        scope_add_definitions(&body, form->list.items + 2, count - 2);
      for (size_t i = 1; i < count; i++)
        lower(&form->list.items[i], i == 1 ? scope : &body,
              i == 1 ? TEST : VALUE);
      free(body.names);
      return form;
    }
    if (strcmp(head, "setq-impl") == 0 && count == 3) {
      const AST *target = form->list.items[1];
      const char *quoted = head_symbol(target);
      if (quoted && strcmp(quoted, "quote") == 0 && target->list.count == 2 &&
          target->list.items[1]->type == AST_SYMBOL &&
          scope_has(scope, target->list.items[1]->symbol)) {
        AST *name = symbol_at(target, target->list.items[1]->symbol);
        AST *value = take(form, 2);
        free_shell(form);
        lower(&value, scope, VALUE);
        return LIST(name, symbol_at(name, "set!"), name, value);
      }
    }
  }
  if (form->list.items[0]->type == AST_LAMBDA) {
    lower_let(form, scope);
    return form;
  }
  /* (error FORMAT ARGUMENT...): the host makes the message. */
  if (head && strcmp(head, "error") == 0 && !scope_has(scope, head) &&
      (count > 2 || (count == 2 && (form->list.items[1]->type != AST_STRING ||
                                    strchr(form->list.items[1]->string, '%'))))) {
    AST *message = form;
    ast_free(message->list.items[0]);
    message->list.items[0] = symbol_at(message, "format-message");
    for (size_t i = 1; i < count; i++)
      lower(&message->list.items[i], scope, VALUE);
    return LIST(message, symbol_at(message, "error"), message);
  }
  /* `set' outside the dialect makes a collection. */
  if (head && strcmp(head, "set") == 0 && !scope_has(scope, head)) {
    ast_free(form->list.items[0]);
    form->list.items[0] = symbol_at(form, "builtin-set");
    head = head_symbol(form);
  }
  /* What a call names or a definition sets is not a value. */
  bool names = head && count > 1 &&
               form->list.items[1]->type == AST_SYMBOL &&
               (strcmp(head, "define") == 0 || strcmp(head, "def") == 0 ||
                strcmp(head, "set!") == 0);
  for (size_t i = names ? 2 : head ? 1 : 0; i < count; i++)
    lower(&form->list.items[i], scope, VALUE);
  if (head && strcmp(head, "append") == 0 &&
      !scope_has(scope, head))
    return lower_append(form);
  /* `apply' outside the dialect passes its second argument as it is.  Lisp's
   * spreads the last one, which the host's `apply-spread' does. */
  if (head && strcmp(head, "apply") == 0 && !scope_has(scope, head)) {
    AST *function = symbol_at(form, "apply-spread");
    ast_free(form->list.items[0]);
    form->list.items[0] = function;
  }
  return form;
}

static const char *const builtin_functions[] = {
    "car", "cdr", "cons", "list",   "not",   "append", "equal", "equal?",
    "+",   "-",   "*",    "/",      "%",     "=",      "/=",    "!=",
    "<",   "<=",  ">",    ">=",     "set",   "null",   "1+",    "1-",
    NULL};

static AST *builtin_function(const AST *origin, const char *name) {
  char builtin[32];
  snprintf(builtin, sizeof(builtin), "builtin-%s", name);
  return symbol_at(origin, builtin);
}

static void lower(AST **slot, const Scope *scope, Use use) {
  AST *form = *slot;
  if (!form)
    return;
  switch (form->type) {
  case AST_LIST:
    if (form->list.count > 0 && form->list.items[0])
      *slot = lower_call(form, scope, use);
    break;
  case AST_LAMBDA:
    lower_lambda(form, scope);
    widen_assigned_parameters(form);
    break;
  case AST_ARRAY:
    for (size_t i = 0; i < form->array.element_count; i++)
      lower(&form->array.elements[i], scope, VALUE);
    break;
  case AST_SYMBOL:
    /* The compiler expands calls to these and has no function for them, but
     * the host defines one. */
    if (one_of(form->symbol, builtin_functions) &&
        !scope_has(scope, form->symbol)) {
      *slot = builtin_function(form, form->symbol);
      ast_free(form);
    }
    break;
  default:
    break;
  }
}

const char *lisp_defined_name(const AST *form) {
  const char *head = head_symbol(form);
  if (!head || form->list.count < 2 ||
      (strcmp(head, "define") != 0 && strcmp(head, "def") != 0))
    return NULL;
  const AST *name = form->list.items[1];
  if (name->type == AST_LIST && name->list.count > 0)
    name = name->list.items[0];
  return name->type == AST_SYMBOL ? name->symbol : NULL;
}

/* A variable may come to hold any value, whatever its first one is. */
static void widen_defined_variable(AST *form) {
  const char *head = head_symbol(form);
  if (!head || (strcmp(head, "define") != 0 && strcmp(head, "def") != 0) ||
      form->list.count < 3 ||
      /* The reader marks what follows a docstring */
      (form->list.count > 3 && form->list.items[3]->type != AST_STRING) ||
      form->list.items[1]->type != AST_SYMBOL)
    return;
  AST *value = form->list.items[2];
  const char *operation = head_symbol(value);
  if (value->type != AST_LAMBDA && value->type != AST_SYMBOL &&
      !(operation && strcmp(operation, "quote") == 0))
    form->list.items[2] = dynamic_value(value);
}

void lisp_lower_form(AST **form) {
  lower(form, NULL, VALUE);
  widen_defined_variable(*form);
}
