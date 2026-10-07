#include "reader.h"
#include "reader_syntax.h"
#include "features.h"
#include "pmatch.h"
#include "types.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <stdint.h>
#include <ctype.h>

#define DA_PUSH(array, count, capacity, item) do {                 \
    if ((count) >= (capacity)) {                                   \
        int _new_capacity = (capacity) == 0 ? 8 : (capacity) * 2;   \
        void *_grown = realloc((array),                            \
            sizeof(*(array)) * (size_t)_new_capacity);              \
        if (!_grown)                                                \
            READER_ERROR(1, 1, "out of memory while growing parser list"); \
        (array) = _grown;                                           \
        (capacity) = _new_capacity;                                \
    }                                                              \
    (array)[(count)++] = (item);                                   \
} while(0)

MONAD_THREAD_LOCAL jmp_buf  g_reader_escape;
MONAD_THREAD_LOCAL bool     g_reader_escape_set = false;
MONAD_THREAD_LOCAL char     g_reader_error_msg[4096];

MONAD_THREAD_LOCAL int g_quote_depth       = 0;
MONAD_THREAD_LOCAL int g_srcmap_line_bias  = 0;
MONAD_THREAD_LOCAL int g_srcmap_col_bias   = 0;
MONAD_THREAD_LOCAL int g_srcmap_abs_line   = 0;
MONAD_THREAD_LOCAL int g_scope_depth       = 0;

MONAD_THREAD_LOCAL int (*g_param_kind_is_func)(const char *func_name, int arg_index) = NULL;
MONAD_THREAD_LOCAL int (*g_is_known_function)(const char *name) = NULL;

/* Pending defines emitted by layout where blocks */
static MONAD_THREAD_LOCAL AST **g_pending_defines      = NULL;
static MONAD_THREAD_LOCAL int   g_pending_define_count = 0;

/// Layout Registry for Pattern Matching

typedef struct {
    char *name;
    char **fields;
    int field_count;
} LayoutRegistryEntry;

static MONAD_THREAD_LOCAL LayoutRegistryEntry *g_layouts = NULL;
static MONAD_THREAD_LOCAL int g_layout_count = 0;
static MONAD_THREAD_LOCAL int g_layout_cap = 0;

void register_layout_fields(const char *name, ASTLayoutField *fields, int count) {
    if (g_layout_count >= g_layout_cap) {
        g_layout_cap = g_layout_cap == 0 ? 8 : g_layout_cap * 2;
        g_layouts = realloc(g_layouts, sizeof(LayoutRegistryEntry) * g_layout_cap);
    }
    g_layouts[g_layout_count].name = strdup(name);
    g_layouts[g_layout_count].fields = malloc(sizeof(char*) * count);
    for (int i = 0; i < count; i++) {
        g_layouts[g_layout_count].fields[i] = strdup(fields[i].name);
    }
    g_layouts[g_layout_count].field_count = count;
    g_layout_count++;
}

const char *layout_get_field_name(const char *layout_name, int index) {
    if (!layout_name) return NULL;
    for (int i = 0; i < g_layout_count; i++) {
        if (strcmp(g_layouts[i].name, layout_name) == 0) {
            if (index >= 0 && index < g_layouts[i].field_count)
                return g_layouts[i].fields[index];
            return NULL;
        }
    }
    return NULL;
}

bool layout_registry_has_field(
    const char *layout_name, const char *field_name) {
    if (!layout_name || !field_name) return false;
    for (int i = 0; i < g_layout_count; i++) {
        if (strcmp(g_layouts[i].name, layout_name) != 0) continue;
        for (int j = 0; j < g_layouts[i].field_count; j++)
            if (strcmp(g_layouts[i].fields[j], field_name) == 0) return true;
    }
    return false;
}

typedef struct {
    char *layout_name;
    char *field_name;
    char *docstring;
} LayoutFieldDocEntry;

static MONAD_THREAD_LOCAL LayoutFieldDocEntry *g_layout_field_docs = NULL;
static MONAD_THREAD_LOCAL int g_layout_field_doc_count = 0;
static MONAD_THREAD_LOCAL int g_layout_field_doc_cap = 0;

struct ReaderPersistentState {
    LayoutRegistryEntry *layouts;
    int layout_count;
    int layout_cap;
    LayoutFieldDocEntry *docs;
    int doc_count;
    int doc_cap;
};

static MONAD_THREAD_LOCAL ReaderPersistentState *g_bound_reader_state;
static MONAD_THREAD_LOCAL ReaderPersistentState g_saved_reader_state;

ReaderPersistentState *reader_persistent_state_create(void) {
    return calloc(1, sizeof(ReaderPersistentState));
}

static void reader_persistent_state_clear(ReaderPersistentState *state) {
    for (int i = 0; i < state->layout_count; i++) {
        free(state->layouts[i].name);
        for (int j = 0; j < state->layouts[i].field_count; j++)
            free(state->layouts[i].fields[j]);
        free(state->layouts[i].fields);
    }
    free(state->layouts);
    for (int i = 0; i < state->doc_count; i++) {
        free(state->docs[i].layout_name);
        free(state->docs[i].field_name);
        free(state->docs[i].docstring);
    }
    free(state->docs);
    memset(state, 0, sizeof(*state));
}

void reader_persistent_state_destroy(ReaderPersistentState *state) {
    if (!state || state == g_bound_reader_state) return;
    reader_persistent_state_clear(state);
    free(state);
}

bool reader_persistent_state_enter(ReaderPersistentState *state) {
    if (!state || g_bound_reader_state) return false;
    g_saved_reader_state = (ReaderPersistentState){
        g_layouts, g_layout_count, g_layout_cap,
        g_layout_field_docs, g_layout_field_doc_count, g_layout_field_doc_cap};
    g_layouts = state->layouts; g_layout_count = state->layout_count;
    g_layout_cap = state->layout_cap; g_layout_field_docs = state->docs;
    g_layout_field_doc_count = state->doc_count;
    g_layout_field_doc_cap = state->doc_cap;
    memset(state, 0, sizeof(*state));
    g_bound_reader_state = state;
    return true;
}

void reader_persistent_state_leave(ReaderPersistentState *state) {
    if (!state || g_bound_reader_state != state) return;
    *state = (ReaderPersistentState){
        g_layouts, g_layout_count, g_layout_cap,
        g_layout_field_docs, g_layout_field_doc_count, g_layout_field_doc_cap};
    g_layouts = g_saved_reader_state.layouts;
    g_layout_count = g_saved_reader_state.layout_count;
    g_layout_cap = g_saved_reader_state.layout_cap;
    g_layout_field_docs = g_saved_reader_state.docs;
    g_layout_field_doc_count = g_saved_reader_state.doc_count;
    g_layout_field_doc_cap = g_saved_reader_state.doc_cap;
    memset(&g_saved_reader_state, 0, sizeof(g_saved_reader_state));
    g_bound_reader_state = NULL;
}

static void register_layout_field_docstring(const char *layout_name,
                                            const char *field_name,
                                            const char *docstring) {
    if (!layout_name || !field_name || !docstring || !docstring[0])
        return;

    for (int i = 0; i < g_layout_field_doc_count; i++) {
        if (strcmp(g_layout_field_docs[i].layout_name, layout_name) == 0 &&
            strcmp(g_layout_field_docs[i].field_name, field_name) == 0) {
            free(g_layout_field_docs[i].docstring);
            g_layout_field_docs[i].docstring = strdup(docstring);
            return;
        }
    }

    if (g_layout_field_doc_count >= g_layout_field_doc_cap) {
        g_layout_field_doc_cap =
            g_layout_field_doc_cap == 0 ? 8 : g_layout_field_doc_cap * 2;
        g_layout_field_docs = realloc(g_layout_field_docs,
                                      sizeof(LayoutFieldDocEntry) *
                                      g_layout_field_doc_cap);
    }

    g_layout_field_docs[g_layout_field_doc_count].layout_name =
        strdup(layout_name);
    g_layout_field_docs[g_layout_field_doc_count].field_name =
        strdup(field_name);
    g_layout_field_docs[g_layout_field_doc_count].docstring =
        strdup(docstring);
    g_layout_field_doc_count++;
}

const char *layout_get_field_docstring(const char *layout_name,
                                       const char *field_name) {
    if (!layout_name || !field_name)
        return NULL;

    for (int i = 0; i < g_layout_field_doc_count; i++) {
        if (strcmp(g_layout_field_docs[i].layout_name, layout_name) == 0 &&
            strcmp(g_layout_field_docs[i].field_name, field_name) == 0)
            return g_layout_field_docs[i].docstring;
    }

    return NULL;
}

/// Local function tracking for the parser

typedef struct {
    char *name;
    int arity;
} LocalFuncEntry;

static MONAD_THREAD_LOCAL LocalFuncEntry *g_local_funcs = NULL;
static MONAD_THREAD_LOCAL int g_local_func_count = 0;
static MONAD_THREAD_LOCAL int g_local_func_cap = 0;

static void register_local_func_arity(const char *name, int arity) {
    if (!name) return;
    for (int i = 0; i < g_local_func_count; i++) {
        if (strcmp(g_local_funcs[i].name, name) == 0) {
            if (arity > g_local_funcs[i].arity)
                g_local_funcs[i].arity = arity;
            return;
        }
    }
    if (g_local_func_count >= g_local_func_cap) {
        int capacity = g_local_func_cap == 0 ? 8 : g_local_func_cap * 2;
        LocalFuncEntry *grown = realloc(
            g_local_funcs, sizeof(LocalFuncEntry) * (size_t)capacity);
        if (!grown)
            READER_ERROR(1, 1, "out of memory while tracking local functions");
        g_local_funcs = grown;
        g_local_func_cap = capacity;
    }
    g_local_funcs[g_local_func_count].name = malloc(strlen(name) + 1);
    if (!g_local_funcs[g_local_func_count].name)
        READER_ERROR(1, 1, "out of memory while tracking local functions");
    strcpy(g_local_funcs[g_local_func_count].name, name);
    g_local_funcs[g_local_func_count].arity = arity;
    g_local_func_count++;
}

static bool is_local_callable(const char *name) {
    if (!name) return false;
    for (int i = 0; i < g_local_func_count; i++) {
        if (strcmp(g_local_funcs[i].name, name) == 0)
            return g_local_funcs[i].arity > 0;
    }
    return false;
}

static bool reader_is_known_callable_name(const char *name) {
    if (!name)
        return false;
    if (g_is_known_function && g_is_known_function(name))
        return true;
    return is_local_callable(name);
}

/// Multiline -| comments |-

MONAD_THREAD_LOCAL CommentSpan *g_comment_spans = NULL;
MONAD_THREAD_LOCAL int g_comment_count = 0;
MONAD_THREAD_LOCAL int g_comment_cap   = 0;

MONAD_THREAD_LOCAL DrawerSpan *g_drawer_spans = NULL;
MONAD_THREAD_LOCAL int g_drawer_count = 0;
MONAD_THREAD_LOCAL int g_drawer_cap   = 0;

static void comment_map_free(void) {
    free(g_comment_spans);
    g_comment_spans = NULL;
    g_comment_count = 0;
    g_comment_cap   = 0;
}

static void comment_map_add(int open_pos, int close_pos, int para_end) {
    if (g_comment_count >= g_comment_cap) {
        g_comment_cap = g_comment_cap == 0 ? 8 : g_comment_cap * 2;
        g_comment_spans = realloc(g_comment_spans,
                                  sizeof(CommentSpan) * g_comment_cap);
    }
    g_comment_spans[g_comment_count].open_pos  = open_pos;
    g_comment_spans[g_comment_count].close_pos = close_pos;
    g_comment_spans[g_comment_count].para_end  = para_end;
    g_comment_count++;
}

static int line_comment_marker_len_at(const char *s) {
    const unsigned char *p = (const unsigned char *)s;
    if (p[0] == ';') return 1;
    if (p[0] == 0xE2 && p[1] == 0x80 && p[2] == 0xA2) return 3; /* • */
    if (p[0] == 0xE2 && p[1] == 0x95 && p[2] == 0xAD) return 3;
    if (p[0] == 0xE2 && p[1] == 0x95 && p[2] == 0xAE) return 3;
    if (p[0] == 0xE2 && p[1] == 0x95 && p[2] == 0xAF) return 3;
    if (p[0] == 0xE2 && p[1] == 0x95 && p[2] == 0xB0) return 3;
    return 0;
}

static void drawer_map_free(void) {
    free(g_drawer_spans);
    g_drawer_spans = NULL;
    g_drawer_count = 0;
    g_drawer_cap   = 0;
}

static void drawer_map_add(int open_pos, int close_end) {
    if (g_drawer_count >= g_drawer_cap) {
        g_drawer_cap = g_drawer_cap == 0 ? 8 : g_drawer_cap * 2;
        g_drawer_spans = realloc(g_drawer_spans,
                                  sizeof(DrawerSpan) * g_drawer_cap);
    }
    g_drawer_spans[g_drawer_count].open_pos  = open_pos;
    g_drawer_spans[g_drawer_count].close_end = close_end;
    g_drawer_count++;
}

static bool drawer_name_char(unsigned char c) {
    return (c >= 'A' && c <= 'Z') ||
           (c >= 'a' && c <= 'z') ||
           (c >= '0' && c <= '9') ||
           c == '_' || c == '-' || c == '?' || c == '!' ||
           c == ' ' || c > 127;
}

static bool drawer_marker_at_line(const char *source,
                                  int line_start,
                                  int line_end,
                                  int *marker_pos,
                                  char **name_out) {
    int p = line_start;
    while (p < line_end && (source[p] == ' ' || source[p] == '\t'))
        p++;

    if (p >= line_end || source[p] != ':')
        return false;

    int name_start = p + 1;
    int q = name_start;
    while (q < line_end && source[q] != ':') {
        if (!drawer_name_char((unsigned char)source[q]))
            return false;
        q++;
    }

    if (q >= line_end || q == name_start)
        return false;

    int r = q + 1;
    while (r < line_end && (source[r] == ' ' || source[r] == '\t'))
        r++;
    if (r != line_end)
        return false;

    size_t name_len = (size_t)(q - name_start);
    char *name = malloc(name_len + 1);
    if (!name)
        return false;
    memcpy(name, source + name_start, name_len);
    name[name_len] = '\0';

    *marker_pos = p;
    *name_out = name;
    return true;
}

void drawer_map_build(const char *source) {
    drawer_map_free();
    if (!source)
        return;

    int len = (int)strlen(source);
    int line_start = 0;
    while (line_start < len) {
        int line_end = line_start;
        while (line_end < len && source[line_end] != '\n')
            line_end++;

        int marker_pos = -1;
        char *name = NULL;
        if (!drawer_marker_at_line(source, line_start, line_end,
                                   &marker_pos, &name)) {
            line_start = line_end < len ? line_end + 1 : line_end;
            continue;
        }

        int scan_start = line_end < len ? line_end + 1 : line_end;
        int close_end = -1;
        int scan_line = scan_start;
        while (scan_line < len) {
            int scan_line_end = scan_line;
            while (scan_line_end < len && source[scan_line_end] != '\n')
                scan_line_end++;

            int close_marker_pos = -1;
            char *close_name = NULL;
            if (drawer_marker_at_line(source, scan_line, scan_line_end,
                                      &close_marker_pos, &close_name)) {
                bool same = strcmp(name, close_name) == 0;
                free(close_name);
                if (same) {
                    close_end = scan_line_end < len ? scan_line_end + 1
                                                    : scan_line_end;
                    break;
                }
            }

            scan_line = scan_line_end < len ? scan_line_end + 1 : scan_line_end;
        }

        free(name);

        if (close_end >= 0) {
            drawer_map_add(marker_pos, close_end);
            line_start = close_end;
        } else {
            line_start = scan_start;
        }
    }
}

static DrawerSpan *drawer_map_lookup(int pos) {
    for (int i = 0; i < g_drawer_count; i++)
        if (g_drawer_spans[i].open_pos == pos)
            return &g_drawer_spans[i];
    return NULL;
}

/* Pre-scan the entire source once, building the comment map.
 * For each -| found:
 *   - scan forward for |-
 *   - if found: block comment, record open/close positions
 *   - if EOF first: paragraph comment, end = first blank line after open
 */
void comment_map_build(const char *source) {
    comment_map_free();
    int len = (int)strlen(source);
    int i   = 0;
    while (i < len - 1) {
        /* Skip line comments so we do not find -| inside them. */
        if (line_comment_marker_len_at(source + i) > 0) {
            while (i < len && source[i] != '\n') i++;
            continue;
        }
        /* Skip string literals */
        if (source[i] == '"') {
            i++;
            while (i < len && source[i] != '"') {
                if (source[i] == '\\') i++;
                i++;
            }
            if (i < len) i++; /* skip closing " */
            continue;
        }
        /* Detect -| */
        if (source[i] == '-' && source[i+1] == '|') {
            int open_pos = i;
            i += 2; /* skip past -| */

            /* Scan forward for |-
             * If we hit another -| before finding |-, the original -| is a
             * paragraph comment. Reset i to the new -| so the outer loop
             * processes it next.                                             */
            int close_pos = -1;
            while (i < len - 1) {
                if (source[i] == '|' && source[i+1] == '-') {
                    close_pos = i;
                    i += 2;
                    break;
                }
                if (source[i] == '-' && source[i+1] == '|') {
                    /* found another -| before |- : original is paragraph comment */
                    /* leave i here so outer loop picks up this new -| next */
                    break;
                }
                i++;
            }

            if (close_pos >= 0) {
                /* Block comment — open_pos to close_pos+2 */
                comment_map_add(open_pos, close_pos, -1);
            } else {
                /* No |- found — paragraph comment.
                 * End = position after first blank line following open_pos.
                 * A blank line = \n\n or \n followed by whitespace-only line. */
                int para_end = len; /* default: to EOF */
                int j = open_pos + 2;
                while (j < len) {
                    if (source[j] == '\n') {
                        /* Check if next line is blank (empty or whitespace only) */
                        int k = j + 1;
                        while ((k < len && source[k] == ' ') ||
                               (k < len && source[k] == '\t')) k++;
                        if (k >= len || source[k] == '\n') {
                            /* blank line found — paragraph ends here */
                            para_end = j;
                            break;
                        }
                    }
                    j++;
                }
                comment_map_add(open_pos, -1, para_end);
            }
            continue;
        }
        i++;
    }
}

/* Look up position in comment map — returns the CommentSpan if pos
 * is at an open_pos, NULL otherwise. */
static CommentSpan *comment_map_lookup(int pos) {
    for (int i = 0; i < g_comment_count; i++)
        if (g_comment_spans[i].open_pos == pos)
            return &g_comment_spans[i];
    return NULL;
}

/// Error reporting context

MONAD_THREAD_LOCAL const char *current_filename = NULL;
MONAD_THREAD_LOCAL const char *current_source = NULL;

MONAD_THREAD_LOCAL const char *original_source = NULL;

void parser_set_original_source(const char *orig_source) {
    original_source = orig_source;
    if (orig_source)
        comment_map_build(orig_source);
}

void parser_set_context(const char *filename, const char *source) {
    current_filename   = filename;
    current_source     = source;
    original_source    = NULL;
    /* Parsing is a fresh top-level unit.  A syntax error can escape from
     * nested lambda/define parsing before its normal scope-depth decrement;
     * carrying that depth into the next form makes every later top-level
     * `define' look like an illegal local binding. */
    g_scope_depth      = 0;
    g_quote_depth      = 0;
    g_srcmap_line_bias = 0;
    g_srcmap_col_bias  = 0;
    g_srcmap_abs_line  = 0;
    if (g_local_funcs) {
        for (int i = 0; i < g_local_func_count; i++)
            free(g_local_funcs[i].name);
        g_local_func_count = 0;
    }
    if (source) {
        comment_map_build(source);
        drawer_map_build(source);
    }
}

const char *parser_get_filename(void) {
    return current_filename ? current_filename : "<input>";
}

static __attribute__((noreturn)) void compiler_error_range(int line, int column, int end_column, const char *fmt, ...) {
    va_list args;
    va_start(args, fmt);
    vsnprintf(g_reader_error_msg, sizeof(g_reader_error_msg), fmt, args);
    va_end(args);
    reader_diagnostic_raise(current_filename, line, column, end_column,
                            g_reader_error_msg, NULL);
    fprintf(stderr, "%s:%d:%d: error: ", current_filename ? current_filename : "<input>", line, column);
    fprintf(stderr, "%s", g_reader_error_msg);
    fprintf(stderr, "\n");

    const char *src_to_print = original_source ? original_source : current_source;
    if (src_to_print) {
        const char *line_start = src_to_print;
        int current_line = 1;

        while (current_line < line && *line_start) {
            if (*line_start == '\n') current_line++;
            line_start++;
        }

        const char *line_end = line_start;
        while (*line_end && *line_end != '\n') line_end++;

        fprintf(stderr, "%5d | %.*s\n", line, (int)(line_end - line_start), line_start);

        fprintf(stderr, "      | ");
        for (int i = 1; i < column; i++) {
            fprintf(stderr, " ");
        }

        if (end_column > column) {
            for (int i = column; i < end_column; i++) {
                if (i == column) {
                    fprintf(stderr, "^");
                } else {
                    fprintf(stderr, "~");
                }
            }
        } else {
            fprintf(stderr, "^");
        }
        fprintf(stderr, "\n");
    }

    exit(1);
}

static __attribute__((noreturn)) void compiler_error(int line, int column, const char *fmt, ...) {
    va_list args;
    va_start(args, fmt);
    vsnprintf(g_reader_error_msg, sizeof(g_reader_error_msg), fmt, args);
    va_end(args);

    reader_diagnostic_raise(current_filename, line, column, column,
                            g_reader_error_msg, NULL);

    /* print source context */
    fprintf(stderr, "%s:%d:%d: error: %s\n",
            current_filename ? current_filename : "<input>",
            line, column, g_reader_error_msg);
    const char *src_to_print = original_source ? original_source : current_source;
    if (src_to_print) {
        const char *ls = src_to_print;
        int cl = 1;
        while (cl < line && *ls) { if (*ls=='\n') cl++; ls++; }
        const char *le = ls;
        while (*le && *le != '\n') le++;
        fprintf(stderr, "%5d | %.*s\n", line, (int)(le-ls), ls);
        fprintf(stderr, "      | ");
        for (int i = 1; i < column; i++) fprintf(stderr, " ");
        fprintf(stderr, "^\n");
    }

    if (g_reader_escape_set) {
        g_reader_escape_set = false;
        longjmp(g_reader_escape, 1);
    }
    exit(1);
}

/// Helpers

static char *my_strndup(const char *s, size_t n) {
    char *r = malloc(n + 1);
    if (!r) {
        READER_ERROR(1, 1, "out of memory while copying parser text");
        return NULL;
    }
    memcpy(r, s, n);
    r[n] = '\0';
    return r;
}

static char *my_strdup(const char *s) {
    return my_strndup(s, strlen(s));
}

#if defined(_MSC_VER)
#define MONAD_READER_THREAD_LOCAL __declspec(thread)
#else
#define MONAD_READER_THREAD_LOCAL __thread
#endif

static MONAD_READER_THREAD_LOCAL ReaderAstLedger *current_ast_ledger;

void reader_ast_ledger_begin(ReaderAstLedger *ledger) {
    if (!ledger) return;
    ledger->nodes = NULL;
    ledger->count = 0;
    ledger->capacity = 0;
    ledger->previous = current_ast_ledger;
    ledger->aborting = false;
    current_ast_ledger = ledger;
}

static bool reader_ast_ledger_unregister(AST *ast) {
    ReaderAstLedger *ledger = current_ast_ledger;
    if (!ledger || !ast) return false;
    for (size_t i = 0; i < ledger->count; i++) {
        if (ledger->nodes[i] != ast) continue;
        ledger->nodes[i] = ledger->nodes[--ledger->count];
        return true;
    }
    return false;
}

AST *ast_allocate(void) {
    AST *ast = calloc(1, sizeof(*ast));
    ReaderAstLedger *ledger = current_ast_ledger;
    if (!ast) {
        READER_ERROR(1, 1, "out of memory while allocating syntax tree");
        return NULL;
    }
    if (!ledger) return ast;
    if (ledger->count == ledger->capacity) {
        size_t capacity = ledger->capacity ? ledger->capacity * 2 : 32;
        AST **nodes = realloc(ledger->nodes, capacity * sizeof(*nodes));
        if (!nodes) {
            free(ast);
            READER_ERROR(1, 1, "out of memory while tracking syntax tree");
            return NULL;
        }
        ledger->nodes = nodes;
        ledger->capacity = capacity;
    }
    ledger->nodes[ledger->count++] = ast;
    return ast;
}

void reader_ast_ledger_commit(ReaderAstLedger *ledger) {
    if (!ledger || current_ast_ledger != ledger) return;
    current_ast_ledger = ledger->previous;
    free(ledger->nodes);
    ledger->nodes = NULL;
    ledger->count = 0;
    ledger->capacity = 0;
    ledger->previous = NULL;
    ledger->aborting = false;
}

void reader_ast_ledger_abort(void *state) {
    ReaderAstLedger *ledger = state;
    if (!ledger || current_ast_ledger != ledger) return;
    ledger->aborting = true;
    while (ledger->count) ast_free(ledger->nodes[ledger->count - 1]);
    reader_ast_ledger_commit(ledger);
}

size_t reader_ast_ledger_live_count(const ReaderAstLedger *ledger) {
    return ledger ? ledger->count : 0;
}

/* Expand pointer-type sugar: *U8 -> "Pointer :: U8", **U8 -> "Pointer :: Pointer :: U8"
 * Returns a newly malloc'd string. If no expansion needed, returns my_strdup(s). */
static char *expand_ptr_type(const char *s) {
    if (!s || s[0] != '*') return my_strdup(s);
    /* Count leading '*' */
    int stars = 0;
    while (s[stars] == '*') stars++;
    /* Build "Pointer :: Pointer :: ... Base" */
    const char *base = s + stars;
    char buf[512];
    buf[0] = '\0';
    for (int i = 0; i < stars; i++) {
        if (i > 0) strncat(buf, " :: ", sizeof(buf) - strlen(buf) - 1);
        strncat(buf, "Pointer", sizeof(buf) - strlen(buf) - 1);
    }
    if (base[0]) {
        strncat(buf, " :: ", sizeof(buf) - strlen(buf) - 1);
        strncat(buf, base, sizeof(buf) - strlen(buf) - 1);
    }
    return my_strdup(buf);
}

/// AST constructors

AST *ast_new_number(double value, const char *literal) {
    AST *a = ast_allocate();
    a->type        = AST_NUMBER;
    a->number      = value;
    a->literal_str = literal ? my_strdup(literal) : NULL;
    return a;
}

AST *ast_new_symbol(const char *name) {
    AST *a = ast_allocate();
    a->type   = AST_SYMBOL;
    /* ++ is surface syntax for the core-owned Semigroup.append method.
     * Canonicalize before inference/codegen so the compiler does not acquire
     * a second, untyped definition of append semantics. */
    const char *canonical = strcmp(name, "++") == 0 ? "append" : name;
    a->symbol = my_strdup(canonical);
    return a;
}

AST *ast_new_string(const char *value) {
    AST *a = ast_allocate();
    a->type   = AST_STRING;
    a->string = my_strdup(value);
    return a;
}

AST *ast_new_char(char value) {
    AST *a = ast_allocate();
    a->type      = AST_CHAR;
    a->character = value;
    return a;
}

AST *ast_new_list(void) {
    AST *a = ast_allocate();
    a->type           = AST_LIST;
    a->list.capacity  = 4;
    a->list.items     = malloc(sizeof(AST *) * 4);
    if (!a->list.items)
        READER_ERROR(1, 1, "out of memory while allocating syntax list");
    return a;
}

AST *ast_new_lambda(ASTParam *params, int param_count,
                    const char *return_type,
                    const char *docstring,
                    const char *alias_name,
                    bool naked,
                    AST *body,
                    AST **body_exprs,
                    int body_count) {
    AST *a = ast_allocate();
    a->type                = AST_LAMBDA;
    a->lambda.params       = params;
    a->lambda.param_count  = param_count;
    a->lambda.return_type  = return_type ? my_strdup(return_type) : NULL;
    a->lambda.docstring    = docstring   ? my_strdup(docstring)   : NULL;
    a->lambda.alias_name   = alias_name  ? my_strdup(alias_name)  : NULL;
    a->lambda.naked        = naked;
    a->lambda.body         = body;        // points to body_exprs[body_count-1]
    a->lambda.body_exprs   = body_exprs;  // owned array
    a->lambda.body_count   = body_count;
    return a;
}

AST *ast_new_asm(AST **instructions, size_t instruction_count) {
    AST *a = ast_allocate();
    a->type = AST_ASM;
    a->asm_block.instructions = instructions;
    a->asm_block.instruction_count = instruction_count;
    return a;
}

AST *ast_new_keyword(const char *name) {
    AST *a = ast_allocate();
    a->type = AST_KEYWORD;
    a->keyword = my_strdup(name);
    return a;
}

AST *ast_new_path(const char *value) {
    AST *a = ast_allocate();
    a->type   = AST_PATH;
    a->string = my_strdup(value); // reuse string field — same semantics
    return a;
}

AST *ast_new_ratio(long long numerator, long long denominator) {
    AST *a = ast_allocate();
    a->type = AST_RATIO;
    a->ratio.numerator = numerator;
    a->ratio.denominator = denominator;
    return a;
}

AST *ast_new_array(void) {
    AST *a = ast_allocate();
    a->type = AST_ARRAY;
    a->array.element_capacity = 4;
    a->array.elements = malloc(sizeof(AST *) * 4);
    a->array.element_count = 0;
    return a;
}

AST *ast_new_refinement(const char *name, const char *var,
                        const char *base_type, AST *predicate,
                        const char *docstring, const char *alias_name) {
    AST *a = ast_allocate();
    a->type                    = AST_REFINEMENT;
    a->refinement.name         = name      ? my_strdup(name)      : NULL;
    a->refinement.var          = var       ? my_strdup(var)        : NULL;
    a->refinement.base_type    = base_type ? my_strdup(base_type)  : NULL;
    a->refinement.predicate    = predicate;
    a->refinement.docstring    = docstring   ? my_strdup(docstring)   : NULL;
    a->refinement.alias_name   = alias_name  ? my_strdup(alias_name)  : NULL;
    return a;
}

AST *ast_new_address_of(AST *operand) {
    AST *a = ast_allocate();
    a->type = AST_ADDRESS_OF;
    a->list.items = malloc(sizeof(AST*) * 1);
    a->list.items[0] = operand;
    a->list.count = 1;
    a->list.capacity = 1;
    return a;
}

AST *ast_new_range(AST *start, AST *step, AST *end, bool is_array) {
    AST *a = ast_allocate();
    a->type        = AST_RANGE;
    a->range.start = start;
    a->range.step  = step;
    a->range.end   = end;
    a->range.is_array = is_array;
    return a;
}

AST *ast_new_layout(const char *name,
                    ASTLayoutField *fields, int field_count,
                    bool packed, int align) {
    AST *a = ast_allocate();
    a->type                = AST_LAYOUT;
    a->layout.name         = my_strdup(name);
    a->layout.fields       = fields;
    a->layout.field_count  = field_count;
    a->layout.packed       = packed;
    a->layout.align        = align;
    return a;
}

AST *ast_new_set(void) {
    AST *a = ast_allocate();
    a->type              = AST_SET;
    a->set.element_capacity = 4;
    a->set.elements      = malloc(sizeof(AST*) * 4);
    a->set.element_count = 0;
    return a;
}

AST *ast_new_type_set(const char *name, AST **members, size_t member_count) {
    AST *a = ast_allocate();
    a->type = AST_TYPE_SET;
    a->type_set.name = my_strdup(name);
    a->type_set.members = members;
    a->type_set.member_count = member_count;
    return a;
}

AST *ast_new_judgment(AST *context, AST *expression, AST *equal_to,
                      AST *claimed_type) {
    AST *a = ast_allocate();
    a->type = AST_JUDGMENT;
    a->judgment.context = context;
    a->judgment.expression = expression;
    a->judgment.equal_to = equal_to;
    a->judgment.claimed_type = claimed_type;
    return a;
}

AST *ast_new_map(void) {
    AST *a = ast_allocate();
    a->type         = AST_MAP;
    a->map.capacity = 4;
    a->map.keys     = malloc(sizeof(AST*) * 4);
    a->map.vals     = malloc(sizeof(AST*) * 4);
    a->map.count    = 0;
    return a;
}

void ast_pattern_free(ASTPattern *p) {
    if (!p) return;
    free(p->var_name);
    if (p->elements) {
        for (int i = 0; i < p->element_count; i++)
            ast_pattern_free(&p->elements[i]);
        free(p->elements);
    }
    if (p->tail) {
        ast_pattern_free(p->tail);
        free(p->tail);
    }
    if (p->ctor_fields) {
        for (int i = 0; i < p->ctor_field_count; i++)
            ast_pattern_free(&p->ctor_fields[i]);
        free(p->ctor_fields);
    }
}

static ASTPattern ast_pattern_clone(const ASTPattern *p) {
    ASTPattern c = *p;
    c.var_name = p->var_name ? strdup(p->var_name) : NULL;
    c.elements = NULL;
    c.tail = NULL;
    c.ctor_fields = NULL;

    if (p->element_count > 0 && p->elements) {
        c.elements = malloc(sizeof(ASTPattern) * p->element_count);
        for (int i = 0; i < p->element_count; i++)
            c.elements[i] = ast_pattern_clone(&p->elements[i]);
    }

    if (p->tail) {
        c.tail = malloc(sizeof(ASTPattern));
        *c.tail = ast_pattern_clone(p->tail);
    }

    if (p->ctor_field_count > 0 && p->ctor_fields) {
        c.ctor_fields = malloc(sizeof(ASTPattern) * p->ctor_field_count);
        for (int i = 0; i < p->ctor_field_count; i++)
            c.ctor_fields[i] = ast_pattern_clone(&p->ctor_fields[i]);
    }

    return c;
}

AST *ast_new_data(const char *name,
                  const char *kind_signature,
                  char **type_params, int type_param_count,
                  ASTDataConstructor *constructors, int constructor_count,
                  char **deriving, int deriving_count) {
    AST *a = ast_allocate();
    a->type                     = AST_DATA;
    a->data.name                = my_strdup(name);
    a->data.kind_signature      = kind_signature ? my_strdup(kind_signature) : NULL;
    a->data.type_params         = type_params;
    a->data.type_param_count    = type_param_count;
    a->data.constructors        = constructors;
    a->data.constructor_count   = constructor_count;
    a->data.deriving            = deriving;
    a->data.deriving_count      = deriving_count;
    return a;
}

AST *ast_new_class(const char *name, const char *type_var,
                   char **superclass_names, char **superclass_type_vars,
                   int superclass_count,
                   char **assoc_types, int assoc_count,
                   char **method_names, char **method_types, int method_count,
                   char **default_names, AST **default_bodies, int default_count,
                   char **law_names, char **law_types, AST **law_bodies,
                   int law_count) {
    AST *a = ast_allocate();
    a->type                          = AST_CLASS;
    a->class_decl.name               = my_strdup(name);
    a->class_decl.type_var           = my_strdup(type_var);
    a->class_decl.superclass_names    = superclass_names;
    a->class_decl.superclass_type_vars = superclass_type_vars;
    a->class_decl.superclass_count    = superclass_count;
    a->class_decl.assoc_types        = assoc_types;
    a->class_decl.assoc_count        = assoc_count;
    a->class_decl.method_names       = method_names;
    a->class_decl.method_types       = method_types;
    a->class_decl.method_count       = method_count;
    a->class_decl.default_names      = default_names;
    a->class_decl.default_bodies     = default_bodies;
    a->class_decl.default_count      = default_count;
    a->class_decl.law_names          = law_names;
    a->class_decl.law_types          = law_types;
    a->class_decl.law_bodies         = law_bodies;
    a->class_decl.law_count          = law_count;
    return a;
}

AST *ast_new_instance(const char *class_name, const char *type_name,
                      char **assoc_names, char **assoc_values, int assoc_count,
                      char **method_names, AST **method_bodies, int method_count) {
    AST *a = ast_allocate();
    a->type                            = AST_INSTANCE;
    a->instance_decl.class_name        = my_strdup(class_name);
    a->instance_decl.type_name         = my_strdup(type_name);
    a->instance_decl.assoc_names       = assoc_names;
    a->instance_decl.assoc_values      = assoc_values;
    a->instance_decl.assoc_count       = assoc_count;
    a->instance_decl.method_names      = method_names;
    a->instance_decl.method_bodies     = method_bodies;
    a->instance_decl.method_count      = method_count;
    return a;
}

AST *ast_new_pmatch(ASTPMatchClause *clauses, int clause_count) {
    AST *a = ast_allocate();
    a->type                = AST_PMATCH;
    a->pmatch.clauses      = clauses;
    a->pmatch.clause_count = clause_count;
    return a;
}

void ast_array_append(AST *array, AST *item) {
    if (array->array.element_count >= array->array.element_capacity) {
        array->array.element_capacity *= 2;
        array->array.elements = realloc(array->array.elements,
                                       sizeof(AST *) * array->array.element_capacity);
    }
    array->array.elements[array->array.element_count++] = item;
}

void ast_list_append(AST *list, AST *item) {
    if (list->list.count >= list->list.capacity) {
        list->list.capacity *= 2;
        list->list.items = realloc(list->list.items,
                                   sizeof(AST *) * list->list.capacity);
    }
    list->list.items[list->list.count++] = item;
}

AST *ast_clone(AST *ast) {
    if (!ast) return NULL;
    AST *c = ast_allocate();
    *c = *ast;  /* shallow copy all fields */
    c->syntax_context = ast->syntax_context ? strdup(ast->syntax_context) : NULL;
    c->syntax_original_symbol = ast->syntax_original_symbol
                              ? strdup(ast->syntax_original_symbol) : NULL;
    c->literal_str = NULL;
    if ((ast->type == AST_NUMBER || ast->type == AST_SYMBOL) &&
        ast->literal_str) {
        c->literal_str = strdup(ast->literal_str);
    }

    switch (ast->type) {
    case AST_SYMBOL:
        c->symbol = ast->symbol ? strdup(ast->symbol) : NULL;
        break;
    case AST_STRING:
        c->string = ast->string ? strdup(ast->string) : NULL;
        break;
    case AST_PATH:
        c->string = ast->string ? strdup(ast->string) : NULL;
        break;
    case AST_KEYWORD:
        c->keyword = ast->keyword ? strdup(ast->keyword) : NULL;
        break;
    case AST_LIST: {
        c->list.items    = malloc(sizeof(AST*) * (ast->list.capacity ? ast->list.capacity : 1));
        c->list.count    = ast->list.count;
        c->list.capacity = ast->list.capacity;
        if (!c->list.items)
            READER_ERROR(ast->line, ast->column,
                         "out of memory while cloning list elements");
        for (size_t i = 0; i < ast->list.count; i++)
            c->list.items[i] = ast_clone(ast->list.items[i]);
        break;
    }
    case AST_LAMBDA: {
        c->lambda.params = malloc(sizeof(ASTParam) * (ast->lambda.param_count ? ast->lambda.param_count : 1));
        if (!c->lambda.params)
            READER_ERROR(ast->line, ast->column,
                         "out of memory while cloning lambda parameters");
        for (int i = 0; i < ast->lambda.param_count; i++) {
            c->lambda.params[i].name      = ast->lambda.params[i].name
                                          ? strdup(ast->lambda.params[i].name) : NULL;
            c->lambda.params[i].type_name = ast->lambda.params[i].type_name
                                          ? strdup(ast->lambda.params[i].type_name) : NULL;
            c->lambda.params[i].effect_name = ast->lambda.has_effect_arrows &&
                                              ast->lambda.params[i].effect_name
                                            ? strdup(ast->lambda.params[i].effect_name) : NULL;
            c->lambda.params[i].is_rest   = ast->lambda.params[i].is_rest;
            c->lambda.params[i].is_anon   = ast->lambda.params[i].is_anon;
            c->lambda.params[i].binder_id = ast->lambda.params[i].binder_id;
        }
        c->lambda.return_type = ast->lambda.return_type ? strdup(ast->lambda.return_type) : NULL;
        c->lambda.has_effect_arrows = ast->lambda.has_effect_arrows;
        c->lambda.effect_qualifier_count =
            ast->lambda.effect_qualifier_count;
        c->lambda.effect_qualifier_rows =
            ast->lambda.effect_qualifier_count
                ? calloc(ast->lambda.effect_qualifier_count,
                    sizeof(*c->lambda.effect_qualifier_rows)) : NULL;
        c->lambda.effect_qualifier_traits =
            ast->lambda.effect_qualifier_count
                ? calloc(ast->lambda.effect_qualifier_count,
                    sizeof(*c->lambda.effect_qualifier_traits)) : NULL;
        for (size_t i = 0; i < ast->lambda.effect_qualifier_count; i++) {
            c->lambda.effect_qualifier_rows[i] = strdup(
                ast->lambda.effect_qualifier_rows[i]);
            c->lambda.effect_qualifier_traits[i] = strdup(
                ast->lambda.effect_qualifier_traits[i]);
        }
        c->lambda.docstring   = ast->lambda.docstring   ? strdup(ast->lambda.docstring)   : NULL;
        c->lambda.alias_name  = ast->lambda.alias_name  ? strdup(ast->lambda.alias_name)  : NULL;
        c->lambda.body_exprs  = malloc(sizeof(AST*) * (ast->lambda.body_count ? ast->lambda.body_count : 1));
        if (!c->lambda.body_exprs)
            READER_ERROR(ast->line, ast->column,
                         "out of memory while cloning lambda body");
        for (int i = 0; i < ast->lambda.body_count; i++)
            c->lambda.body_exprs[i] = ast_clone(ast->lambda.body_exprs[i]);
        c->lambda.pattern_match = ast_clone(ast->lambda.pattern_match);
        c->lambda.body        = c->lambda.body_exprs[c->lambda.body_count - 1];
        break;
    }
    case AST_ASM: {
        c->asm_block.instructions = malloc(sizeof(AST*) * (ast->asm_block.instruction_count ? ast->asm_block.instruction_count : 1));
        c->asm_block.instruction_count = ast->asm_block.instruction_count;
        for (size_t i = 0; i < ast->asm_block.instruction_count; i++)
            c->asm_block.instructions[i] = ast_clone(ast->asm_block.instructions[i]);
        break;
    }
    case AST_ARRAY: {
        c->array.elements        = malloc(sizeof(AST*) * (ast->array.element_capacity ? ast->array.element_capacity : 1));
        c->array.element_count    = ast->array.element_count;
        c->array.element_capacity = ast->array.element_capacity;
        c->array.is_heap          = ast->array.is_heap;
        for (size_t i = 0; i < ast->array.element_count; i++)
            c->array.elements[i] = ast_clone(ast->array.elements[i]);
        break;
    }
    case AST_SET: {
        c->set.elements        = malloc(sizeof(AST*) * (ast->set.element_capacity ? ast->set.element_capacity : 1));
        c->set.element_count    = ast->set.element_count;
        c->set.element_capacity = ast->set.element_capacity;
        for (size_t i = 0; i < ast->set.element_count; i++)
            c->set.elements[i] = ast_clone(ast->set.elements[i]);
        break;
    }
    case AST_TYPE_SET: {
        c->type_set.name = ast->type_set.name ? strdup(ast->type_set.name) : NULL;
        c->type_set.member_count = ast->type_set.member_count;
        c->type_set.members = malloc(sizeof(AST*) *
            (ast->type_set.member_count ? ast->type_set.member_count : 1));
        for (size_t i = 0; i < ast->type_set.member_count; i++)
            c->type_set.members[i] = ast_clone(ast->type_set.members[i]);
        break;
    }
    case AST_JUDGMENT:
        c->judgment.context = ast_clone(ast->judgment.context);
        c->judgment.expression = ast_clone(ast->judgment.expression);
        c->judgment.equal_to = ast_clone(ast->judgment.equal_to);
        c->judgment.claimed_type = ast_clone(ast->judgment.claimed_type);
        break;
    case AST_MAP: {
        c->map.keys     = malloc(sizeof(AST*) * (ast->map.capacity ? ast->map.capacity : 1));
        c->map.vals     = malloc(sizeof(AST*) * (ast->map.capacity ? ast->map.capacity : 1));
        c->map.count    = ast->map.count;
        c->map.capacity = ast->map.capacity;
        for (size_t i = 0; i < ast->map.count; i++) {
            c->map.keys[i] = ast_clone(ast->map.keys[i]);
            c->map.vals[i] = ast_clone(ast->map.vals[i]);
        }
        break;
    }
    case AST_RANGE:
        c->range.start = ast_clone(ast->range.start);
        c->range.step  = ast_clone(ast->range.step);
        c->range.end   = ast_clone(ast->range.end);
        break;

    case AST_REFINEMENT:
        c->refinement.name       = ast->refinement.name       ? strdup(ast->refinement.name)       : NULL;
        c->refinement.var        = ast->refinement.var        ? strdup(ast->refinement.var)        : NULL;
        c->refinement.base_type  = ast->refinement.base_type  ? strdup(ast->refinement.base_type)  : NULL;
        c->refinement.predicate  = ast_clone(ast->refinement.predicate);
        c->refinement.docstring  = ast->refinement.docstring  ? strdup(ast->refinement.docstring)  : NULL;
        c->refinement.alias_name = ast->refinement.alias_name ? strdup(ast->refinement.alias_name) : NULL;
        break;

    case AST_TESTS:
        c->tests.assertions = malloc(sizeof(AST*) * (ast->tests.count ? ast->tests.count : 1));
        c->tests.count = ast->tests.count;
        for (int i = 0; i < ast->tests.count; i++)
            c->tests.assertions[i] = ast_clone(ast->tests.assertions[i]);
        break;

    case AST_ADDRESS_OF:
        c->list.items = malloc(sizeof(AST*));
        c->list.count = ast->list.count;
        c->list.capacity = ast->list.capacity ? ast->list.capacity : 1;
        if (ast->list.count > 0)
            c->list.items[0] = ast_clone(ast->list.items[0]);
        break;

    case AST_LAYOUT:
        c->layout.name = ast->layout.name ? strdup(ast->layout.name) : NULL;
        c->layout.fields = malloc(sizeof(ASTLayoutField) * (ast->layout.field_count ? ast->layout.field_count : 1));
        c->layout.field_count = ast->layout.field_count;
        c->layout.packed = ast->layout.packed;
        c->layout.align = ast->layout.align;
        for (int i = 0; i < ast->layout.field_count; i++) {
            c->layout.fields[i] = ast->layout.fields[i];
            c->layout.fields[i].name = ast->layout.fields[i].name ? strdup(ast->layout.fields[i].name) : NULL;
            c->layout.fields[i].type_name = ast->layout.fields[i].type_name ? strdup(ast->layout.fields[i].type_name) : NULL;
            c->layout.fields[i].array_elem = ast->layout.fields[i].array_elem ? strdup(ast->layout.fields[i].array_elem) : NULL;
        }
        break;

    case AST_PMATCH:
        c->pmatch.clauses = malloc(sizeof(ASTPMatchClause) * (ast->pmatch.clause_count ? ast->pmatch.clause_count : 1));
        c->pmatch.clause_count = ast->pmatch.clause_count;
        for (int i = 0; i < ast->pmatch.clause_count; i++) {
            ASTPMatchClause *dst = &c->pmatch.clauses[i];
            ASTPMatchClause *src = &ast->pmatch.clauses[i];
            dst->pattern_count = src->pattern_count;
            dst->patterns = malloc(sizeof(ASTPattern) * (src->pattern_count ? src->pattern_count : 1));
            for (int j = 0; j < src->pattern_count; j++)
                dst->patterns[j] = ast_pattern_clone(&src->patterns[j]);
            dst->body = ast_clone(src->body);
            dst->guard_count = src->guard_count;
            dst->guard_conds = malloc(sizeof(AST*) * (src->guard_count ? src->guard_count : 1));
            dst->guard_bodies = malloc(sizeof(AST*) * (src->guard_count ? src->guard_count : 1));
            for (int j = 0; j < src->guard_count; j++) {
                dst->guard_conds[j] = ast_clone(src->guard_conds[j]);
                dst->guard_bodies[j] = ast_clone(src->guard_bodies[j]);
            }
        }
        break;

    case AST_DATA:
        c->data.name = ast->data.name ? strdup(ast->data.name) : NULL;
        c->data.kind_signature = ast->data.kind_signature ? strdup(ast->data.kind_signature) : NULL;
        c->data.type_params = malloc(sizeof(char*) * (ast->data.type_param_count ? ast->data.type_param_count : 1));
        c->data.type_param_count = ast->data.type_param_count;
        for (int i = 0; i < ast->data.type_param_count; i++)
            c->data.type_params[i] = ast->data.type_params[i] ? strdup(ast->data.type_params[i]) : NULL;
        c->data.constructors = malloc(sizeof(ASTDataConstructor) * (ast->data.constructor_count ? ast->data.constructor_count : 1));
        c->data.constructor_count = ast->data.constructor_count;
        for (int i = 0; i < ast->data.constructor_count; i++) {
            c->data.constructors[i].name = ast->data.constructors[i].name ? strdup(ast->data.constructors[i].name) : NULL;
            c->data.constructors[i].type_signature = ast->data.constructors[i].type_signature ? strdup(ast->data.constructors[i].type_signature) : NULL;
            c->data.constructors[i].result_type = ast->data.constructors[i].result_type ? strdup(ast->data.constructors[i].result_type) : NULL;
            c->data.constructors[i].field_count = ast->data.constructors[i].field_count;
            c->data.constructors[i].field_types = malloc(sizeof(char*) * (ast->data.constructors[i].field_count ? ast->data.constructors[i].field_count : 1));
            for (int j = 0; j < ast->data.constructors[i].field_count; j++)
                c->data.constructors[i].field_types[j] = ast->data.constructors[i].field_types[j] ? strdup(ast->data.constructors[i].field_types[j]) : NULL;
        }
        c->data.deriving = malloc(sizeof(char*) * (ast->data.deriving_count ? ast->data.deriving_count : 1));
        c->data.deriving_count = ast->data.deriving_count;
        for (int i = 0; i < ast->data.deriving_count; i++)
            c->data.deriving[i] = ast->data.deriving[i] ? strdup(ast->data.deriving[i]) : NULL;
        break;

    case AST_CLASS:
        c->class_decl.name = ast->class_decl.name ? strdup(ast->class_decl.name) : NULL;
        c->class_decl.type_var = ast->class_decl.type_var ? strdup(ast->class_decl.type_var) : NULL;
        c->class_decl.superclass_names = malloc(sizeof(char*) * (ast->class_decl.superclass_count ? ast->class_decl.superclass_count : 1));
        c->class_decl.superclass_type_vars = malloc(sizeof(char*) * (ast->class_decl.superclass_count ? ast->class_decl.superclass_count : 1));
        for (int i = 0; i < ast->class_decl.superclass_count; i++) {
            c->class_decl.superclass_names[i] = ast->class_decl.superclass_names[i] ? strdup(ast->class_decl.superclass_names[i]) : NULL;
            c->class_decl.superclass_type_vars[i] = ast->class_decl.superclass_type_vars[i] ? strdup(ast->class_decl.superclass_type_vars[i]) : NULL;
        }
        c->class_decl.assoc_types = malloc(sizeof(char*) * (ast->class_decl.assoc_count ? ast->class_decl.assoc_count : 1));
        for (int i = 0; i < ast->class_decl.assoc_count; i++)
            c->class_decl.assoc_types[i] = ast->class_decl.assoc_types[i] ? strdup(ast->class_decl.assoc_types[i]) : NULL;
        c->class_decl.method_names = malloc(sizeof(char*) * (ast->class_decl.method_count ? ast->class_decl.method_count : 1));
        c->class_decl.method_types = malloc(sizeof(char*) * (ast->class_decl.method_count ? ast->class_decl.method_count : 1));
        for (int i = 0; i < ast->class_decl.method_count; i++) {
            c->class_decl.method_names[i] = ast->class_decl.method_names[i] ? strdup(ast->class_decl.method_names[i]) : NULL;
            c->class_decl.method_types[i] = ast->class_decl.method_types[i] ? strdup(ast->class_decl.method_types[i]) : NULL;
        }
        c->class_decl.default_names = malloc(sizeof(char*) * (ast->class_decl.default_count ? ast->class_decl.default_count : 1));
        c->class_decl.default_bodies = malloc(sizeof(AST*) * (ast->class_decl.default_count ? ast->class_decl.default_count : 1));
        for (int i = 0; i < ast->class_decl.default_count; i++) {
            c->class_decl.default_names[i] = ast->class_decl.default_names[i] ? strdup(ast->class_decl.default_names[i]) : NULL;
            c->class_decl.default_bodies[i] = ast_clone(ast->class_decl.default_bodies[i]);
        }
        c->class_decl.law_names = malloc(sizeof(char*) * (ast->class_decl.law_count ? ast->class_decl.law_count : 1));
        c->class_decl.law_types = malloc(sizeof(char*) * (ast->class_decl.law_count ? ast->class_decl.law_count : 1));
        c->class_decl.law_bodies = malloc(sizeof(AST*) * (ast->class_decl.law_count ? ast->class_decl.law_count : 1));
        for (int i = 0; i < ast->class_decl.law_count; i++) {
            c->class_decl.law_names[i] = ast->class_decl.law_names[i] ? strdup(ast->class_decl.law_names[i]) : NULL;
            c->class_decl.law_types[i] = ast->class_decl.law_types[i] ? strdup(ast->class_decl.law_types[i]) : NULL;
            c->class_decl.law_bodies[i] = ast_clone(ast->class_decl.law_bodies[i]);
        }
        break;

    case AST_INSTANCE:
        c->instance_decl.class_name = ast->instance_decl.class_name ? strdup(ast->instance_decl.class_name) : NULL;
        c->instance_decl.type_name = ast->instance_decl.type_name ? strdup(ast->instance_decl.type_name) : NULL;
        c->instance_decl.constraint_count = ast->instance_decl.constraint_count;
        c->instance_decl.constraint_names = malloc(sizeof(char*) *
            (ast->instance_decl.constraint_count ? ast->instance_decl.constraint_count : 1));
        c->instance_decl.constraint_type_vars = malloc(sizeof(char*) *
            (ast->instance_decl.constraint_count ? ast->instance_decl.constraint_count : 1));
        for (int i = 0; i < ast->instance_decl.constraint_count; i++) {
            c->instance_decl.constraint_names[i] = strdup(ast->instance_decl.constraint_names[i]);
            c->instance_decl.constraint_type_vars[i] = strdup(ast->instance_decl.constraint_type_vars[i]);
        }
        c->instance_decl.assoc_names = malloc(sizeof(char*) * (ast->instance_decl.assoc_count ? ast->instance_decl.assoc_count : 1));
        c->instance_decl.assoc_values = malloc(sizeof(char*) * (ast->instance_decl.assoc_count ? ast->instance_decl.assoc_count : 1));
        c->instance_decl.assoc_count = ast->instance_decl.assoc_count;
        for (int i = 0; i < ast->instance_decl.assoc_count; i++) {
            c->instance_decl.assoc_names[i] = ast->instance_decl.assoc_names[i] ? strdup(ast->instance_decl.assoc_names[i]) : NULL;
            c->instance_decl.assoc_values[i] = ast->instance_decl.assoc_values[i] ? strdup(ast->instance_decl.assoc_values[i]) : NULL;
        }
        c->instance_decl.method_names = malloc(sizeof(char*) * (ast->instance_decl.method_count ? ast->instance_decl.method_count : 1));
        c->instance_decl.method_bodies = malloc(sizeof(AST*) * (ast->instance_decl.method_count ? ast->instance_decl.method_count : 1));
        c->instance_decl.method_count = ast->instance_decl.method_count;
        for (int i = 0; i < ast->instance_decl.method_count; i++) {
            c->instance_decl.method_names[i] = ast->instance_decl.method_names[i] ? strdup(ast->instance_decl.method_names[i]) : NULL;
            c->instance_decl.method_bodies[i] = ast_clone(ast->instance_decl.method_bodies[i]);
        }
        break;

    default:
        break;
    }

    return c;
}

void ast_free(AST *ast) {
    if (!ast) return;
    bool registered = reader_ast_ledger_unregister(ast);
    if (current_ast_ledger && current_ast_ledger->aborting && !registered)
        return;
    switch (ast->type) {
    case AST_SYMBOL:
        free(ast->symbol);
        break;

    case AST_STRING:
        free(ast->string);
        break;

    case AST_PATH:
        free(ast->string);
        break;

    case AST_LIST:
        for (size_t i = 0; i < ast->list.count; i++)
            ast_free(ast->list.items[i]);
        free(ast->list.items);
        break;

    case AST_RATIO:
        // No dynamic memory to free
        break;

    case AST_ARRAY:
        for (size_t i = 0; i < ast->array.element_count; i++)
            ast_free(ast->array.elements[i]);
        free(ast->array.elements);
        break;

    case AST_LAMBDA:
    if (ast->lambda.params) {
        for (int i = 0; i < ast->lambda.param_count; i++) {
            free(ast->lambda.params[i].name);
            free(ast->lambda.params[i].type_name);
            if (ast->lambda.has_effect_arrows)
                free(ast->lambda.params[i].effect_name);
        }
        free(ast->lambda.params);
    }
    free(ast->lambda.return_type);
    for (size_t i = 0; i < ast->lambda.effect_qualifier_count; i++) {
        free(ast->lambda.effect_qualifier_rows[i]);
        free(ast->lambda.effect_qualifier_traits[i]);
    }
    free(ast->lambda.effect_qualifier_rows);
    free(ast->lambda.effect_qualifier_traits);
    free(ast->lambda.docstring);
    free(ast->lambda.alias_name);
    // Free each body expression individually
    if (ast->lambda.body_exprs) {
        for (int i = 0; i < ast->lambda.body_count; i++)
            ast_free(ast->lambda.body_exprs[i]);
        free(ast->lambda.body_exprs);
    }
    ast_free(ast->lambda.pattern_match);
    // body points into body_exprs so do NOT free it separately
    break;

    case AST_ASM:
        if (ast->asm_block.instructions) {
            for (size_t i = 0; i < ast->asm_block.instruction_count; i++) {
                ast_free(ast->asm_block.instructions[i]);
            }
            free(ast->asm_block.instructions);
        }
        break;

    case AST_KEYWORD:
        free(ast->keyword);
        break;

    case AST_REFINEMENT:
        free(ast->refinement.name);
        free(ast->refinement.var);
        free(ast->refinement.base_type);
        ast_free(ast->refinement.predicate);
        free(ast->refinement.docstring);
        free(ast->refinement.alias_name);
        break;

    case AST_TYPE_SET:
        free(ast->type_set.name);
        for (size_t i = 0; i < ast->type_set.member_count; i++)
            ast_free(ast->type_set.members[i]);
        free(ast->type_set.members);
        break;

    case AST_JUDGMENT:
        ast_free(ast->judgment.context);
        ast_free(ast->judgment.expression);
        ast_free(ast->judgment.equal_to);
        ast_free(ast->judgment.claimed_type);
        break;

    case AST_TESTS:
        for (int i = 0; i < ast->tests.count; i++)
            ast_free(ast->tests.assertions[i]);
        free(ast->tests.assertions);
        break;

    case AST_ADDRESS_OF:
        ast_free(ast->list.items[0]);
        free(ast->list.items);
        break;

    case AST_RANGE:
        ast_free(ast->range.start);
        ast_free(ast->range.step);
        ast_free(ast->range.end);
        break;

    case AST_LAYOUT:
        free(ast->layout.name);
        for (int i = 0; i < ast->layout.field_count; i++) {
            free(ast->layout.fields[i].name);
            free(ast->layout.fields[i].type_name);
            free(ast->layout.fields[i].array_elem);
        }
        free(ast->layout.fields);
        break;

    case AST_SET:
        for (size_t i = 0; i < ast->set.element_count; i++)
            ast_free(ast->set.elements[i]);
        free(ast->set.elements);
        break;

    case AST_MAP:
        for (size_t i = 0; i < ast->map.count; i++) {
            ast_free(ast->map.keys[i]);
            ast_free(ast->map.vals[i]);
        }
        free(ast->map.keys);
        free(ast->map.vals);
        break;

    case AST_CLASS:
        free(ast->class_decl.name);
        free(ast->class_decl.type_var);
        for (int i = 0; i < ast->class_decl.superclass_count; i++) {
            free(ast->class_decl.superclass_names[i]);
            free(ast->class_decl.superclass_type_vars[i]);
        }
        free(ast->class_decl.superclass_names);
        free(ast->class_decl.superclass_type_vars);
        for (int i = 0; i < ast->class_decl.assoc_count; i++) free(ast->class_decl.assoc_types[i]);
        free(ast->class_decl.assoc_types);
        for (int i = 0; i < ast->class_decl.method_count; i++) {
            free(ast->class_decl.method_names[i]);
            free(ast->class_decl.method_types[i]);
        }
        free(ast->class_decl.method_names);
        free(ast->class_decl.method_types);
        for (int i = 0; i < ast->class_decl.default_count; i++) {
            free(ast->class_decl.default_names[i]);
            ast_free(ast->class_decl.default_bodies[i]);
        }
        free(ast->class_decl.default_names);
        free(ast->class_decl.default_bodies);
        for (int i = 0; i < ast->class_decl.law_count; i++) {
            free(ast->class_decl.law_names[i]);
            free(ast->class_decl.law_types[i]);
            ast_free(ast->class_decl.law_bodies[i]);
        }
        free(ast->class_decl.law_names);
        free(ast->class_decl.law_types);
        free(ast->class_decl.law_bodies);
        break;

    case AST_INSTANCE:
        free(ast->instance_decl.class_name);
        free(ast->instance_decl.type_name);
        for (int i = 0; i < ast->instance_decl.constraint_count; i++) {
            free(ast->instance_decl.constraint_names[i]);
            free(ast->instance_decl.constraint_type_vars[i]);
        }
        free(ast->instance_decl.constraint_names);
        free(ast->instance_decl.constraint_type_vars);
        for (int i = 0; i < ast->instance_decl.assoc_count; i++) {
            free(ast->instance_decl.assoc_names[i]);
            free(ast->instance_decl.assoc_values[i]);
        }
        free(ast->instance_decl.assoc_names);
        free(ast->instance_decl.assoc_values);
        for (int i = 0; i < ast->instance_decl.method_count; i++) {
            free(ast->instance_decl.method_names[i]);
            ast_free(ast->instance_decl.method_bodies[i]);
        }
        free(ast->instance_decl.method_names);
        free(ast->instance_decl.method_bodies);
        break;

    case AST_DATA:
        free(ast->data.name);
        free(ast->data.kind_signature);
        for (int i = 0; i < ast->data.type_param_count; i++)
            free(ast->data.type_params[i]);
        free(ast->data.type_params);
        for (int i = 0; i < ast->data.constructor_count; i++) {
            free(ast->data.constructors[i].name);
            free(ast->data.constructors[i].type_signature);
            free(ast->data.constructors[i].result_type);
            for (int j = 0; j < ast->data.constructors[i].field_count; j++)
                free(ast->data.constructors[i].field_types[j]);
            free(ast->data.constructors[i].field_types);
        }
        free(ast->data.constructors);
        for (int i = 0; i < ast->data.deriving_count; i++)
            free(ast->data.deriving[i]);
        free(ast->data.deriving);
        break;

    case AST_PMATCH:
        for (int i = 0; i < ast->pmatch.clause_count; i++) {
            ASTPMatchClause *cl = &ast->pmatch.clauses[i];
            for (int j = 0; j < cl->pattern_count; j++)
                ast_pattern_free(&cl->patterns[j]);
            free(cl->patterns);
            ast_free(cl->body);
            for (int j = 0; j < cl->guard_count; j++) {
                ast_free(cl->guard_conds[j]);
                ast_free(cl->guard_bodies[j]);
            }
            free(cl->guard_conds);
            free(cl->guard_bodies);
        }
        free(ast->pmatch.clauses);
        break;

    default:
        break;
    }
    if (ast->type == AST_NUMBER || ast->type == AST_SYMBOL)
        free(ast->literal_str);
    free(ast->syntax_context);
    free(ast->syntax_original_symbol);
    free(ast);
}

static void ast_free_shell(AST *ast) {
    if (!ast) return;
    reader_ast_ledger_unregister(ast);
    free(ast);
}


static void ast_print_char_literal(unsigned char ch) {
    if (ch < 0x20) {
        printf("'^%c'", (char)(ch + '@'));
        return;
    }

    if (ch == 0x7F) {
        printf("'^?'");
        return;
    }

    if (ch == '\'') {
        printf("'\\''");
        return;
    }

    if (ch == '\\') {
        printf("'\\\\'");
        return;
    }

    printf("'%c'", ch);
}

void ast_print(AST *ast) {
    if (!ast) { printf("nil"); return; }
    switch (ast->type) {
    case AST_NUMBER:
        if (ast->has_raw_int && ast->literal_str)
            printf("%s", ast->literal_str);
        else
            printf("%g", ast->number);
    break;
    case AST_SYMBOL:  printf("%s", ast->symbol); break;
    case AST_STRING:  printf("\"%s\"", ast->string); break;
    case AST_PATH:    printf("%s", ast->string ? ast->string : ""); break;
    case AST_CHAR:    ast_print_char_literal((unsigned char)ast->character); break;
    case AST_LIST:
        printf("(");
        for (size_t i = 0; i < ast->list.count; i++) {
            if (i > 0) printf(" ");
            ast_print(ast->list.items[i]);
        }
        printf(")");
        break;

    case AST_RATIO:
        printf("%lld/%lld", ast->ratio.numerator, ast->ratio.denominator);
        break;

    case AST_ARRAY:
        printf("[");
        for (size_t i = 0; i < ast->array.element_count; i++) {
            if (i > 0) printf(" ");
            ast_print(ast->array.elements[i]);
        }
        printf("]");
        break;

    case AST_LAMBDA:
    case TOK_LAMBDA_LIT:
        printf("(lambda (");
        for (int i = 0; i < ast->lambda.param_count; i++) {
            if (i > 0) printf(" ");
            printf("[%s", ast->lambda.params[i].name);
            if (ast->lambda.params[i].type_name)
                printf(" :: %s", ast->lambda.params[i].type_name);
            if (ast->lambda.has_effect_arrows &&
                ast->lambda.params[i].effect_name)
                printf(" -%s->", ast->lambda.params[i].effect_name);
            printf("]");
        }
        if (ast->lambda.return_type)
            printf(" -> %s", ast->lambda.return_type);
        if (ast->lambda.effect_qualifier_count) {
            printf(" where ");
            for (size_t i = 0;
                 i < ast->lambda.effect_qualifier_count; i++) {
                if (i) printf(", ");
                printf("%s has %s",
                    ast->lambda.effect_qualifier_rows[i],
                    ast->lambda.effect_qualifier_traits[i]);
            }
        }
        printf(")");
        if (ast->lambda.docstring)
            printf(" \"%s\"", ast->lambda.docstring);
        for (int i = 0; i < ast->lambda.body_count; i++) {
            printf(" ");
            ast_print(ast->lambda.body_exprs[i]);
        }
        printf(")");
        break;

    case AST_JUDGMENT:
        if (ast->judgment.context && ast->judgment.context->type == AST_SET &&
            ast->judgment.context->set.element_count) {
            ast_print(ast->judgment.context);
            printf(" ⊢ ");
        }
        ast_print(ast->judgment.expression);
        if (ast->judgment.equal_to) {
            printf(" ≡ ");
            ast_print(ast->judgment.equal_to);
        }
        printf(" : ");
        ast_print(ast->judgment.claimed_type);
        break;

    case AST_TESTS:
        printf("(tests");
        for (int i = 0; i < ast->tests.count; i++) {
            printf(" ");
            ast_print(ast->tests.assertions[i]);
        }
        printf(")");
        break;

    case AST_ASM:
        printf("(asm");
        for (size_t i = 0; i < ast->asm_block.instruction_count; i++) {
            printf(" ");
            ast_print(ast->asm_block.instructions[i]);
        }
        printf(")");
        break;
    case AST_KEYWORD:
        printf(":%s", ast->keyword);
        break;
    case AST_ADDRESS_OF:
        printf("&");
        ast_print(ast->list.items[0]);
        break;
    case AST_RANGE:
        printf(ast->range.is_array ? "[" : "(");
        ast_print(ast->range.start);
        if (ast->range.step) { printf(","); ast_print(ast->range.step); }
        printf("..");
        if (ast->range.end) ast_print(ast->range.end);
        printf(ast->range.is_array ? "]" : ")");
        break;
    case AST_PMATCH:
        for (int i = 0; i < ast->pmatch.clause_count; i++) {
            ASTPMatchClause *cl = &ast->pmatch.clauses[i];
            if (i > 0) printf("\n  ");
            for (int j = 0; j < cl->pattern_count; j++) {
                if (j > 0) printf(" ");
                ASTPattern *pat = &cl->patterns[j];
                switch (pat->kind) {
                case PAT_WILDCARD: printf("_"); break;
                case PAT_VAR:      printf("%s", pat->var_name); break;
                case PAT_LITERAL_INT:   printf("%lld", (long long)pat->lit_value); break;
                case PAT_RANGE_INT:     printf("%lld..%lld", (long long)pat->lit_value,
                                                   (long long)pat->range_end); break;
                case PAT_LITERAL_FLOAT: printf("%g",   pat->lit_value); break;
                case PAT_LIST_EMPTY: printf("[]"); break;
                case PAT_LIST:
                    printf("[");
                    for (int k = 0; k < pat->element_count; k++) {
                        if (k > 0) printf(" ");
                        ASTPattern *ep = &pat->elements[k];
                        switch (ep->kind) {
                        case PAT_WILDCARD: printf("_"); break;
                        case PAT_VAR:      printf("%s", ep->var_name); break;
                        case PAT_LITERAL_INT:   printf("%lld", (long long)ep->lit_value); break;
                        case PAT_LITERAL_FLOAT: printf("%g", ep->lit_value); break;
                        default: printf("_"); break;
                        }
                    }
                    if (pat->tail) {
                        printf("|");
                        if (pat->tail->kind == PAT_VAR)
                            printf("%s", pat->tail->var_name);
                        else
                            printf("_");
                    }
                    printf("]");
                    break;
                case PAT_LITERAL_STRING:
                    printf("\"%s\"", pat->var_name ? pat->var_name : "");
                    break;
                case PAT_CONSTRUCTOR:
                    printf("%s", pat->var_name ? pat->var_name : "?");
                    for (int k = 0; k < pat->ctor_field_count; k++) {
                        ASTPattern *fp = &pat->ctor_fields[k];
                        printf(" ");
                        switch (fp->kind) {
                        case PAT_WILDCARD: printf("_"); break;
                        case PAT_VAR:      printf("%s", fp->var_name); break;
                        case PAT_LITERAL_INT:   printf("%lld", (long long)fp->lit_value); break;
                        case PAT_LITERAL_FLOAT: printf("%g", fp->lit_value); break;
                        default: printf("_"); break;
                        }
                    }
                    break;
                }
            }
            printf(" -> ");
            ast_print(cl->body);
        }
        break;
    case AST_LAYOUT:
        printf("(layout %s", ast->layout.name);
        for (int i = 0; i < ast->layout.field_count; i++) {
            ASTLayoutField *f = &ast->layout.fields[i];
            if (f->is_array)
                printf(" [%s :: [%s %d]]", f->name,
                       f->array_elem ? f->array_elem : "?", f->array_size);
            else
                printf(" [%s :: %s]", f->name,
                       f->type_name ? f->type_name : "?");
        }
        if (ast->layout.packed) printf(" :packed True");
        if (ast->layout.align)  printf(" :align %d", ast->layout.align);
        printf(")");
        break;

    case AST_SET:
        printf("{");
        for (size_t i = 0; i < ast->set.element_count; i++) {
            if (i > 0) printf(" ");
            ast_print(ast->set.elements[i]);
        }
        printf("}");
        break;

    case AST_TYPE_SET:
        printf("(type %s {", ast->type_set.name ? ast->type_set.name : "?");
        for (size_t i = 0; i < ast->type_set.member_count; i++) {
            if (i > 0) printf(" ");
            ast_print(ast->type_set.members[i]);
        }
        printf("})");
        break;

    case AST_MAP:
        printf("{");
        for (size_t i = 0; i < ast->map.count; i++) {
            if (i > 0) printf(" ");
            ast_print(ast->map.keys[i]);
            printf(" -> ");
            ast_print(ast->map.vals[i]);
        }
        printf("}");
        break;

    case AST_DATA:
        printf("(data %s", ast->data.name);
        for (int i = 0; i < ast->data.constructor_count; i++) {
            if (i > 0) printf(" |");
            printf(" %s", ast->data.constructors[i].name);
            for (int j = 0; j < ast->data.constructors[i].field_count; j++)
                printf(" %s", ast->data.constructors[i].field_types[j]);
        }
        if (ast->data.deriving_count > 0) {
            printf(" deriving [");
            for (int i = 0; i < ast->data.deriving_count; i++) {
                if (i > 0) printf(" ");
                printf("%s", ast->data.deriving[i]);
            }
            printf("]");
        }
        printf(")");
        break;

    case AST_REFINEMENT:
        if (ast->refinement.name)
            printf("(type %s { %s ∈ %s | ",
                   ast->refinement.name,
                   ast->refinement.var  ? ast->refinement.var  : "?",
                   ast->refinement.base_type ? ast->refinement.base_type : "?");
        else
            printf("{ %s ∈ %s | ",
                   ast->refinement.var  ? ast->refinement.var  : "?",
                   ast->refinement.base_type ? ast->refinement.base_type : "?");
        ast_print(ast->refinement.predicate);
        if (ast->refinement.name) {
            printf(" }");
            if (ast->refinement.docstring)
                printf(" \"%s\"", ast->refinement.docstring);
            if (ast->refinement.alias_name)
                printf(" :alias %s", ast->refinement.alias_name);
            printf(")");
        } else {
            printf(" }");
        }
        break;

    case AST_CLASS:
        printf("(class ");
        for (int i = 0; i < ast->class_decl.superclass_count; i++) {
            if (i) printf(", ");
            printf("%s %s",
                   ast->class_decl.superclass_names[i] ? ast->class_decl.superclass_names[i] : "?",
                   ast->class_decl.superclass_type_vars[i] ? ast->class_decl.superclass_type_vars[i] : "?");
        }
        if (ast->class_decl.superclass_count > 0) printf(" => ");
        printf("%s %s where",
               ast->class_decl.name     ? ast->class_decl.name     : "?",
               ast->class_decl.type_var ? ast->class_decl.type_var : "?");
        for (int i = 0; i < ast->class_decl.method_count; i++)
            printf(" (%s) :: %s",
                   ast->class_decl.method_names[i]
                       ? ast->class_decl.method_names[i] : "?",
                   ast->class_decl.method_types[i]
                       ? ast->class_decl.method_types[i] : "?");
        printf(")");
        break;

    case AST_INSTANCE:
        printf("(instance %s %s where",
               ast->instance_decl.class_name
                   ? ast->instance_decl.class_name : "?",
               ast->instance_decl.type_name
                   ? ast->instance_decl.type_name  : "?");
        for (int i = 0; i < ast->instance_decl.method_count; i++) {
            printf("\n  (%s", ast->instance_decl.method_names[i]
                           ? ast->instance_decl.method_names[i] : "?");
            if (ast->instance_decl.method_bodies[i]) {
                printf(" = ");
                ast_print(ast->instance_decl.method_bodies[i]);
            }
            printf(")");
        }
        printf(")");
        break;
    }
}


/// Arbitrary-width integer type parsing

bool parse_int_type(const char *name, int line, int col,
                    int *out_width, bool *out_signed) {
    if (!name) return false;
    char prefix = name[0];
    if (prefix != 'I' && prefix != 'U') return false;

    const char *digits = name + 1;
    if (!digits[0]) return false;
    for (const char *p = digits; *p; p++)
        if (*p < '0' || *p > '9') return false;
    if (digits[0] == '0' && digits[1] != '\0') return false;

    int width = atoi(digits);
    if (width < 1) {
        compiler_error(line, col,
            "invalid integer type '%s': bit-width must be at least 1", name);
    } else if (width >= 65 && width <= 127) {
        compiler_error(line, col,
            "invalid integer type '%s': bit-widths 65–127 are not supported; "
            "valid widths are 1–64 and 128", name);
    } else if (width > 128) {
        compiler_error(line, col,
            "invalid integer type '%s': bit-width %d exceeds the maximum of 128",
            name, width);
    }
    *out_width  = width;
    *out_signed = (prefix == 'I');
    return true;
}

/// Lexer

void lexer_init(Lexer *lex, const char *source) {
    lex->source = source;
    lex->pos    = 0;
    lex->line   = 1;
    lex->column = 1;
}

static char peek(Lexer *lex) {
    return lex->source[lex->pos];
}

static char peek_ahead(Lexer *lex, int offset) {
    return lex->source[lex->pos + offset];
}

static char advance(Lexer *lex) {
    char c = lex->source[lex->pos++];
    if (c == '\n') { lex->line++; lex->column = 1; }
    else            lex->column++;
    return c;
}

static void skip_whitespace(Lexer *lex) {
    while (peek(lex) == ' '  || peek(lex) == '\t' ||
           peek(lex) == '\n' || peek(lex) == '\r')
        advance(lex);
}

static void skip_line_comment(Lexer *lex) {
    while (peek(lex) != '\n' && peek(lex) != '\0')
        advance(lex);
}

static bool is_digit(char c)     { return c >= '0' && c <= '9'; }

/* Strip underscores from a number string (digit grouping).
 * Returns a newly malloc'd string — caller must free. */
static char *strip_underscores(const char *s, size_t len) {
    char *out = malloc(len + 1);
    size_t j = 0;
    for (size_t i = 0; i < len; i++)
        if (s[i] != '_') out[j++] = s[i];
    out[j] = '\0';
    return out;
}

static bool is_hex_digit(char c) {
    return is_digit(c) || (c>='a'&&c<='f') || (c>='A'&&c<='F');
}

static int hex_value(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return 0;
}

static int control_caret_value(unsigned char c) {
    if (c >= 'a' && c <= 'z')
        c = (unsigned char)(c - 'a' + 'A');

    if (c >= '@' && c <= '_')
        return (int)(c - '@');

    if (c == '?')
        return 127;

    return -1;
}

static bool is_bare_control_literal_byte(unsigned char c) {
    if (c == '\0' || c == '\n' || c == '\r' || c == '\t')
        return false;

    return c < 0x20 || c == 0x7F;
}

static char *decode_string_literal(const char *start, size_t len) {
    char *out = malloc(len + 1);
    size_t w = 0;
    for (size_t r = 0; r < len; r++) {
        if (start[r] != '\\' || r + 1 >= len) {
            out[w++] = start[r];
            continue;
        }

        char esc = start[++r];
        switch (esc) {
        case 'n': out[w++] = '\n'; break;
        case 't': out[w++] = '\t'; break;
        case 'r': out[w++] = '\r'; break;
        case '\\': out[w++] = '\\'; break;
        case '"': out[w++] = '"'; break;
        case '\'': out[w++] = '\''; break;
        case '0': out[w++] = '\0'; break;
        case 'x':
            if (r + 2 < len &&
                is_hex_digit(start[r + 1]) &&
                is_hex_digit(start[r + 2])) {
                out[w++] = (char)((hex_value(start[r + 1]) << 4) |
                                  hex_value(start[r + 2]));
                r += 2;
            } else {
                out[w++] = '\\';
                out[w++] = esc;
            }
            break;
        default:
            out[w++] = esc;
            break;
        }
    }
    out[w] = '\0';
    return out;
}

/* A '.' is allowed INSIDE a symbol (for module-qualified access like M.phi
   or multi-part module names like Std.Math) but only when it is followed by
   a letter or digit – this prevents it from being mistaken for a decimal
   point in numeric literals, which are handled before symbols anyway. */
static bool is_symbol_start(unsigned char c) {
    return (c>='a'&&c<='z') || (c>='A'&&c<='Z') ||
           c=='-' || c=='+' || c=='*' || c=='/' ||
           c=='<' || c=='>' || c=='=' || c=='!' ||
           c=='?' || c=='_' || c==':' || c=='%' ||
           c=='^' || c=='~' || c=='|' || c=='$' ||
           c > 127;  // UTF-8 multi-byte sequences
}

static bool is_symbol_char(unsigned char c) {
    return is_symbol_start(c) || (c>='0'&&c<='9') || c=='.' || c=='\'';
}

/* When we are inside a symbol and see '.', only consume it if the next
   character is also a valid symbol character (letter/digit).  This avoids
   eating the '.' that belongs to ratio denominators or trailing punctuation. */
static bool is_symbol_dot_continuation(Lexer *lex) {
    unsigned char next = (unsigned char)lex->source[lex->pos + 1];
    return (next>='a'&&next<='z') || (next>='A'&&next<='Z') ||
           (next>='0'&&next<='9') || next=='_' || next > 127;
}

Token lexer_next_token(Lexer *lex) {
    Token tok = {0};

    skip_whitespace(lex);
    while (true) {
        /* A top-level `| ...` line is documentation/comment prose.  Keep
         * indented `|` tokens available for pattern guards. */
        if ((lex->pos == 0 || lex->source[lex->pos - 1] == '\n') &&
            peek(lex) == '|' &&
            (peek_ahead(lex, 1) == ' ' || peek_ahead(lex, 1) == '\t' ||
             peek_ahead(lex, 1) == '\r' || peek_ahead(lex, 1) == '\n' ||
             peek_ahead(lex, 1) == '\0')) {
            skip_line_comment(lex);
            skip_whitespace(lex);
            continue;
        }
        while (line_comment_marker_len_at(lex->source + lex->pos) > 0) {
            skip_line_comment(lex);
            skip_whitespace(lex);
        }

        DrawerSpan *drawer = drawer_map_lookup((int)lex->pos);
        if (!drawer)
            break;

        while ((int)lex->pos < drawer->close_end && peek(lex) != '\0')
            advance(lex);
        skip_whitespace(lex);
    }

    tok.line   = g_srcmap_abs_line > 0 ? g_srcmap_abs_line
                                       : lex->line + g_srcmap_line_bias;
    tok.column = lex->column + g_srcmap_col_bias;

    char c = peek(lex);
    unsigned char uc = (unsigned char)c;

    if (c == '\0') { tok.type = TOK_EOF; return tok; }

    if (is_bare_control_literal_byte(uc)) {
        advance(lex);
        tok.value = malloc(2);
        tok.value[0] = (char)uc;
        tok.value[1] = '\0';
        tok.type = TOK_CHAR;
        return tok;
    }

    // #line N COL directive (emitted by wisp, maps transformed pos back to original)
    if (c == '(' && peek_ahead(lex, 1) == '#' &&
        peek_ahead(lex, 2) == 'l' && peek_ahead(lex, 3) == 'i' &&
        peek_ahead(lex, 4) == 'n' && peek_ahead(lex, 5) == 'e' &&
        peek_ahead(lex, 6) == ' ') {
        advance(lex); advance(lex); // skip '(' '#'
        /* skip "line " */
        while (peek(lex) != ' ' && peek(lex) != '\0') advance(lex);
        advance(lex); // skip space
        /* read line number */
        size_t nstart = lex->pos;
        while (is_digit(peek(lex))) advance(lex);
        /* This directive is on the parser's OOM-sensitive path.  Parse the
         * decimal digits in place instead of allocating a temporary string;
         * otherwise an injected allocation failure reaches atoi(NULL). */
        int orig_line = 0;
        for (size_t i = nstart; i < lex->pos; i++) {
            int digit = lex->source[i] - '0';
            if (orig_line > (INT32_MAX - digit) / 10) {
                orig_line = INT32_MAX;
                break;
            }
            orig_line = orig_line * 10 + digit;
        }
        /* read col (currently unused but consumed) */
        advance(lex); // skip space
        while (is_digit(peek(lex))) advance(lex);
        /* consume closing ')' */
        while (peek(lex) != ')' && peek(lex) != '\0') advance(lex);
        if (peek(lex) == ')') advance(lex);
        /* store absolute original line; tok.line will use it directly */
        g_srcmap_abs_line  = orig_line;
        g_srcmap_line_bias = 0;
        return lexer_next_token(lex);
    }

    // Feature directives: #+ and #---
    if (c == '#') {
        /* Preserve the conventional Scheme boolean spellings alongside
         * Monad's `True`/`False` literals. */
        if ((peek_ahead(lex, 1) == 't' || peek_ahead(lex, 1) == 'f') &&
            !is_symbol_char(peek_ahead(lex, 2))) {
            bool truth = peek_ahead(lex, 1) == 't';
            advance(lex); advance(lex);
            tok.type = TOK_SYMBOL;
            tok.value = my_strdup(truth ? "True" : "False");
            return tok;
        }
        /* Scheme/Guile-compatible character literals.  The migrated Glemax
         * sources and tests use both #\a and named controls such as
         * #\space/#\newline; keep these as native AST_CHAR values so they
         * retain Monad's Char type instead of becoming symbols. */
        if (peek_ahead(lex, 1) == '\\') {
            advance(lex); advance(lex);
            size_t start = lex->pos;
            while (is_symbol_char(peek(lex))) advance(lex);
            size_t length = lex->pos - start;
            char name[32] = {0};
            if (length >= sizeof(name)) length = sizeof(name) - 1;
            memcpy(name, lex->source + start, length);
            unsigned char value = 0;
            if (length == 1) value = (unsigned char)name[0];
            else if (strcmp(name, "space") == 0) value = ' ';
            else if (strcmp(name, "newline") == 0) value = '\n';
            else if (strcmp(name, "tab") == 0) value = '\t';
            else if (strcmp(name, "return") == 0) value = '\r';
            else if (strcmp(name, "backspace") == 0) value = '\b';
            else if (strcmp(name, "escape") == 0) value = 27;
            else {
                READER_ERROR(tok.line, tok.column,
                             "invalid character literal #\\%s", name);
                value = 0;
            }
            tok.value = malloc(2);
            tok.value[0] = (char)value;
            tok.value[1] = '\0';
            tok.type = TOK_CHAR;
            return tok;
        }
        if (peek_ahead(lex, 1) == '+') {
            advance(lex); // skip '#'
            advance(lex); // skip '+'
            tok.type = TOK_FEATURE_BEGIN;
            return tok;
        }
        if (peek_ahead(lex, 1) == '-' && peek_ahead(lex, 2) == '-' &&
            peek_ahead(lex, 3) == '-') {
            advance(lex); // skip '#'
            advance(lex); // skip '-'
            advance(lex); // skip '-'
            advance(lex); // skip '-'
            tok.type = TOK_FEATURE_END;
            return tok;
        }
    }

    // -| comment
    if (c == '-' && peek_ahead(lex, 1) == '|') {
        int cur_pos = (int)lex->pos;
        CommentSpan *span = comment_map_lookup(cur_pos);
        if (span) {
            if (span->close_pos >= 0) {
                /* Block comment — skip to after |- */
                while ((int)lex->pos < span->close_pos + 2)
                    advance(lex);
            } else {
                /* Paragraph comment — skip to para_end */
                while ((int)lex->pos < span->para_end)
                    advance(lex);
            }
            /* Tail-recurse: get next real token */
            return lexer_next_token(lex);
        }
    }

    // Arrow  ->
    if (c == '-' && peek_ahead(lex, 1) == '>') {
        advance(lex); advance(lex);
        tok.type  = TOK_ARROW;
        tok.value = my_strdup("->");
        return tok;
    }

    // Compact effect arrow: -e->, -io.read->. The token stores only the
    // label; the surrounding punctuation is syntax, not effect identity.
    if (c == '-') {
        size_t start = lex->pos + 1;
        size_t at = start;
        while (lex->source[at] &&
               !(lex->source[at] == '-' && lex->source[at + 1] == '>') &&
               (isalnum((unsigned char)lex->source[at]) ||
                lex->source[at] == '_' || lex->source[at] == '.' ||
                lex->source[at] == '-'))
            at++;
        if (at > start && lex->source[at] == '-' &&
                lex->source[at + 1] == '>') {
            advance(lex);
            while (lex->pos < at) advance(lex);
            tok.value = my_strndup(lex->source + start, at - start);
            size_t effect_len = strlen(tok.value);
            if (effect_len > 1 && tok.value[effect_len - 1] == 'e' &&
                strchr(tok.value, '.') != NULL)
                tok.value[effect_len - 1] = '\0';
            advance(lex); advance(lex);
            tok.type = TOK_EFFECT_ARROW;
            return tok;
        }
    }

    // Keyword :name  (colon NOT followed by another colon)
    if (c == ':' && peek_ahead(lex, 1) != ':' && peek_ahead(lex, 1) != '\0' &&
        is_symbol_start(peek_ahead(lex, 1))) {

        advance(lex); // skip ':'
        size_t start = lex->pos;
        while (is_symbol_char(peek(lex))) advance(lex);
        tok.value = my_strndup(lex->source + start, lex->pos - start);
        tok.type  = TOK_KEYWORD;
        return tok;
    }

    // Bare single colon — used as a type separator.  Accept adjacent spelling
    // (`x: Bool`) as well as the spaced form (`x : Bool`); only `::` remains
    // part of a signature token and keyword forms such as `:doc` are handled
    // above.
    if (c == ':' && peek_ahead(lex, 1) != ':') {
        advance(lex);
        tok.type  = TOK_COLON;
        tok.value = my_strdup(":");
        return tok;
    }

    if (c == '(') { advance(lex); tok.type = TOK_LPAREN;   return tok; }
    if (c == ')') { advance(lex); tok.type = TOK_RPAREN;   return tok; }
    if (c == '[') { advance(lex); tok.type = TOK_LBRACKET; return tok; }
    if (c == ']') { advance(lex); tok.type = TOK_RBRACKET; return tok; }
    if (c == '#' && peek_ahead(lex, 1) == '{') {
        advance(lex); advance(lex);
        tok.type = TOK_HASH_LBRACE;
        return tok;
    }
    if (c == '{') { advance(lex); tok.type = TOK_LBRACE;   return tok; }
    if (c == '}') { advance(lex); tok.type = TOK_RBRACE;   return tok; }
    if (c == ',') { advance(lex); tok.type = TOK_SYMBOL; tok.value = my_strdup(","); return tok; }
    if (c == '|' && peek_ahead(lex, 1) == '-') {
        /* Stray |- closer — already consumed as part of a comment span,
         * but if we somehow reach it, skip it silently */
        advance(lex); advance(lex);
        return lexer_next_token(lex);
    }

///// Character literal or quote

    if (c == '\'') {
        size_t src_len = strlen(lex->source);
        size_t lit_pos = lex->pos + 1;
        unsigned char ch = 0;
        size_t close_pos = 0;
        bool is_char_literal = false;

        if (lit_pos < src_len) {
            unsigned char next = (unsigned char)lex->source[lit_pos];

            if (next == '\\') {
                size_t esc_pos = lit_pos + 1;
                if (esc_pos < src_len && lex->source[esc_pos] == 'x') {
                    if (esc_pos + 3 < src_len &&
                        is_hex_digit(lex->source[esc_pos + 1]) &&
                        is_hex_digit(lex->source[esc_pos + 2]) &&
                        lex->source[esc_pos + 3] == '\'') {
                        ch = (unsigned char)((hex_value(lex->source[esc_pos + 1]) << 4) |
                                             hex_value(lex->source[esc_pos + 2]));
                        close_pos = esc_pos + 3;
                        is_char_literal = true;
                    } else {
                        READER_ERROR(lex->line, lex->column,
                                     "invalid hex character literal");
                    }
                } else if (esc_pos + 1 < src_len &&
                           lex->source[esc_pos + 1] == '\'') {
                    ch = (unsigned char)lex->source[esc_pos];
                    switch (ch) {
                    case 'n': ch = '\n'; break;
                    case 't': ch = '\t'; break;
                    case 'r': ch = '\r'; break;
                    case 'v': ch = '\v'; break;
                    case 'f': ch = '\f'; break;
                    case '\\': ch = '\\'; break;
                    case '\'': ch = '\''; break;
                    case '0': ch = '\0'; break;
                    default: break;
                    }
                    close_pos = esc_pos + 1;
                    is_char_literal = true;
                } else {
                    READER_ERROR(lex->line, lex->column,
                                 "invalid character escape");
                }
            } else if (next == '^' &&
                       lit_pos + 2 < src_len &&
                       lex->source[lit_pos + 2] == '\'') {
                int cv = control_caret_value((unsigned char)lex->source[lit_pos + 1]);
                if (cv < 0) {
                    READER_ERROR(lex->line, lex->column,
                                 "invalid caret control character literal");
                }
                ch = (unsigned char)cv;
                close_pos = lit_pos + 2;
                is_char_literal = true;
            } else if (next == '^' &&
                       lit_pos + 2 < src_len &&
                       lex->source[lit_pos + 2] == '\'') {
                int cv = control_caret_value((unsigned char)lex->source[lit_pos + 1]);
                if (cv < 0) {
                    READER_ERROR(lex->line, lex->column,
                                 "invalid caret control character literal");
                }
                ch = (unsigned char)cv;
                close_pos = lit_pos + 2;
                is_char_literal = true;
            } else if (next != '\'' && next != '\0' &&
                       next != '\n' && next != '\r' &&
                       lit_pos + 1 < src_len &&
                       lex->source[lit_pos + 1] == '\'') {
                ch = next;
                close_pos = lit_pos + 1;
                is_char_literal = true;
            }
        }

        if (is_char_literal) {
            while (lex->pos <= close_pos) advance(lex);
            tok.value    = malloc(2);
            tok.value[0] = (char)ch;
            tok.value[1] = '\0';
            tok.type     = TOK_CHAR;
            return tok;
        }

        advance(lex);
        tok.type = TOK_QUOTE;
        return tok;
    }

    // String
    if (c == '"') {
        int string_line = lex->line;
        int string_column = lex->column;
        advance(lex);
        size_t start = lex->pos;
        while (peek(lex) != '"' && peek(lex) != '\0') {
            if (peek(lex) == '\\') advance(lex);
            advance(lex);
        }
        if (peek(lex) == '\0') {
            READER_ERROR(string_line, string_column,
                         "unterminated string literal\n"
                         "  - Hint: close the string with a double quote before the end of the file");
        }
        tok.value = decode_string_literal(lex->source + start, lex->pos - start);
        advance(lex);
        tok.type  = TOK_STRING;
        return tok;
    }

    // Hex / Binary / Octal
    if (c == '0' && (peek_ahead(lex,1)=='x'||peek_ahead(lex,1)=='X')) {
        size_t start = lex->pos;
        advance(lex); advance(lex);
        while (is_hex_digit(peek(lex))) advance(lex);
        tok.value = my_strndup(lex->source+start, lex->pos-start);
        tok.type  = TOK_NUMBER; return tok;
    }
    if (c == '0' && (peek_ahead(lex,1)=='b'||peek_ahead(lex,1)=='B')) {
        size_t start = lex->pos;
        advance(lex); advance(lex);
        while (peek(lex)=='0'||peek(lex)=='1') advance(lex);
        tok.value = my_strndup(lex->source+start, lex->pos-start);
        tok.type  = TOK_NUMBER; return tok;
    }
    if (c == '0' && (peek_ahead(lex,1)=='o'||peek_ahead(lex,1)=='O')) {
        size_t start = lex->pos;
        advance(lex); advance(lex);
        while (peek(lex)>='0'&&peek(lex)<='7') advance(lex);
        tok.value = my_strndup(lex->source+start, lex->pos-start);
        tok.type  = TOK_NUMBER; return tok;
    }

    // Negative number  (but not standalone '-' which is a symbol)
    if (c == '-' && is_digit(peek_ahead(lex, 1))) {
        size_t start = lex->pos;
        advance(lex);
        while (is_digit(peek(lex)) || peek(lex) == '_' ||
              (peek(lex) == '.' && peek_ahead(lex, 1) != '.')) advance(lex);
        if (peek(lex) == 'e' && (is_digit(peek_ahead(lex, 1)) ||
            peek_ahead(lex, 1) == '+' || peek_ahead(lex, 1) == '-')) {
            advance(lex); // consume 'e'
            if (peek(lex) == '+' || peek(lex) == '-') advance(lex);
            while (is_digit(peek(lex)) || peek(lex) == '_') advance(lex);
        }
        /* Percentage sugar: -33% -> -33/100 */
        if (peek(lex) == '%') {
            advance(lex); // consume '%'
            char *raw = my_strndup(lex->source+start, lex->pos-1-start);
            char *clean = strip_underscores(raw, strlen(raw));
            free(raw);
            char buf[128];
            snprintf(buf, sizeof(buf), "%s/100", clean);
            free(clean);
            tok.value = my_strdup(buf);
            tok.type  = TOK_NUMBER; return tok;
        }
        char *raw = my_strndup(lex->source+start, lex->pos-start);
        tok.value = strip_underscores(raw, strlen(raw));
        free(raw);
        tok.type  = TOK_NUMBER; return tok;
    }


    // .. range operator, must be checked before '.' in numbers
    if (c == '.' && peek_ahead(lex, 1) == '.') {
        advance(lex); advance(lex);
        tok.type  = TOK_DOTDOT;
        tok.value = my_strdup("..");
        return tok;
    }

    // Standalone . for rest params and plain doc punctuation.
    if (c == '.' &&
        (peek_ahead(lex, 1) == ' '  ||
         peek_ahead(lex, 1) == '\t' ||
         peek_ahead(lex, 1) == '\n' ||
         peek_ahead(lex, 1) == '\r' ||
         peek_ahead(lex, 1) == '\0' ||
         peek_ahead(lex, 1) == ')'  ||
         peek_ahead(lex, 1) == ']'  ||
         peek_ahead(lex, 1) == '}')) {
        advance(lex);
        tok.type  = TOK_SYMBOL;
        tok.value = my_strdup(".");
        return tok;
    }

    // Postfix dot access: .fieldname (after a closing paren or bracket)
    if (c == '.') {
        char after = peek_ahead(lex, 1);
        if ((after>='a'&&after<='z') || (after>='A'&&after<='Z') || after=='_') {
            advance(lex); // consume '.'
            size_t start = lex->pos;
            while (true) {
                char nc = peek(lex);
                if (nc == '\0' || nc == '.') break;
                if (is_symbol_char(nc)) {
                    advance(lex);
                } else break;
            }
            tok.type  = TOK_DOT;
            tok.value = my_strndup(lex->source + start, lex->pos - start);
            return tok;
        }
    }

    // Decimal number  (also handles NrDIGITS radix literals and _ grouping)
    if (is_digit(c)) {
        size_t start = lex->pos;
        while (is_digit(peek(lex)) || peek(lex) == '_') advance(lex);

        /* Radix literal: <base>r<digits>  e.g. 16rFF  2r1010  8r77 */
        if (peek(lex) == 'r') {
            /* extract base string, strip underscores */
            char *base_raw = my_strndup(lex->source + start, lex->pos - start);
            char *base_clean = strip_underscores(base_raw, strlen(base_raw));
            free(base_raw);
            int radix = atoi(base_clean);
            free(base_clean);
            if (radix < 2 || radix > 36)
                READER_ERROR(lex->line, lex->column,
                             "radix %d out of range (must be 2–36)", radix);
            advance(lex); /* consume 'r' */
            size_t digit_start = lex->pos;
            while (is_hex_digit(peek(lex)) || peek(lex) == '_') advance(lex);
            if (lex->pos == digit_start)
                READER_ERROR(lex->line, lex->column,
                             "expected digits after radix prefix '%dr'", radix);
            char *digits_raw = my_strndup(lex->source + digit_start,
                                          lex->pos - digit_start);
            char *digits = strip_underscores(digits_raw, strlen(digits_raw));
            free(digits_raw);
            /* convert to decimal string for the rest of the pipeline */
            uint64_t val = strtoull(digits, NULL, radix);
            free(digits);
            char buf[32];
            snprintf(buf, sizeof(buf), "%llu", (unsigned long long)val);
            /* store original notation as literal_str via tok.value;
             * parse_number_str will see a plain decimal and work correctly.
             * We embed the original as a comment prefix so set_raw_int works. */
            tok.value    = my_strdup(buf);
            tok.type     = TOK_NUMBER;
            return tok;
        }

        /* Floating point / ratio / plain integer */
        if (peek(lex) == '.' && peek_ahead(lex, 1) != '.') {
            advance(lex); /* consume '.' */
            while (is_digit(peek(lex)) || peek(lex) == '_') advance(lex);

            /* Periodic decimal sugar: A.B(C) -> ratio at compile time
             * Formula: numerator   = ABC - AB  (digits without dot, minus non-repeating part)
             *          denominator = 999...000  (len(C) nines, len(B) zeros)
             * Examples: 0.(3) -> 1/3,  1.08(3) -> 13/120,  0.(142857) -> 1/7  */
            if (peek(lex) == '(') {
                /* Extract the digits we have so far (the A.B part) */
                char *raw_so_far = my_strndup(lex->source + start, lex->pos - start);
                char *clean_so_far = strip_underscores(raw_so_far, strlen(raw_so_far));
                free(raw_so_far);

                /* Find the dot to split A and B */
                char *dot_pos = strchr(clean_so_far, '.');
                char *int_part_str;   /* A */
                char *dec_part_str;   /* B (non-repeating decimal digits) */
                if (dot_pos) {
                    int_part_str = my_strndup(clean_so_far, dot_pos - clean_so_far);
                    dec_part_str = my_strdup(dot_pos + 1);
                } else {
                    int_part_str = my_strdup(clean_so_far);
                    dec_part_str = my_strdup("");
                }
                free(clean_so_far);

                advance(lex); /* consume '(' */

                /* Collect repeating block digits until ')' */
                size_t rep_start = lex->pos;
                while (is_digit(peek(lex)) || peek(lex) == '_') advance(lex);
                if (peek(lex) != ')') {
                    free(int_part_str); free(dec_part_str);
                    READER_ERROR(lex->line, lex->column,
                                 "Expected ')' to close periodic decimal repeating block");
                }
                char *rep_raw = my_strndup(lex->source + rep_start, lex->pos - rep_start);
                char *rep_str = strip_underscores(rep_raw, strlen(rep_raw));
                free(rep_raw);
                advance(lex); /* consume ')' */

                if (rep_str[0] == '\0') {
                    free(int_part_str); free(dec_part_str); free(rep_str);
                    READER_ERROR(lex->line, lex->column,
                                 "Periodic decimal repeating block cannot be empty");
                }

                /* Build AB string (integer digits + non-repeating decimals, no dot) */
                char ab_str[256];
                snprintf(ab_str, sizeof(ab_str), "%s%s", int_part_str, dec_part_str);

                /* Build ABC string (AB + repeating block) */
                char abc_str[512];
                snprintf(abc_str, sizeof(abc_str), "%s%s", ab_str, rep_str);

                long long ab  = atoll(ab_str);
                long long abc = atoll(abc_str);

                int len_b = (int)strlen(dec_part_str);
                int len_c = (int)strlen(rep_str);

                free(int_part_str); free(dec_part_str); free(rep_str);

                /* denominator = 10^len_b * (10^len_c - 1)
                 * = len_c nines followed by len_b zeros              */
                long long nines = 0;
                for (int _i = 0; _i < len_c; _i++) nines = nines * 10 + 9;
                long long zeros = 1;
                for (int _i = 0; _i < len_b; _i++) zeros *= 10;

                long long numerator   = abc - ab;
                long long denominator = nines * zeros;

                /* Build ratio string for the normal ratio parser path below */
                char ratio_buf[128];
                snprintf(ratio_buf, sizeof(ratio_buf), "%lld/%lld", numerator, denominator);
                tok.value = my_strdup(ratio_buf);
                tok.type  = TOK_NUMBER;
                return tok;
            }
        }
        if (peek(lex) == '/') {
            advance(lex); /* consume '/' */
            if (!is_digit(peek(lex))) {
                fprintf(stderr, "Invalid ratio: missing denominator\n");
                exit(1);
            }
            while (is_digit(peek(lex)) || peek(lex) == '_') advance(lex);
        } else if (peek(lex) == 'e' && (is_digit(peek_ahead(lex, 1)) ||
                   peek_ahead(lex, 1) == '+' || peek_ahead(lex, 1) == '-')) {
            advance(lex); /* consume 'e' */
            if (peek(lex) == '+' || peek(lex) == '-') advance(lex);
            while (is_digit(peek(lex)) || peek(lex) == '_') advance(lex);
        }
        /* Percentage sugar: 33% -> 33/100, 12.5% -> 125/1000 */
        if (peek(lex) == '%') {
            advance(lex); // consume '%'
            char *raw = my_strndup(lex->source + start, lex->pos - 1 - start);
            char *clean = strip_underscores(raw, strlen(raw));
            free(raw);
            /* If it contains a decimal point, convert to integer ratio.
             * e.g. 12.5% -> 125/1000, 0.5% -> 5/1000               */
            char *dot = strchr(clean, '.');
            if (dot) {
                int decimal_places = (int)strlen(dot + 1);
                /* Build denominator: 100 * 10^decimal_places         */
                long long denom = 100;
                for (int _i = 0; _i < decimal_places; _i++) denom *= 10;
                /* Build numerator: digits without the dot            */
                char nodot[128];
                size_t pre = dot - clean;
                memcpy(nodot, clean, pre);
                strcpy(nodot + pre, dot + 1);
                long long numer = atoll(nodot);
                char buf[128];
                snprintf(buf, sizeof(buf), "%lld/%lld", numer, denom);
                free(clean);
                tok.value = my_strdup(buf);
            } else {
                char buf[128];
                snprintf(buf, sizeof(buf), "%s/100", clean);
                free(clean);
                tok.value = my_strdup(buf);
            }
            tok.type = TOK_NUMBER; return tok;
        }
        char *raw = my_strndup(lex->source + start, lex->pos - start);
        tok.value = strip_underscores(raw, strlen(raw));
        free(raw);
        tok.type  = TOK_NUMBER;
        return tok;
    }

    // && — surface alias for Core's short-circuit `and`. Keep single &
    // available for address-of and bitwise-and handling below.
    if (c == '&' && peek_ahead(lex, 1) == '&') {
        advance(lex);
        advance(lex);
        tok.type  = TOK_SYMBOL;
        tok.value = my_strdup("and");
        return tok;
    }

    // & prefix — address-of reader macro
    if (c == '&') {
        advance(lex);
        tok.type  = TOK_SYMBOL;
        tok.value = my_strdup("&");
        return tok;
    }

    // λ (or ASCII \) — pure lambda calculus literal.
    // Syntax: λx.body / \x.body, with identical parsing thereafter.
    if (c == '\\' ||
        ((unsigned char)c == 0xCE &&
         (unsigned char)lex->source[lex->pos + 1] == 0xBB)) {
        bool ascii_lambda = c == '\\';
        advance(lex);
        if (!ascii_lambda) advance(lex); // consume λ's second UTF-8 byte

        skip_whitespace(lex);

        if (!is_symbol_start((unsigned char)peek(lex))) {
            READER_ERROR(lex->line, lex->column,
                         "expected parameter name after λ");
        }

        // Collect up to 32 space-separated param names
        char *param_names[32];
        int param_count = 0;
        while (param_count < 32) {
            size_t start = lex->pos;
            while (peek(lex) != '.' && peek(lex) != ' ' &&
                   peek(lex) != '\t' && peek(lex) != '\n' &&
                   peek(lex) != '\0' &&
                   is_symbol_char((unsigned char)peek(lex))) advance(lex);
            param_names[param_count] = my_strndup(lex->source + start, lex->pos - start);
            param_count++;

            skip_whitespace(lex);

            /* Typed abstraction sugar: λx : T. body.  Keep the annotation in
             * the token payload; parse_expr_base installs it on ASTParam. */
            if (peek(lex) == ':') {
                advance(lex);
                skip_whitespace(lex);
                size_t type_start = lex->pos;
                while (peek(lex) != '.' && peek(lex) != ' ' &&
                       peek(lex) != '\t' && peek(lex) != '\n' &&
                       peek(lex) != '\0' &&
                       is_symbol_char((unsigned char)peek(lex)))
                    advance(lex);
                if (lex->pos == type_start) {
                    for (int i = 0; i < param_count; i++) free(param_names[i]);
                    READER_ERROR(lex->line, lex->column,
                                 "expected type after ':' in λ parameter");
                }
                char *type_name = my_strndup(
                    lex->source + type_start, lex->pos - type_start);
                size_t combined_len = strlen(param_names[param_count - 1]) +
                                      strlen(type_name) + 2;
                char *combined = malloc(combined_len);
                snprintf(combined, combined_len, "%s:%s",
                         param_names[param_count - 1], type_name);
                free(param_names[param_count - 1]);
                free(type_name);
                param_names[param_count - 1] = combined;
                skip_whitespace(lex);
                if (peek(lex) != '.') {
                    for (int i = 0; i < param_count; i++) free(param_names[i]);
                    READER_ERROR(lex->line, lex->column,
                                 "expected '.' after typed λ parameter");
                }
                break;
            }

            // Skip wisp #line directives that may appear between λ params
            while (peek(lex) == '(' &&
                   strncmp(lex->source + lex->pos, "(#line", 6) == 0) {
                while (peek(lex) != ')' && peek(lex) != '\0')
                    advance(lex);
                if (peek(lex) == ')') advance(lex);
                skip_whitespace(lex);
            }

            // Also skip line comments between lambda parameters.
            while (line_comment_marker_len_at(lex->source + lex->pos) > 0) {
                skip_line_comment(lex);
                skip_whitespace(lex);
                while (peek(lex) == '(' &&
                       strncmp(lex->source + lex->pos, "(#line", 6) == 0) {
                    while (peek(lex) != ')' && peek(lex) != '\0')
                        advance(lex);
                    if (peek(lex) == ')') advance(lex);
                    skip_whitespace(lex);
                }
            }

            if (peek(lex) == '.')
                break;

            if (!is_symbol_start((unsigned char)peek(lex))) {
                for (int i = 0; i < param_count; i++) free(param_names[i]);
                READER_ERROR(lex->line, lex->column,
                             "expected '.' or another parameter after λ parameter name");
            }
        }
        advance(lex); // consume '.'

        // Join param names with space separator
        size_t total = 0;
        for (int i = 0; i < param_count; i++)
            total += strlen(param_names[i]) + 1;
        char *joined = malloc(total ? total : 1);
        joined[0] = '\0';
        for (int i = 0; i < param_count; i++) {
            if (i > 0) strcat(joined, " ");
            strcat(joined, param_names[i]);
            free(param_names[i]);
        }

        tok.type  = (TokenType)TOK_LAMBDA_LIT;
        tok.value = joined;
        return tok;
    }

    // Corner-bracket quasiquote sugar
    // U+231C  ⌜  E2 8C 9C  -> TOK_QUASI_OPEN
    // U+231D  ⌝  E2 8C 9D  -> TOK_QUASI_CLOSE
    // U+231E  ⌞  E2 8C 9E  -> TOK_UNQUOTE_OPEN
    // U+231F  ⌟  E2 8C 9F  -> TOK_UNQUOTE_CLOSE
    if ((unsigned char)c == 0xE2 &&
        (unsigned char)lex->source[lex->pos + 1] == 0x8C) {
        unsigned char third = (unsigned char)lex->source[lex->pos + 2];
        if (third == 0x9C || third == 0x9D ||
            third == 0x9E || third == 0x9F) {
            advance(lex); advance(lex); advance(lex);
            if      (third == 0x9C) tok.type = TOK_QUASI_OPEN;
            else if (third == 0x9D) tok.type = TOK_QUASI_CLOSE;
            else if (third == 0x9E) tok.type = TOK_UNQUOTE_OPEN;
            else                    tok.type = TOK_UNQUOTE_CLOSE;
            return tok;
        }
    }

    // Path literal  — /abs/path  ~/home/path  ./rel  ../parent/path
    // Detected before the symbol branch so the lexer consumes the full path.
    // Rules:
    //   /X    — absolute path: '/' followed by letter, digit, '_', or '.'
    //   ~/    — home-relative path
    //   ./    — current-directory-relative path
    //   ../   — parent-directory-relative path
    // We do NOT treat bare '/' as a path (it's the division operator).
    {
        bool is_path = false;
        if (c == '/' && (is_digit((unsigned char)peek_ahead(lex, 1)) ||
                         ((unsigned char)peek_ahead(lex, 1) >= 'a' && (unsigned char)peek_ahead(lex, 1) <= 'z') ||
                         ((unsigned char)peek_ahead(lex, 1) >= 'A' && (unsigned char)peek_ahead(lex, 1) <= 'Z') ||
                         peek_ahead(lex, 1) == '_' || peek_ahead(lex, 1) == '.')) {
            is_path = true;
        }
        if (c == '~' && peek_ahead(lex, 1) == '/') {
            is_path = true;
        }
        if (c == '.' && peek_ahead(lex, 1) == '/') {
            is_path = true;
        }
        if (c == '.' && peek_ahead(lex, 1) == '.' && peek_ahead(lex, 2) == '/') {
            is_path = true;
        }
        if (is_path) {
            size_t start = lex->pos;
            // Consume all valid path characters:
            // alpha, digit, '/', '.', '-', '_', '~', '+', '@', '%', '=', ':'
            while (true) {
                char nc = peek(lex);
                if (nc == '\0' || nc == ' ' || nc == '\t' || nc == '\n' ||
                    nc == '\r' || nc == ')' || nc == '(' || nc == ']'  ||
                    nc == '[' || nc == '}' || nc == '{' || nc == '"'   ||
                    nc == ';') break;
                // Allow only path-legal characters
                if ((nc >= 'a' && nc <= 'z') || (nc >= 'A' && nc <= 'Z') ||
                    (nc >= '0' && nc <= '9') ||
                    nc == '/' || nc == '.' || nc == '-' || nc == '_' ||
                    nc == '~' || nc == '+' || nc == '@' || nc == '%' ||
                    nc == '=' || nc == ':') {
                    advance(lex);
                } else {
                    break;
                }
            }
            tok.value = my_strndup(lex->source + start, lex->pos - start);
            tok.type  = TOK_PATH;
            return tok;
        }
    }

    // Symbol  (letters, operator chars, digits mid-token, and '.' mid-token)
    if (is_symbol_start((unsigned char)c)) {
        size_t start = lex->pos;
        advance(lex); // consume the first character

        /* If it's a multi-byte char, consume the remaining bytes of this
           codepoint, then fall through to the main loop so ASCII
           continuations (e.g., π/2) are part of the same symbol.  The main
           loop stops at the next multi-byte char (e.g., ² after x), so
           superscript handling is preserved. */
        if ((unsigned char)c > 127) {
            if (((unsigned char)c & 0xE0) == 0xC0) { advance(lex); }
            else if (((unsigned char)c & 0xF0) == 0xE0) { advance(lex); advance(lex); }
            else if (((unsigned char)c & 0xF8) == 0xF0) { advance(lex); advance(lex); advance(lex); }
        }

        /* Continue consuming symbol characters.  For '.', only consume it
           when it is followed by a letter/digit (module-access dot), not
           when it might be trailing punctuation. */
        while (true) {
            char nc = peek(lex);
            if (nc == '\0') break;

            /* Break on multi-byte UTF-8 characters so they get lexed as standalone tokens (like superscripts) */
            if ((unsigned char)nc > 127) break;

            if (nc == '.') {
                if (is_symbol_dot_continuation(lex)) {
                    advance(lex);
                    continue;
                }
                break;
            }

            if (is_symbol_char(nc)) {
                advance(lex);
            } else {
                break;
            }
        }

        tok.value = my_strndup(lex->source+start, lex->pos-start);
        tok.type  = TOK_SYMBOL; return tok;
    }

    READER_ERROR(lex->line, lex->column, "unexpected character '%c'", c);
}

/// Parser

static void parser_init(Parser *p, Lexer *lex) {
    p->lexer   = lex;
    p->current = lexer_next_token(lex);
}

static bool parser_current_is_line_directive(Parser *p) {
    if (!p || p->current.type != TOK_LPAREN)
        return false;

    Lexer peek = *p->lexer;
    Token tok = lexer_next_token(&peek);
    bool result =
        tok.type == TOK_SYMBOL &&
        tok.value &&
        strcmp(tok.value, "#line") == 0;

    free(tok.value);
    return result;
}

static void parser_skip_line_directive(Parser *p) {
    if (!p || p->current.type != TOK_LPAREN)
        return;

    int depth = 1;
    p->current = lexer_next_token(p->lexer);

    while (depth > 0 && p->current.type != TOK_EOF) {
        if (p->current.type == TOK_LPAREN)
            depth++;
        else if (p->current.type == TOK_RPAREN)
            depth--;

        p->current = lexer_next_token(p->lexer);
    }
}

static bool parser_layout_current_is_boundary(Parser *p) {
    if (!p)
        return true;

    while (parser_current_is_line_directive(p))
        parser_skip_line_directive(p);

    if (p->current.type == TOK_EOF ||
        p->current.type == TOK_RPAREN ||
        p->current.type == TOK_KEYWORD)
        return true;

    if (p->current.type == TOK_SYMBOL && p->current.value &&
        strcmp(p->current.value, "where") == 0)
        return true;

    /* A bracket starts a field declaration even when its separator is
     * malformed.  Treat it as a boundary so the layout parser can issue the
     * precise field diagnostic instead of skipping the whole bracket as
     * documentation. */
    if (p->current.type == TOK_LBRACKET)
        return true;

    return false;
}

static void parser_skip_layout_item(Parser *p) {
    if (!p || p->current.type == TOK_EOF)
        return;

    if (parser_current_is_line_directive(p)) {
        parser_skip_line_directive(p);
        return;
    }

    if (p->current.type == TOK_LPAREN ||
        p->current.type == TOK_LBRACKET ||
        p->current.type == TOK_LBRACE ||
        p->current.type == TOK_HASH_LBRACE) {
        int depth = 1;
        p->current = lexer_next_token(p->lexer);

        while (depth > 0 && p->current.type != TOK_EOF) {
            if (p->current.type == TOK_LPAREN ||
                p->current.type == TOK_LBRACKET ||
                p->current.type == TOK_LBRACE ||
                p->current.type == TOK_HASH_LBRACE) {
                depth++;
            } else if (p->current.type == TOK_RPAREN ||
                       p->current.type == TOK_RBRACKET ||
                       p->current.type == TOK_RBRACE) {
                depth--;
            }

            p->current = lexer_next_token(p->lexer);
        }

        return;
    }

    p->current = lexer_next_token(p->lexer);
}

static void parser_skip_layout_until_boundary(Parser *p) {
    while (!parser_layout_current_is_boundary(p))
        parser_skip_layout_item(p);
}

static const char *parser_layout_doc_token_fragment(Token *tok) {
    if (!tok)
        return NULL;
    if (tok->value)
        return tok->value;

    switch (tok->type) {
    case TOK_ARROW:    return "->";
    case TOK_LPAREN:   return "(";
    case TOK_RPAREN:   return ")";
    case TOK_LBRACKET: return "[";
    case TOK_RBRACKET: return "]";
    case TOK_LBRACE:   return "{";
    case TOK_RBRACE:   return "}";
    case TOK_COLON:    return ":";
    case TOK_PIPE:     return "|";
    case TOK_DOTDOT:   return "..";
    default:           return NULL;
    }
}

static void parser_layout_doc_append(char *buf, size_t size,
                                     const char *frag) {
    if (!buf || size == 0 || !frag || !frag[0])
        return;

    size_t cur_len = strlen(buf);
    size_t frag_len = strlen(frag);
    bool is_punct =
        frag_len == 1 &&
        (frag[0] == '.' || frag[0] == ',' || frag[0] == ';' ||
         frag[0] == ':' || frag[0] == ')' || frag[0] == ']' ||
         frag[0] == '}');
    bool prev_open =
        cur_len > 0 &&
        (buf[cur_len - 1] == '(' ||
         buf[cur_len - 1] == '[' ||
         buf[cur_len - 1] == '{');

    if (cur_len > 0 && !is_punct && !prev_open) {
        if (cur_len + 1 >= size)
            return;
        buf[cur_len++] = ' ';
        buf[cur_len] = '\0';
    }

    if (cur_len + frag_len < size)
        memcpy(buf + cur_len, frag, frag_len + 1);
}

static char *parser_collect_layout_docstring(Parser *p) {
    char buf[2048];
    buf[0] = '\0';

    while (!parser_layout_current_is_boundary(p)) {
        if (parser_current_is_line_directive(p)) {
            parser_skip_line_directive(p);
            continue;
        }

        const char *frag = parser_layout_doc_token_fragment(&p->current);
        parser_layout_doc_append(buf, sizeof(buf), frag);
        parser_skip_layout_item(p);
    }

    return buf[0] ? my_strdup(buf) : NULL;
}

static const char *type_token_fragment(const Token *tok) {
    if (!tok) return NULL;
    if (tok->value) return tok->value;
    switch (tok->type) {
    case TOK_ARROW:    return "->";
    case TOK_LPAREN:   return "(";
    case TOK_RPAREN:   return ")";
    case TOK_LBRACKET: return "[";
    case TOK_RBRACKET: return "]";
    case TOK_LBRACE:   return "{";
    case TOK_RBRACE:   return "}";
    case TOK_COLON:    return ":";
    default:           return NULL;
    }
}

static void type_buf_append(char *buf, size_t size, const char *frag) {
    if (!buf || size == 0 || !frag || !*frag) return;
    size_t cur_len = strlen(buf);
    size_t frag_len = strlen(frag);
    bool is_close = (frag[0] == ')' || frag[0] == ']' || frag[0] == '}');
    bool prev_open = cur_len > 0 && (buf[cur_len - 1] == '(' ||
                                     buf[cur_len - 1] == '[' ||
                                     buf[cur_len - 1] == '{');
    if (cur_len > 0 && !is_close && !prev_open) {
        if (cur_len + 1 >= size) return;
        buf[cur_len++] = ' ';
        buf[cur_len] = '\0';
    }
    if (cur_len + frag_len < size)
        memcpy(buf + cur_len, frag, frag_len + 1);
}

/* Class arguments and associated equations share type atoms. Preserve grouping
 * and reject mismatched delimiters before instance-directed reduction. */
static char *parse_class_constraint_type(Parser *p) {
    if (p->current.type == TOK_SYMBOL) {
        char *result = my_strdup(p->current.value);
        p->current = lexer_next_token(p->lexer);
        return result;
    }
    if (p->current.type != TOK_LPAREN && p->current.type != TOK_LBRACKET)
        compiler_error(p->current.line, p->current.column,
                       "Expected type argument after class name");
    char buf[512] = {0};
    TokenType closing[512];
    int depth = 0;
    do {
        if (p->current.type == TOK_EOF)
            compiler_error(p->current.line, p->current.column,
                           "Unterminated class constraint type");
        const char *piece = type_token_fragment(&p->current);
        if (!piece || strlen(buf) + strlen(piece) + 2 >= sizeof(buf))
            compiler_error(p->current.line, p->current.column,
                           "Invalid or oversized class constraint type");
        type_buf_append(buf, sizeof(buf), piece);
        if (p->current.type == TOK_LPAREN)
            closing[depth++] = TOK_RPAREN;
        else if (p->current.type == TOK_LBRACKET)
            closing[depth++] = TOK_RBRACKET;
        else if (p->current.type == TOK_RPAREN || p->current.type == TOK_RBRACKET) {
            if (depth == 0 || closing[depth - 1] != p->current.type)
                compiler_error(p->current.line, p->current.column,
                               "Mismatched delimiter in class type");
            depth--;
        }
        p->current = lexer_next_token(p->lexer);
    } while (depth > 0);
    return my_strdup(buf);
}

static const char *law_unconstrained_type(const char *type_str) {
    const char *constraint = strstr(type_str, "=>");
    return constraint ? constraint + 2 : type_str;
}

static int law_signature_arity(const char *type_str) {
    const char *p = law_unconstrained_type(type_str);
    int arity = 0;
    while ((p = strstr(p, "->")) != NULL) {
        arity++;
        p += 2;
    }
    return arity;
}

static bool law_signature_returns_bool(const char *type_str) {
    const char *p = law_unconstrained_type(type_str);
    const char *last_arrow = NULL;
    const char *scan = p;
    while ((scan = strstr(scan, "->")) != NULL) {
        last_arrow = scan;
        scan += 2;
    }
    const char *result = last_arrow ? last_arrow + 2 : p;
    while (*result == ' ' || *result == '\t') result++;
    const char *end = result + strlen(result);
    while (end > result && (end[-1] == ' ' || end[-1] == '\t')) end--;
    return (size_t)(end - result) == 4 &&
           strncmp(result, "Bool", 4) == 0;
}

static char *parse_anonymous_finite_type(Parser *p);

/* A braced annotation with one type expression is the set/collection
 * spelling used by Core (`{a}`, `{Key}`).  Anonymous finite unions retain
 * their comma-separated spelling (`{Red, Amber, Green}`).  Keep this
 * distinction at the reader boundary so typed Wisp parameters and ordinary
 * signatures agree on the same collection type. */
static char *reader_normalize_braced_collection_type(char *type_name) {
    if (!type_name) return NULL;
    size_t len = strlen(type_name);
    if (len < 3 || type_name[0] != '{' || type_name[len - 1] != '}' ||
        strchr(type_name, ',') || strstr(type_name, "->"))
        return type_name;

    char *inner = strndup(type_name + 1, len - 2);
    char *trimmed = inner;
    while (*trimmed == ' ' || *trimmed == '\t') trimmed++;
    char *trim_end = trimmed + strlen(trimmed);
    while (trim_end > trimmed &&
           (trim_end[-1] == ' ' || trim_end[-1] == '\t')) trim_end--;
    char *trimmed_copy = strndup(trimmed, (size_t)(trim_end - trimmed));
    free(inner);
    trimmed = trimmed_copy;
    if (!trimmed || !*trimmed) {
        free(trimmed);
        return type_name;
    }

    size_t out_len = strlen(trimmed) + 3;
    char *normalized = malloc(out_len);
    snprintf(normalized, out_len, "[%s]", trimmed);
    free(trimmed);
    free(type_name);
    return normalized;
}

static ASTParam parse_one_param(Parser *p) {
    ASTParam param = {
        .name = NULL,
        .type_name = NULL,
        .is_rest = false,
        .is_anon = false,
        .binder_id = 0,
    };

    if (p->current.type == TOK_SYMBOL) {
        param.name = my_strdup(p->current.value);
        p->current = lexer_next_token(p->lexer);

        if (p->current.type == TOK_SYMBOL &&
            strcmp(p->current.value, "::") == 0) {
            compiler_error(p->current.line, p->current.column,
                "use ‘:’ instead of ‘::’ to annotate parameter types, "
                "write [%s : Type] not [%s :: Type]",
                param.name, param.name);
        }

        bool is_colon = (p->current.type == TOK_COLON);
        bool is_arrow = (p->current.type == TOK_ARROW);

        if (is_colon || is_arrow) {
            p->current = lexer_next_token(p->lexer);

            if (is_colon && p->current.type == TOK_LBRACE) {
                param.type_name = reader_normalize_braced_collection_type(
                    parse_anonymous_finite_type(p));
                return param;
            }

            char type_buf[512] = {0};

            /* [name -> T]  is sugar for  [name :: Pointer :: T] */
            if (is_arrow) {
                strncat(type_buf, "Pointer ::",
                        sizeof(type_buf) - strlen(type_buf) - 1);
            }

            int type_depth = 0;
            while (!(p->current.type == TOK_RBRACKET && type_depth == 0) &&
                   p->current.type != TOK_EOF) {
                const char *tok_str = p->current.value ? p->current.value
                                            : (p->current.type == TOK_ARROW    ? "->" :
                                               p->current.type == TOK_LPAREN   ? "("  :
                                               p->current.type == TOK_RPAREN   ? ")"  :
                                               p->current.type == TOK_LBRACKET ? "["  :
                                               p->current.type == TOK_RBRACKET ? "]"  :
                                               p->current.type == TOK_LBRACE   ? "{"  :
                                               p->current.type == TOK_RBRACE   ? "}"  : NULL);
                if (tok_str) {
                    size_t cur_len = strlen(type_buf);
                    size_t tok_len = strlen(tok_str);
                    if (cur_len > 0 && cur_len + 1 < sizeof(type_buf)) {
                        type_buf[cur_len++] = ' ';
                        type_buf[cur_len] = '\0';
                    }
                    if (cur_len + tok_len < sizeof(type_buf)) {
                        memcpy(type_buf + cur_len, tok_str, tok_len + 1);
                    }
                }
                if (p->current.type == TOK_LPAREN || p->current.type == TOK_LBRACKET)
                    type_depth++;
                else if ((p->current.type == TOK_RPAREN || p->current.type == TOK_RBRACKET) &&
                         type_depth > 0)
                    type_depth--;
                p->current = lexer_next_token(p->lexer);
            }
            if (type_buf[0]) {
                /* Only wrap in parens when the type is compound (contains
                 * spaces), e.g. "Pointer :: T" -> "(Pointer :: T)".
                 * Simple types like "Vec3" or "Float" are stored as-is so
                 * that type_from_name / codegen see the bare name without
                 * spurious parentheses causing lookup failures.           */
                size_t type_len = strlen(type_buf);
                bool already_grouped = type_buf[0] == '(' &&
                    type_len > 1 &&
                    (type_buf[type_len - 1] == ')' ||
                     type_buf[type_len - 1] == '?');
                if (strchr(type_buf, ' ') && !already_grouped) {
                    char wrapped[560];
                    snprintf(wrapped, sizeof(wrapped), "(%s)", type_buf);
                    param.type_name = my_strdup(wrapped);
                } else {
                    param.type_name = my_strdup(type_buf);
                }
            }
        }
    }
    return param;
}

static MONAD_THREAD_LOCAL int g_typevar_counter    = 0;

static char *parse_anonymous_finite_type(Parser *p) {
    if (reader_type_syntax_is_active("{", "}")) {
        char type_buf[512] = "{";
        int depth = 1;
        p->current = lexer_next_token(p->lexer); /* skip outer '{' */
        while (depth > 0 && p->current.type != TOK_EOF) {
            const char *text = p->current.value;
            if (p->current.type == TOK_LBRACE) {
                text = "{";
                depth++;
            } else if (p->current.type == TOK_RBRACE) {
                text = "}";
                depth--;
            } else if (p->current.type == TOK_ARROW) {
                text = "->";
            } else if (p->current.type == TOK_LPAREN) {
                text = "(";
            } else if (p->current.type == TOK_RPAREN) {
                text = ")";
            } else if (p->current.type == TOK_LBRACKET) {
                text = "[";
            } else if (p->current.type == TOK_RBRACKET) {
                text = "]";
            }
            if (text) {
                if (strlen(type_buf) > 1 &&
                    type_buf[strlen(type_buf) - 1] != '{' &&
                    strcmp(text, "}") != 0)
                    strncat(type_buf, " ", sizeof(type_buf) - strlen(type_buf) - 1);
                strncat(type_buf, text,
                        sizeof(type_buf) - strlen(type_buf) - 1);
            }
            p->current = lexer_next_token(p->lexer);
        }
        if (depth != 0)
            READER_ERROR(p->current.line, p->current.column,
                         "unclosed declared type notation");
        char *expanded = reader_type_syntax_expand(type_buf);
        if (!expanded)
            READER_ERROR(p->current.line, p->current.column,
                         "declared type notation did not elaborate");
        return expanded;
    }

    /* A brace type containing a top-level arrow denotes a binary relation,
     * not an anonymous finite union.  Keep this recognition in the reader;
     * Relation's representation and algebra remain ordinary Core code. */
    {
        Lexer probe = *p->lexer;
        int depth = 1;
        bool relation = false;
        Token token;
        while (depth > 0) {
            token = lexer_next_token(&probe);
            if (token.type == TOK_EOF) { free(token.value); break; }
            if (token.type == TOK_LBRACE) depth++;
            else if (token.type == TOK_RBRACE) depth--;
            else if (depth == 1 && token.type == TOK_ARROW) relation = true;
            free(token.value);
        }
        if (relation) {
            char left[224] = {0};
            char right[224] = {0};
            char *side = left;
            p->current = lexer_next_token(p->lexer); /* skip '{' */
            while (p->current.type != TOK_RBRACE &&
                   p->current.type != TOK_EOF) {
                if (p->current.type == TOK_ARROW) {
                    if (side == right)
                        READER_ERROR(p->current.line, p->current.column,
                                     "relation type requires exactly one top-level '->'");
                    side = right;
                    p->current = lexer_next_token(p->lexer);
                    continue;
                }
                if (p->current.type == TOK_QUOTE) {
                    p->current = lexer_next_token(p->lexer);
                    if (p->current.type != TOK_SYMBOL ||
                        !p->current.value || !p->current.value[0])
                        READER_ERROR(p->current.line, p->current.column,
                                     "symbolic relation roles use 'name notation");
                    /* 'a and 'b name symbolic roles. Until role-indexed Sym
                     * kinds land, their erased endpoint kind is Symbol. */
                    type_buf_append(side, 224, "Symbol");
                    p->current = lexer_next_token(p->lexer);
                    continue;
                }
                const char *piece = type_token_fragment(&p->current);
                if (!piece)
                    READER_ERROR(p->current.line, p->current.column,
                                 "invalid relation endpoint type");
                type_buf_append(side, 224, piece);
                p->current = lexer_next_token(p->lexer);
            }
            if (p->current.type != TOK_RBRACE || !left[0] || !right[0])
                READER_ERROR(p->current.line, p->current.column,
                             "relation type must be written {a -> b}");
            p->current = lexer_next_token(p->lexer);
            char result[512];
            snprintf(result, sizeof(result), "Relation %s %s", left, right);
            return my_strdup(result);
        }
    }

    const char **members = NULL;
    size_t member_count = 0;
    size_t member_cap = 0;
    char type_buf[512] = "{";

    p->current = lexer_next_token(p->lexer); /* skip '{' */
    while (p->current.type != TOK_RBRACE && p->current.type != TOK_EOF) {
        if (p->current.type == TOK_SYMBOL && p->current.value &&
            strcmp(p->current.value, ",") != 0) {
            if (member_count == member_cap) {
                member_cap = member_cap ? member_cap * 2 : 4;
                members = realloc(members, member_cap * sizeof(*members));
            }
            members[member_count++] = my_strdup(p->current.value);
            if (member_count > 1)
                strncat(type_buf, " ",
                        sizeof(type_buf) - strlen(type_buf) - 1);
            strncat(type_buf, p->current.value,
                    sizeof(type_buf) - strlen(type_buf) - 1);
        } else if (!(p->current.type == TOK_SYMBOL && p->current.value &&
                     strcmp(p->current.value, ",") == 0)) {
            READER_ERROR(p->current.line, p->current.column,
                         "anonymous finite type members must be symbolic singletons");
        }
        p->current = lexer_next_token(p->lexer);
    }

    if (p->current.type != TOK_RBRACE || member_count == 0) {
        READER_ERROR(p->current.line, p->current.column,
                     "anonymous finite type must contain at least one member");
    }
    p->current = lexer_next_token(p->lexer); /* skip '}' */
    strncat(type_buf, "}", sizeof(type_buf) - strlen(type_buf) - 1);

    if (!finite_type_set_register(type_buf, members, member_count)) {
        READER_ERROR(p->current.line, p->current.column,
                     "anonymous finite type contains duplicate members");
    }
    for (size_t i = 0; i < member_count; i++) free((char *)members[i]);
    free(members);
    return my_strdup(type_buf);
}

static void parse_fn_signature(Parser *p, ASTParam **out_params,
                               int *out_count, char **out_return_type,
                               bool *out_has_effect_arrows,
                               char ***out_qualifier_rows,
                               char ***out_qualifier_traits,
                               size_t *out_qualifier_count) {
    ASTParam *params   = calloc(64, sizeof(*params));
    int       count    = 0;
    int       capacity = params ? 64 : 0;
    char     *ret_type = NULL;
    bool      has_effect_arrows = false;
    char     *nullary_effect_name = NULL;
    /* Reset type variable counter per function so each function's
     * unannotated params get fresh 'a', 'b', 'c' from the start. */
    g_typevar_counter = 0;

	    bool is_arrow_sig = false;
	    {
	        Lexer peek_lex = *p->lexer;
	        Token peek_tok = p->current;
        if (peek_tok.value) peek_tok.value = my_strdup(peek_tok.value);
        int depth = 0;
	        while (peek_tok.type != TOK_EOF) {
	            /* An arrow inside a grouped type is not the function
	             * signature's arrow.  In particular, {a -> b} is the
	             * canonical Relation type and must reach
	             * parse_anonymous_finite_type intact. */
	            if (peek_tok.type == TOK_LPAREN ||
	                peek_tok.type == TOK_LBRACKET ||
	                peek_tok.type == TOK_LBRACE) {
	                depth++;
	            } else if (peek_tok.type == TOK_RPAREN ||
	                       peek_tok.type == TOK_RBRACKET ||
	                       peek_tok.type == TOK_RBRACE) {
	                if (depth > 0) {
	                    depth--;
                } else if (peek_tok.type == TOK_RPAREN) {
                    break;
                }
            }
            if (depth == 0 && (peek_tok.type == TOK_ARROW ||
                    peek_tok.type == TOK_EFFECT_ARROW)) {
                is_arrow_sig = true;
                free(peek_tok.value);
                break;
            }
            free(peek_tok.value);
            peek_tok = lexer_next_token(&peek_lex);
        }
	        if (!is_arrow_sig) free(peek_tok.value);
	    }

	    if (is_arrow_sig) {
	        Lexer peek_lex = *p->lexer;
	        Token peek_tok = p->current;
	        if (peek_tok.value) peek_tok.value = my_strdup(peek_tok.value);
	        int depth = 0;
	        bool has_constraint = false;
	        while (peek_tok.type != TOK_EOF) {
	            if (peek_tok.type == TOK_LPAREN || peek_tok.type == TOK_LBRACKET) {
	                depth++;
	            } else if (peek_tok.type == TOK_RPAREN || peek_tok.type == TOK_RBRACKET) {
	                if (depth > 0) depth--;
	                else break;
	            }
	            if (depth == 0 && peek_tok.type == TOK_SYMBOL &&
	                peek_tok.value && strcmp(peek_tok.value, "=>") == 0) {
	                has_constraint = true;
	                free(peek_tok.value);
	                break;
	            }
	            if (depth == 0 && (peek_tok.type == TOK_ARROW ||
	                    peek_tok.type == TOK_EFFECT_ARROW)) {
	                free(peek_tok.value);
	                break;
	            }
	            free(peek_tok.value);
	            peek_tok = lexer_next_token(&peek_lex);
	        }
	        if (has_constraint) {
	            while (p->current.type != TOK_EOF) {
	                bool is_constraint_arrow =
	                    p->current.type == TOK_SYMBOL &&
	                    p->current.value &&
	                    strcmp(p->current.value, "=>") == 0;
	                p->current = lexer_next_token(p->lexer);
	                if (is_constraint_arrow) break;
	            }
	        }
	    }

	    while (p->current.type != TOK_RPAREN &&
	           p->current.type != TOK_EOF) {
        if (p->current.type == TOK_SYMBOL && p->current.value &&
            strcmp(p->current.value, "where") == 0)
            break;
        // Rest parameter: . args  or  . [args :: Type]
        if (p->current.type == TOK_SYMBOL &&
            strcmp(p->current.value, ".") == 0) {
            p->current = lexer_next_token(p->lexer);

            if (count >= capacity) {
                capacity = capacity == 0 ? 4 : capacity * 2;
                params   = realloc(params, sizeof(ASTParam) * capacity);
            }

            if (p->current.type == TOK_LBRACKET) {
                // Typed rest: . [args :: Type]
                p->current = lexer_next_token(p->lexer); // consume '['
                ASTParam param = parse_one_param(p);
                if (p->current.type != TOK_RBRACKET)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected ']' after typed rest parameter");
                p->current = lexer_next_token(p->lexer); // consume ']'
                param.is_rest = true;
                param.is_anon = false;
                params[count++] = param;
            } else if (p->current.type == TOK_ARROW ||
                       p->current.type == TOK_RPAREN) {
                /* Bare `.` with no name and no type — anonymous untyped rest */
                params[count].name      = my_strdup("__pm_args");
                params[count].type_name = NULL;
                params[count].is_rest   = true;
                params[count].is_anon   = true;
                count++;
                /* Do NOT advance — let the arrow/rparen be consumed normally */
            } else if (p->current.type == TOK_SYMBOL) {
                bool rest_type_only = (p->current.value[0] >= 'A' && p->current.value[0] <= 'Z') ||
                                      (p->current.value[1] == '\0' && p->current.value[0] >= 'a' && p->current.value[0] <= 'z');
                if (rest_type_only) {
                    /* Anonymous typed rest: . Int */
                    char gen_name[32];
                    snprintf(gen_name, sizeof(gen_name), "__pm_args");
                    params[count].name      = my_strdup(gen_name);
                    params[count].type_name = my_strdup(p->current.value);
                    params[count].is_rest   = true;
                    params[count].is_anon   = true;
                } else {
                    /* Bare named rest: . args */
                    params[count].name      = my_strdup(p->current.value);
                    params[count].type_name = NULL;
                    params[count].is_rest   = true;
                    params[count].is_anon   = false;
                }
                count++;
                p->current = lexer_next_token(p->lexer);
            } else if (p->current.type == TOK_LPAREN) {
                /* Anonymous parenthesized typed rest: . (a -> Bool) */
                Lexer peek_lex = *p->lexer;
                Token peek_tok = lexer_next_token(&peek_lex);
                bool has_arrow_inside = false;
                int peek_depth = 0;
                while (peek_tok.type != TOK_RPAREN && peek_tok.type != TOK_EOF) {
                    if (peek_tok.type == TOK_LPAREN) peek_depth++;
                    if (peek_tok.type == TOK_RPAREN && peek_depth > 0) peek_depth--;
                    if (peek_tok.type == TOK_ARROW && peek_depth == 0) {
                        has_arrow_inside = true;
                        free(peek_tok.value);
                        break;
                    }
                    free(peek_tok.value);
                    peek_tok = lexer_next_token(&peek_lex);
                }
                if (!has_arrow_inside) free(peek_tok.value);

                p->current = lexer_next_token(p->lexer); /* skip '(' */
                char type_buf[512] = {0};
                int depth = 0;
                while (!(p->current.type == TOK_RPAREN && depth == 0) &&
                       p->current.type != TOK_EOF) {
                    if (p->current.type == TOK_LPAREN) depth++;
                    if (p->current.type == TOK_RPAREN) depth--;
                    const char *tok_str = p->current.value ? p->current.value
                                        : (p->current.type == TOK_ARROW    ? "->" :
                                           p->current.type == TOK_LPAREN   ? "("  :
                                           p->current.type == TOK_RPAREN   ? ")"  :
                                           p->current.type == TOK_LBRACKET ? "["  :
                                           p->current.type == TOK_RBRACKET ? "]"  :
                                           p->current.type == TOK_LBRACE   ? "{"  :
                                           p->current.type == TOK_RBRACE   ? "}"  : NULL);
                    if (tok_str) {
                        if (type_buf[0]) strncat(type_buf, " ",
                            sizeof(type_buf) - strlen(type_buf) - 1);
                        strncat(type_buf, tok_str,
                            sizeof(type_buf) - strlen(type_buf) - 1);
                    }
                    p->current = lexer_next_token(p->lexer);
                }
                if (p->current.type == TOK_RPAREN)
                    p->current = lexer_next_token(p->lexer); /* skip ')' */

                char fn_type_buf[560];
                if (has_arrow_inside) {
                    snprintf(fn_type_buf, sizeof(fn_type_buf), "[Fn :: (%s)]", type_buf);
                    params[count].type_name = my_strdup(fn_type_buf);
                } else {
                    snprintf(fn_type_buf, sizeof(fn_type_buf), "[%s]", type_buf);
                    params[count].type_name = my_strdup(fn_type_buf);
                }
                params[count].name      = my_strdup("__pm_args");
                params[count].is_rest   = true;
                params[count].is_anon   = true;
                count++;
            } else {
                compiler_error(p->current.line, p->current.column,
                               "Expected parameter name or '[name :: Type]' after '.'");
            }
            // Rest param must be last — skip to closing paren
            break;
        }
        if (p->current.type == TOK_LBRACE) {
            char *brace_type = reader_normalize_braced_collection_type(
                parse_anonymous_finite_type(p));
            if (!is_arrow_sig) {
                /* A complete brace expression with no outer arrow is the
                 * return/value annotation itself.  Treating it as an
                 * anonymous parameter turned `x :: {a -> b}` into a
                 * one-argument function and erased Relation call/query
                 * semantics. */
                free(ret_type);
                ret_type = brace_type;
            } else {
                if (count >= capacity) {
                    capacity = capacity == 0 ? 4 : capacity * 2;
                    params = realloc(params, sizeof(ASTParam) * capacity);
                }
                char gen_name[32];
                snprintf(gen_name, sizeof(gen_name), "__p_%d", count);
                params[count].name = my_strdup(gen_name);
                params[count].type_name = brace_type;
                params[count].is_rest = false;
                params[count].is_anon = true;
                count++;
            }
        } else if (p->current.type == TOK_LBRACKET) {
            /* Typed or annotated parameter: [name] or [name :: Type] */
            p->current = lexer_next_token(p->lexer);
            /* `[] -> Result` is the canonical explicit nullary signature.
             * It is an arity marker, not an anonymous collection parameter. */
            if (p->current.type == TOK_RBRACKET) {
                p->current = lexer_next_token(p->lexer);
                if (p->current.type != TOK_ARROW &&
                    p->current.type != TOK_EFFECT_ARROW)
                    compiler_error(p->current.line, p->current.column,
                                   "Empty parameter list must be followed by a return arrow");
                continue;
            }
            ASTParam param = parse_one_param(p);
            if (p->current.type != TOK_RBRACKET)
                compiler_error(p->current.line, p->current.column,
                               "Expected ']' after parameter");
            p->current = lexer_next_token(p->lexer);
            if (count >= capacity) {
                capacity = capacity == 0 ? 4 : capacity * 2;
                params   = realloc(params, sizeof(ASTParam) * capacity);
            }

            if (param.type_name == NULL) {
                /* [name] with no type annotation — keep the name as-is,
                 * treat as an untyped named parameter, NOT anonymous.
                 * Anonymous params only arise from truly typeless bracket
                 * groups like [Int] where Int is a type, not a name.
                 * Special case: [*U8] means pointer type — treat as
                 * anonymous param of type "Pointer :: U8".              */
                bool name_is_ptr_type = (param.name && param.name[0] == '*' &&
                                         param.name[1] >= 'A' && param.name[1] <= 'Z');
                if (name_is_ptr_type) {
                    /* *U8 -> anonymous param with type "Pointer :: U8" */
                    char gen_name[32];
                    snprintf(gen_name, sizeof(gen_name), "__p_%d", count);
                    char tbuf[128];
                    snprintf(tbuf, sizeof(tbuf), "Pointer :: %s", param.name + 1);
                    free(param.name);
                    param.name = my_strdup(gen_name);
                    param.type_name = my_strdup(tbuf);
                    param.is_anon = true;
                } else {
                bool name_is_lowercase = (param.name && param.name[0] >= 'a' &&
                                          param.name[0] <= 'z');
                if (name_is_lowercase) {

                    /* Named untyped param: [x] -> assign fresh type var 'a', 'b', etc.
                     * This makes every bare parameter genuinely polymorphic so the
                     * dep checker sees ∀a. and doesn't freeze the type on first use. */
                    char tvar[8];
                    snprintf(tvar, sizeof(tvar), "%c", 'a' + (g_typevar_counter++ % 26));
                    param.type_name = my_strdup(tvar);
                    param.is_anon = false;
                } else {
                    /* Uppercase or operator: treat as anonymous typed param */
                    char gen_name[32];
                    snprintf(gen_name, sizeof(gen_name), "__p_%d", count);
                    char tbuf[64];
                    snprintf(tbuf, sizeof(tbuf), "[%s]", param.name);
                    free(param.name);
                    param.name = my_strdup(gen_name);
                    param.type_name = my_strdup(tbuf);
                    param.is_anon = true;
                }
                } /* close name_is_ptr_type else */
            } else {
                param.is_anon = false;
            }

            params[count++] = param;

        } else if (p->current.type == TOK_LPAREN) {
            /* Could be:
             *   (name :: Type)  — named typed param
             *   (a)             — anonymous collection param
             *   (Int -> Int)    — parenthesized arrow type, anonymous Fn param */

            /* Peek inside to detect arrow type: scan for '->' before ')' */
            Lexer peek_lex = *p->lexer;
            Token peek_tok = lexer_next_token(&peek_lex); /* first token inside '(' */
            bool has_arrow_inside = false;
            int peek_depth = 0;
            while (peek_tok.type != TOK_RPAREN && peek_tok.type != TOK_EOF) {
                if (peek_tok.type == TOK_LPAREN) peek_depth++;
                if (peek_tok.type == TOK_RPAREN && peek_depth > 0) peek_depth--;
                if (peek_tok.type == TOK_ARROW && peek_depth == 0) {
                    has_arrow_inside = true;
                    free(peek_tok.value);
                    break;
                }
                free(peek_tok.value);
                peek_tok = lexer_next_token(&peek_lex);
            }
            if (!has_arrow_inside) free(peek_tok.value);

            bool is_type_only = false;
                if (!has_arrow_inside) {
                    Lexer tmp_lex2 = *p->lexer;
                    Token tmp_tok2 = lexer_next_token(&tmp_lex2);
                    if (tmp_tok2.type == TOK_SYMBOL && tmp_tok2.value &&
                        ((tmp_tok2.value[0] >= 'A' && tmp_tok2.value[0] <= 'Z') ||
                         (tmp_tok2.value[1] == '\0' && tmp_tok2.value[0] >= 'a' && tmp_tok2.value[0] <= 'z'))) {
                        Lexer scan_lex = tmp_lex2;
                        Token scan_tok = lexer_next_token(&scan_lex);
                        bool has_colon = false;
                        int sdepth = 0;
                        while (!(scan_tok.type == TOK_RPAREN && sdepth == 0) && scan_tok.type != TOK_EOF) {
                            if (scan_tok.type == TOK_LPAREN) sdepth++;
                            if (scan_tok.type == TOK_RPAREN) sdepth--;
                            if (scan_tok.type == TOK_SYMBOL && scan_tok.value && strcmp(scan_tok.value, "::") == 0) has_colon = true;
                            free(scan_tok.value);
                            scan_tok = lexer_next_token(&scan_lex);
                        }
                        free(scan_tok.value);
                        if (!has_colon) is_type_only = true;
                    }
                    free(tmp_tok2.value);
                }

                if (has_arrow_inside || is_type_only) {
                    /* Parenthesized arrow type e.g. (Int -> Int) or tuple type e.g. (Int Int)
                     * Consume the whole (...) and build a type string from its contents. */
                    p->current = lexer_next_token(p->lexer); /* skip '(' */
                    char type_buf[512] = {0};
                    int depth = 0;
                    while (!(p->current.type == TOK_RPAREN && depth == 0) &&
                           p->current.type != TOK_EOF) {
                        if (p->current.type == TOK_LPAREN) depth++;
                        if (p->current.type == TOK_RPAREN) depth--;
                        const char *tok_str = p->current.value
                                           ? p->current.value
                                           : (p->current.type == TOK_ARROW ? "->" : NULL);
                        if (tok_str) {
                            if (type_buf[0]) strncat(type_buf, " ",
                                sizeof(type_buf) - strlen(type_buf) - 1);
                            strncat(type_buf, tok_str,
                                sizeof(type_buf) - strlen(type_buf) - 1);
                        }
                        p->current = lexer_next_token(p->lexer);
                    }
                    if (p->current.type == TOK_RPAREN)
                        p->current = lexer_next_token(p->lexer); /* skip ')' */

                    if (count >= capacity) {
                        capacity = capacity == 0 ? 4 : capacity * 2;
                        params   = realloc(params, sizeof(ASTParam) * capacity);
                    }
                    char gen_name[32];
                    snprintf(gen_name, sizeof(gen_name), "__p_%d", count);
                    char fn_type_buf[560];
                    if (has_arrow_inside) {
                        snprintf(fn_type_buf, sizeof(fn_type_buf), "Fn :: (%s)", type_buf);
                    } else {
                        snprintf(fn_type_buf, sizeof(fn_type_buf), "(%s)", type_buf);
                    }
                    params[count].name      = my_strdup(gen_name);
                    params[count].type_name = my_strdup(fn_type_buf);
                    params[count].is_rest   = false;
                    params[count].is_anon   = true;
                    count++;
                } else {
                    /* (name) or (name :: Type) — existing behaviour */
                    p->current = lexer_next_token(p->lexer);
                    ASTParam param = parse_one_param(p);
                    if (p->current.type != TOK_RPAREN)
                        compiler_error(p->current.line, p->current.column,
                                       "Expected ')' after parameter");
                    p->current = lexer_next_token(p->lexer);
                    if (count >= capacity) {
                        capacity = capacity == 0 ? 4 : capacity * 2;
                        params   = realloc(params, sizeof(ASTParam) * capacity);
                    }

                    if (param.type_name == NULL) {
                        char gen_name[32];
                        snprintf(gen_name, sizeof(gen_name), "__p_%d", count);
                        char tbuf[64];
                        snprintf(tbuf, sizeof(tbuf), "(%s)", param.name);
                        free(param.name);
                        param.name = my_strdup(gen_name);
                        param.type_name = my_strdup(tbuf);
                        param.is_anon = true;
                    } else {
                        param.is_anon = false;
                    }

                    params[count++] = param;
                }
        } else if (p->current.type == TOK_ARROW ||
                   p->current.type == TOK_EFFECT_ARROW) {
            if (p->current.type == TOK_EFFECT_ARROW) {
                has_effect_arrows = true;
                if (count > 0) {
                    free(params[count - 1].effect_name);
                    params[count - 1].effect_name = my_strdup(p->current.value);
                } else {
                    free(nullary_effect_name);
                    nullary_effect_name = my_strdup(p->current.value);
                }
            }
            p->current = lexer_next_token(p->lexer);

            if (p->current.type == TOK_SYMBOL) {
                /* Peek ahead to see if another '->' follows before ')' */
                Lexer peek_lex = *p->lexer;
                Token peek_tok = lexer_next_token(&peek_lex);
                bool has_more_arrow = (peek_tok.type == TOK_ARROW ||
                                       peek_tok.type == TOK_EFFECT_ARROW);
                bool is_explicit_param = (peek_tok.type == TOK_SYMBOL && peek_tok.value && strcmp(peek_tok.value, "::") == 0);
                free(peek_tok.value);

                if (is_explicit_param) {
                    continue;
                }

                if (has_more_arrow) {
                    /* Not the final return type — treat as param.
                     * Lowercase = named param with inferred type (e.g. val).
                     * Uppercase = anonymous typed param (e.g. Int).        */
                    if (count >= capacity) {
                        capacity = capacity == 0 ? 4 : capacity * 2;
                        params   = realloc(params, sizeof(ASTParam) * capacity);
                    }
                    /* Single lowercase letter (a, b, c) = type variable → anonymous.
                     * Multi-char lowercase (val, xs, acc) = parameter name → named. */
                    bool is_type_only = (p->current.value[0] >= 'A' && p->current.value[0] <= 'Z')
                                     || (p->current.value[0] == '*')
                                     || (p->current.value[1] == '\0');
                    if (is_type_only) {
                        char gen_name[32];
                        snprintf(gen_name, sizeof(gen_name), "__p_%d", count);
                        params[count].name      = my_strdup(gen_name);
                        params[count].type_name = expand_ptr_type(p->current.value);
                        params[count].is_anon   = true;
                    } else {
                        params[count].name      = my_strdup(p->current.value);
                        params[count].type_name = NULL;
                        params[count].is_anon   = false;
                    }
                    params[count].is_rest = false;
                    count++;
                    p->current = lexer_next_token(p->lexer);
                } else {
                    /* Final return type. Consume one complete type expression.
                     * Bracketed collection types are valid inside return types,
                     * for example: Maybe [a]. */
                    char type_buf[512] = {0};
                    int paren_depth = 0;
                    int bracket_depth = 0;
                    while (p->current.type != TOK_EOF) {
                        if (paren_depth == 0 && bracket_depth == 0 &&
                            (p->current.type == TOK_RPAREN ||
                             p->current.type == TOK_ARROW ||
                             p->current.type == TOK_EFFECT_ARROW ||
                             (p->current.type == TOK_SYMBOL &&
                              p->current.value &&
                              strcmp(p->current.value, "where") == 0))) {
                            break;
                        }

                        const char *tok_str = p->current.value ? p->current.value
                                            : (p->current.type == TOK_ARROW    ? "->" :
                                               p->current.type == TOK_LPAREN   ? "("  :
                                               p->current.type == TOK_RPAREN   ? ")"  :
                                               p->current.type == TOK_LBRACKET ? "["  :
                                               p->current.type == TOK_RBRACKET ? "]"  :
                                               p->current.type == TOK_LBRACE   ? "{"  :
                                               p->current.type == TOK_RBRACE   ? "}"  : NULL);
                        if (tok_str) {
                            bool no_space_before = (p->current.type == TOK_RBRACKET ||
                                                    p->current.type == TOK_RPAREN);
                            bool no_space_after_prev = false;
                            size_t cur_len = strlen(type_buf);
                            if (cur_len > 0) {
                                char prev = type_buf[cur_len - 1];
                                no_space_after_prev = (prev == '[' || prev == '(');
                            }
                            if (type_buf[0] && !no_space_before && !no_space_after_prev) {
                                strncat(type_buf, " ", sizeof(type_buf) - strlen(type_buf) - 1);
                            }
                            strncat(type_buf, tok_str, sizeof(type_buf) - strlen(type_buf) - 1);
                        }

                        if (p->current.type == TOK_LPAREN) {
                            paren_depth++;
                        } else if (p->current.type == TOK_RPAREN && paren_depth > 0) {
                            paren_depth--;
                        } else if (p->current.type == TOK_LBRACKET) {
                            bracket_depth++;
                        } else if (p->current.type == TOK_RBRACKET && bracket_depth > 0) {
                            bracket_depth--;
                        }

                        p->current = lexer_next_token(p->lexer);
                    }
                    free(ret_type);
                    ret_type = my_strdup(type_buf);
                }
            } else if (p->current.type == TOK_LBRACE) {
                /* Anonymous finite type in a signature: {Red, Amber, Green}.
                 * Its canonical spelling is also its structural registry key,
                 * so equal set expressions share one type without inventing a
                 * nominal compiler-owned declaration. */
                free(ret_type);
                ret_type = parse_anonymous_finite_type(p);
            } else if (p->current.type == TOK_LBRACKET) {
                /* Type is [a] or [Int] etc. — peek past the [...] to check
                 * if another '->' follows, determining param vs return type. */
                Lexer peek_lex = *p->lexer;
                Token peek_tok = p->current; /* current is '[' */
                /* Skip past the bracketed type to find the next '->' */
                peek_tok = lexer_next_token(&peek_lex); /* 'a' or type inside */

                bool is_explicit_param = false;
                if (peek_tok.type == TOK_SYMBOL) {
                    Lexer tmp_lex = peek_lex;
                    Token tmp_tok = lexer_next_token(&tmp_lex);
                    if ((tmp_tok.type == TOK_SYMBOL && tmp_tok.value && strcmp(tmp_tok.value, "::") == 0) ||
                        tmp_tok.type == TOK_COLON) is_explicit_param = true;
                    if (tmp_tok.type == TOK_ARROW ||
                        tmp_tok.type == TOK_EFFECT_ARROW)
                        is_explicit_param = true;
                    free(tmp_tok.value);
                }

                int peek_bracket_depth = 1;
                while (peek_tok.type != TOK_EOF && peek_bracket_depth > 0) {
                    if (peek_tok.type == TOK_LBRACKET)
                        peek_bracket_depth++;
                    else if (peek_tok.type == TOK_RBRACKET)
                        peek_bracket_depth--;
                    if (peek_bracket_depth == 0)
                        break;
                    free(peek_tok.value);
                    peek_tok = lexer_next_token(&peek_lex);
                }
                free(peek_tok.value); /* consume ']' */
                peek_tok = lexer_next_token(&peek_lex); /* token after ']' */
                bool has_more_arrow = (peek_tok.type == TOK_ARROW ||
                                       peek_tok.type == TOK_EFFECT_ARROW);
                free(peek_tok.value);

                if (has_more_arrow && is_explicit_param) {
                    continue;
                }

                char type_buf[512] = {0};
                p->current = lexer_next_token(p->lexer); /* skip '[' */
                int bracket_depth = 0;
                while (!(p->current.type == TOK_RBRACKET && bracket_depth == 0) &&
                       p->current.type != TOK_EOF) {
                    if (p->current.type == TOK_LBRACKET)
                        bracket_depth++;
                    else if (p->current.type == TOK_RBRACKET && bracket_depth > 0)
                        bracket_depth--;
                    const char *tok_str = p->current.value ? p->current.value
                                        : (p->current.type == TOK_ARROW    ? "->" :
                                           p->current.type == TOK_LPAREN   ? "("  :
                                           p->current.type == TOK_RPAREN   ? ")"  :
                                           p->current.type == TOK_LBRACKET ? "["  :
                                           p->current.type == TOK_RBRACKET ? "]"  :
                                           p->current.type == TOK_LBRACE   ? "{"  :
                                           p->current.type == TOK_RBRACE   ? "}"  : NULL);
                    if (tok_str) {
                        if (type_buf[0]) strncat(type_buf, " ", sizeof(type_buf) - strlen(type_buf) - 1);
                        strncat(type_buf, tok_str, sizeof(type_buf) - strlen(type_buf) - 1);
                    }
                    p->current = lexer_next_token(p->lexer);
                }
                if (p->current.type == TOK_RBRACKET) {
                    p->current = lexer_next_token(p->lexer); /* skip ']' */
                }
                char arr_type_buf[560];
                snprintf(arr_type_buf, sizeof(arr_type_buf), "[%s]", type_buf);

                if (has_more_arrow) {
                    if (count >= capacity) {
                        capacity = capacity == 0 ? 4 : capacity * 2;
                        params   = realloc(params, sizeof(ASTParam) * capacity);
                    }
                    char gen_name[32];
                    snprintf(gen_name, sizeof(gen_name), "__p_%d", count);
                    params[count].name      = my_strdup(gen_name);
                    params[count].type_name = my_strdup(arr_type_buf);
                    params[count].is_rest   = false;
                    params[count].is_anon   = true;
                    count++;
                } else {
                    free(ret_type);
                    ret_type = my_strdup(arr_type_buf);
                }
            } else if (p->current.type == TOK_LPAREN) {
                /* Type is (a) or (Int) etc. — peek past the (...) to check
                 * if another '->' follows, determining param vs return type. */
                Lexer peek_lex = *p->lexer;
                Token peek_tok = p->current; /* current is '(' */

                bool has_arrow_inside = false;
                int peek_depth = 0;
                while (peek_tok.type != TOK_EOF) {
                    if (peek_tok.type == TOK_LPAREN) peek_depth++;
                    if (peek_tok.type == TOK_RPAREN) peek_depth--;
                    if ((peek_tok.type == TOK_ARROW ||
                         peek_tok.type == TOK_EFFECT_ARROW) &&
                        peek_depth == 1)
                        has_arrow_inside = true;
                    if (peek_depth == 0 && peek_tok.type != TOK_LPAREN) break;
                    free(peek_tok.value);
                    peek_tok = lexer_next_token(&peek_lex);
                }
                free(peek_tok.value); /* consume ')' */
                peek_tok = lexer_next_token(&peek_lex); /* token after ')' */
                bool has_postfix_optional =
                    peek_tok.type == TOK_SYMBOL && peek_tok.value &&
                    strcmp(peek_tok.value, "?") == 0;
                if (has_postfix_optional) {
                    free(peek_tok.value);
                    peek_tok = lexer_next_token(&peek_lex);
                }
                bool has_more_arrow = (peek_tok.type == TOK_ARROW ||
                                       peek_tok.type == TOK_EFFECT_ARROW);
                free(peek_tok.value);

                bool is_explicit_param = false;
                Lexer tmp_lex = *p->lexer;
                Token tmp_tok = lexer_next_token(&tmp_lex);
                if (tmp_tok.type == TOK_SYMBOL) {
                    Token tmp_tok2 = lexer_next_token(&tmp_lex);
                    if ((tmp_tok2.type == TOK_SYMBOL && tmp_tok2.value && strcmp(tmp_tok2.value, "::") == 0) ||
                        tmp_tok2.type == TOK_COLON) is_explicit_param = true;
                    if (tmp_tok2.type == TOK_ARROW ||
                        tmp_tok2.type == TOK_EFFECT_ARROW)
                        is_explicit_param = true;
                    free(tmp_tok2.value);
                }
                free(tmp_tok.value);

                if (has_more_arrow && is_explicit_param) {
                    continue;
                }

                p->current = lexer_next_token(p->lexer); /* skip '(' */
                char type_buf[512] = {0};
                int depth = 0;
                while (!(p->current.type == TOK_RPAREN && depth == 0) &&
                       p->current.type != TOK_EOF) {
                    if (p->current.type == TOK_LPAREN) depth++;
                    if (p->current.type == TOK_RPAREN) depth--;
                    const char *tok_str = p->current.value
                                        ? p->current.value
                                        : (p->current.type == TOK_ARROW    ? "->" :
                                           p->current.type == TOK_LPAREN   ? "("  :
                                           p->current.type == TOK_RPAREN   ? ")"  :
                                           p->current.type == TOK_LBRACKET ? "["  :
                                           p->current.type == TOK_RBRACKET ? "]"  :
                                           p->current.type == TOK_LBRACE   ? "{"  :
                                           p->current.type == TOK_RBRACE   ? "}"  : NULL);
                    if (tok_str) {
                        if (type_buf[0]) strncat(type_buf, " ", sizeof(type_buf) - strlen(type_buf) - 1);
                        strncat(type_buf, tok_str, sizeof(type_buf) - strlen(type_buf) - 1);
                    }
                    p->current = lexer_next_token(p->lexer);
                }
                if (p->current.type == TOK_RPAREN)
                    p->current = lexer_next_token(p->lexer); /* skip ')' */

                if (has_postfix_optional &&
                    p->current.type == TOK_SYMBOL && p->current.value &&
                    strcmp(p->current.value, "?") == 0)
                    p->current = lexer_next_token(p->lexer);

                if (has_more_arrow) {
                    if (count >= capacity) {
                        capacity = capacity == 0 ? 4 : capacity * 2;
                        params   = realloc(params, sizeof(ASTParam) * capacity);
                    }
                    char gen_name[32];
                    snprintf(gen_name, sizeof(gen_name), "__p_%d", count);
                    params[count].name      = my_strdup(gen_name);
                    if (has_arrow_inside) {
                        char fn_type_buf[560];
                        snprintf(fn_type_buf, sizeof(fn_type_buf), "Fn :: (%s)", type_buf);
                        params[count].type_name = my_strdup(fn_type_buf);
                    } else {
                    if (has_postfix_optional) {
                        char optional_buf[560];
                        snprintf(optional_buf, sizeof(optional_buf),
                                 "(%s)?", type_buf);
                        params[count].type_name = my_strdup(optional_buf);
                    } else {
                        params[count].type_name = my_strdup(type_buf);
                    }
                    }
                    params[count].is_rest   = false;
                    params[count].is_anon   = true;
                    count++;
                } else {
                    free(ret_type);
                    if (has_arrow_inside) {
                        char fn_type_buf[560];
                        snprintf(fn_type_buf, sizeof(fn_type_buf), "Fn :: (%s)", type_buf);
                        ret_type = my_strdup(fn_type_buf);
                    } else {
                        char tup_type_buf[560];
                        snprintf(tup_type_buf, sizeof(tup_type_buf), "(%s)", type_buf);
                        ret_type = my_strdup(tup_type_buf);
                    }
                    if (has_postfix_optional) {
                        size_t n = strlen(ret_type);
                        ret_type = realloc(ret_type, n + 2);
                        ret_type[n] = '?';
                        ret_type[n + 1] = '\0';
                    }
                    /* Postfix optionality belongs to the parenthesized return
                     * type.  Leaving `?` in the token stream makes the outer
                     * signature loop manufacture an extra anonymous
                     * parameter instead: `A -> (B, C)?` became
                     * `A -> (B, C) -> ?`. */
                    if (!has_postfix_optional &&
                        p->current.type == TOK_SYMBOL && p->current.value &&
                        strcmp(p->current.value, "?") == 0) {
                        size_t n = strlen(ret_type);
                        char *optional = malloc(n + 2);
                        memcpy(optional, ret_type, n);
                        optional[n] = '?';
                        optional[n + 1] = '\0';
                        free(ret_type);
                        ret_type = optional;
                        p->current = lexer_next_token(p->lexer);
                    }
                }
            }
        } else if (p->current.type == TOK_SYMBOL) {

            /* Bare symbol NOT after -> — could be a named param or an
             * anonymous typed param (uppercase = type only, e.g. Int).  */
            char *sym  = my_strdup(p->current.value);
            p->current = lexer_next_token(p->lexer);
            if (count >= capacity) {
                capacity = capacity == 0 ? 4 : capacity * 2;
                params   = realloc(params, sizeof(ASTParam) * capacity);
            }
            /* Heuristic: starts with uppercase -> type-only anonymous param */
            bool is_type_only = is_arrow_sig || (sym[0] >= 'A' && sym[0] <= 'Z');
            if (is_type_only) {
                char gen_name[32];
                snprintf(gen_name, sizeof(gen_name), "__p_%d", count);
                params[count].name      = my_strdup(gen_name);
                params[count].type_name = expand_ptr_type(sym);
                free(sym);
                params[count].is_rest   = false;
                params[count].is_anon   = true;
            } else {
                params[count].name      = sym;
                /* Bare lowercase param — assign fresh type variable */
                char tvar[8];
                snprintf(tvar, sizeof(tvar), "%c", 'a' + (g_typevar_counter++ % 26));
                params[count].type_name = my_strdup(tvar);
                params[count].is_rest   = false;
                params[count].is_anon   = false;
            }
            count++;


        } else {
            compiler_error(p->current.line, p->current.column,
                           "Unexpected token in function signature");
        }
    }

    // Consume optional `-> ReturnType` that follows the last parameter
    // (common when the last param is a rest param and the loop broke early)
    if (p->current.type == TOK_ARROW ||
        p->current.type == TOK_EFFECT_ARROW) {
        if (p->current.type == TOK_EFFECT_ARROW) {
            has_effect_arrows = true;
            if (count > 0) {
                free(params[count - 1].effect_name);
                params[count - 1].effect_name = my_strdup(p->current.value);
            } else {
                free(nullary_effect_name);
                nullary_effect_name = my_strdup(p->current.value);
            }
        }
        p->current = lexer_next_token(p->lexer);

        bool has_arrow_inside = false;
        bool is_parenthesized = false;

        if (p->current.type == TOK_LPAREN) {
            is_parenthesized = true;
            Lexer peek_lex = *p->lexer;
            Token peek_tok = lexer_next_token(&peek_lex);
            int peek_depth = 0;
            while (peek_tok.type != TOK_RPAREN && peek_tok.type != TOK_EOF) {
                if (peek_tok.type == TOK_LPAREN) peek_depth++;
                if (peek_tok.type == TOK_RPAREN && peek_depth > 0) peek_depth--;
                if (peek_tok.type == TOK_ARROW && peek_depth == 0) {
                    has_arrow_inside = true;
                    free(peek_tok.value);
                    break;
                }
                free(peek_tok.value);
                peek_tok = lexer_next_token(&peek_lex);
            }
            if (!has_arrow_inside) free(peek_tok.value);
        }

        if (is_parenthesized) {
            p->current = lexer_next_token(p->lexer); /* skip '(' */
            char type_buf[512] = {0};
            int depth = 0;
            while (!(p->current.type == TOK_RPAREN && depth == 0) && p->current.type != TOK_EOF) {
                if (p->current.type == TOK_LPAREN) depth++;
                if (p->current.type == TOK_RPAREN) depth--;
                const char *tok_str = p->current.value ? p->current.value
                                    : (p->current.type == TOK_ARROW ? "->" : NULL);
                if (tok_str) {
                    size_t cur_len = strlen(type_buf);
                    size_t tok_len = strlen(tok_str);
                    if (cur_len > 0 && cur_len + 1 < sizeof(type_buf)) {
                        type_buf[cur_len++] = ' ';
                        type_buf[cur_len] = '\0';
                    }
                    if (cur_len + tok_len < sizeof(type_buf)) {
                        memcpy(type_buf + cur_len, tok_str, tok_len + 1);
                    }
                }
                p->current = lexer_next_token(p->lexer);
            }
            if (p->current.type == TOK_RPAREN) {
                p->current = lexer_next_token(p->lexer); /* skip ')' */
            }
            free(ret_type);
            char wrapped[560];
            snprintf(wrapped, sizeof(wrapped), "(%s)", type_buf);
            ret_type = my_strdup(wrapped);
        } else {
            char type_buf[512] = {0};
            int depth = 0;
            while (p->current.type != TOK_EOF) {
                if (p->current.type == TOK_LPAREN || p->current.type == TOK_LBRACKET || p->current.type == TOK_LBRACE || p->current.type == TOK_HASH_LBRACE) depth++;
                if ((p->current.type == TOK_RPAREN || p->current.type == TOK_RBRACKET || p->current.type == TOK_RBRACE) && depth > 0) depth--;

                if (depth == 0 && (p->current.type == TOK_RPAREN ||
                    p->current.type == TOK_ARROW ||
                    (p->current.type == TOK_SYMBOL && p->current.value &&
                     strcmp(p->current.value, "where") == 0))) break;

                const char *tok_str = p->current.value ? p->current.value
                                    : (p->current.type == TOK_ARROW ? "->" : NULL);
                if (tok_str) {
                    if (type_buf[0]) strncat(type_buf, " ", sizeof(type_buf) - strlen(type_buf) - 1);
                    strncat(type_buf, tok_str, sizeof(type_buf) - strlen(type_buf) - 1);
                }
                p->current = lexer_next_token(p->lexer);
            }
            free(ret_type);
            if (type_buf[0] != '\0') {
                ret_type = my_strdup(type_buf);
            }
        }
    }

    char **qualifier_rows = NULL;
    char **qualifier_traits = NULL;
    size_t qualifier_count = 0;
    if (p->current.type == TOK_SYMBOL && p->current.value &&
            strcmp(p->current.value, "where") == 0) {
        p->current = lexer_next_token(p->lexer);
        while (p->current.type != TOK_RPAREN &&
               p->current.type != TOK_EOF) {
            if (p->current.type != TOK_SYMBOL || !p->current.value ||
                    strcmp(p->current.value, ",") == 0 ||
                    strcmp(p->current.value, "and") == 0)
                READER_ERROR(p->current.line, p->current.column,
                    "expected effect row name after 'where'");
            char *row = my_strdup(p->current.value);
            p->current = lexer_next_token(p->lexer);
            if (p->current.type != TOK_SYMBOL || !p->current.value ||
                    strcmp(p->current.value, "has") != 0)
                READER_ERROR(p->current.line, p->current.column,
                    "expected 'has' after effect row '%s'", row);
            p->current = lexer_next_token(p->lexer);
            if (p->current.type != TOK_SYMBOL || !p->current.value)
                READER_ERROR(p->current.line, p->current.column,
                    "expected trait name after '%s has'", row);
            char *trait = my_strdup(p->current.value);
            char **grown_rows = realloc(
                qualifier_rows,
                (qualifier_count + 1) * sizeof(*qualifier_rows));
            char **grown_traits = realloc(
                qualifier_traits,
                (qualifier_count + 1) * sizeof(*qualifier_traits));
            if (!row || !trait || !grown_rows || !grown_traits)
                READER_ERROR(p->current.line, p->current.column,
                    "out of memory while parsing effect qualification");
            qualifier_rows = grown_rows;
            qualifier_traits = grown_traits;
            qualifier_rows[qualifier_count] = row;
            qualifier_traits[qualifier_count] = trait;
            qualifier_count++;
            p->current = lexer_next_token(p->lexer);
            if (p->current.type == TOK_SYMBOL && p->current.value &&
                    (strcmp(p->current.value, ",") == 0 ||
                     strcmp(p->current.value, "and") == 0)) {
                p->current = lexer_next_token(p->lexer);
                continue;
            }
            break;
        }
    }

    if (p->current.type != TOK_RPAREN)
        compiler_error(p->current.line, p->current.column,
                       "Expected ')' to close function signature");
    p->current = lexer_next_token(p->lexer);

    /* Preserve the effect on a zero-argument signature in the return-type
     * spelling consumed by HM/codegen.  `[] -io-> T` therefore elaborates to
     * the same semantic type as the surface `IO T` sugar, without creating a
     * value parameter. */
    if (count == 0 && nullary_effect_name && ret_type) {
        size_t effect_len = strlen(nullary_effect_name);
        size_t ret_len = strlen(ret_type);
        char *effect_ret = malloc(effect_len + ret_len + 5);
        if (!effect_ret)
            compiler_error(p->current.line, p->current.column,
                           "out of memory while parsing effect signature");
        snprintf(effect_ret, effect_len + ret_len + 5, "-%s-> %s",
                 nullary_effect_name, ret_type);
        free(ret_type);
        ret_type = effect_ret;
    }
    free(nullary_effect_name);

    *out_params      = params;
    *out_count       = count;
    *out_return_type = ret_type;
    if (out_has_effect_arrows)
        *out_has_effect_arrows = has_effect_arrows;
    *out_qualifier_rows = qualifier_rows;
    *out_qualifier_traits = qualifier_traits;
    *out_qualifier_count = qualifier_count;
}

static AST *parse_lambda(Parser *p) {
    if (p->current.type != TOK_LPAREN) {
        compiler_error(p->current.line, p->current.column,
                       "Expected '(' after 'lambda'");
    }
    p->current = lexer_next_token(p->lexer);

    ASTParam *params   = NULL;
    int       count    = 0;
    char     *ret_type = NULL;
    bool      has_effect_arrows = false;
    char    **qualifier_rows = NULL;
    char    **qualifier_traits = NULL;
    size_t    qualifier_count = 0;
    parse_fn_signature(
        p, &params, &count, &ret_type, &has_effect_arrows,
        &qualifier_rows, &qualifier_traits, &qualifier_count);

    char *docstring = NULL;
    if (p->current.type == TOK_STRING) {
        bool has_pmatch = false;
        Lexer peek_lex = *p->lexer;
        Token peek_tok = lexer_next_token(&peek_lex);
        bool has_body = peek_tok.type != TOK_RPAREN && peek_tok.type != TOK_EOF;
        int depth = 0;
        while (!(peek_tok.type == TOK_RPAREN && depth == 0) && peek_tok.type != TOK_EOF && peek_tok.type != TOK_KEYWORD) {
            if (peek_tok.type == TOK_LPAREN || peek_tok.type == TOK_LBRACKET) depth++;
            if ((peek_tok.type == TOK_RPAREN || peek_tok.type == TOK_RBRACKET) && depth > 0) depth--;
            if (depth == 0 && (peek_tok.type == TOK_ARROW || peek_tok.type == TOK_PIPE ||
                               (peek_tok.type == TOK_SYMBOL && peek_tok.value && strcmp(peek_tok.value, "|") == 0))) {
                has_pmatch = true;
                free(peek_tok.value);
                break;
            }
            free(peek_tok.value);
            peek_tok = lexer_next_token(&peek_lex);
        }
        if (!has_pmatch) free(peek_tok.value);

        if (!has_pmatch && has_body) {
            docstring  = my_strdup(p->current.value);
            p->current = lexer_next_token(p->lexer);
        }
    }

    // Collect multiple body expressions — last one is the return value.
    // If the body starts with pmatch clauses (arrow at depth 0 before ')')
    // desugar them into a single if-chain body expression.
    AST **body_exprs = NULL;
    int   body_count = 0;
    AST  *pattern_match = NULL;

    // Peek ahead to detect pmatch body: look for '->' at depth 0 before ')'
    bool lambda_has_pmatch = false;
    if (p->current.type != TOK_RPAREN && p->current.type != TOK_EOF) {
        if (p->current.type == TOK_ARROW) {
            lambda_has_pmatch = true;
        } else {
            /* scan forward from current token */
            int depth = 0;
            /* We need to scan starting from p->current without consuming it.
             * Clone the lexer and scan from there. */
            Lexer scan_lex = *p->lexer;
            Token scan_tok = p->current;
            if (scan_tok.value) scan_tok.value = my_strdup(scan_tok.value);
            while (!(scan_tok.type == TOK_RPAREN && depth == 0) &&
                   scan_tok.type != TOK_EOF     &&
                   scan_tok.type != TOK_KEYWORD) {
                if (scan_tok.type == TOK_LPAREN ||
                    scan_tok.type == TOK_LBRACKET) depth++;
                if ((scan_tok.type == TOK_RPAREN ||
                     scan_tok.type == TOK_RBRACKET) && depth > 0) depth--;
                if (scan_tok.type == TOK_ARROW && depth == 0) {
                    lambda_has_pmatch = true;
                    free(scan_tok.value);
                    break;
                }
                if ((scan_tok.type == TOK_PIPE || (scan_tok.type == TOK_SYMBOL && scan_tok.value && strcmp(scan_tok.value, "|") == 0)) && depth == 0) {
                    lambda_has_pmatch = true;
                    free(scan_tok.value);
                    break;
                }
                free(scan_tok.value);
                scan_tok = lexer_next_token(&scan_lex);
            }
            if (!lambda_has_pmatch) free(scan_tok.value);
        }
    }

    g_scope_depth++;
    if (lambda_has_pmatch && count > 0) {
        /* Parse clauses using the same param count as the lambda */
        AST *pm = parse_pmatch_clauses(p, count);
        pm->line = p->current.line;
        pm->column = p->current.column;
        pmatch_validate_ignored_signature_params(pm, params, count);
        pmatch_rename_anon_params(pm, params, count);
        pattern_match = ast_clone(pm);
        AST *desugared = pmatch_desugar(pm, params, count);
        for (int _i = 0; _i < pm->pmatch.clause_count; _i++) {
            ASTPMatchClause *cl = &pm->pmatch.clauses[_i];
            for (int _j = 0; _j < cl->pattern_count; _j++)
                ast_pattern_free(&cl->patterns[_j]);
            free(cl->patterns);
        }
        free(pm->pmatch.clauses);
        free(pm);
        body_exprs    = malloc(sizeof(AST*));
        body_exprs[0] = desugared;
        body_count    = 1;
        /* parse_pmatch_clauses stopped at ')' but did NOT consume it.
         * Consume it now — this closes the (lambda ...) form. */
        if (p->current.type == TOK_RPAREN)
        {
            int close_col = p->current.column + 1;
            p->current = lexer_next_token(p->lexer);
            if (desugared)
                desugared->end_column = close_col;
        }
    } else {
        while (p->current.type != TOK_RPAREN &&
               p->current.type != TOK_EOF    &&
               p->current.type != TOK_KEYWORD) {
            body_exprs = realloc(body_exprs, sizeof(AST*) * (body_count + 1));
            body_exprs[body_count++] = parse_expr(p);
        }
        /* consume the closing ')' of (lambda ...) */
        int close_col = 0;
        if (p->current.type == TOK_RPAREN)
        {
            close_col = p->current.column + 1;
            p->current = lexer_next_token(p->lexer);
        }
        if (close_col > 0 && body_count > 0)
            body_exprs[body_count - 1]->end_column = close_col;
    }
    g_scope_depth--;

    if (body_count == 0) {
        compiler_error(p->current.line, p->current.column,
                       "lambda body cannot be empty");
    }
    AST *body = body_exprs[body_count - 1];

    AST *result = ast_new_lambda(params, count, ret_type, docstring, NULL, false,
                                  body, body_exprs, body_count);
    result->lambda.has_effect_arrows = has_effect_arrows;
    result->lambda.effect_qualifier_rows = qualifier_rows;
    result->lambda.effect_qualifier_traits = qualifier_traits;
    result->lambda.effect_qualifier_count = qualifier_count;
    result->lambda.pattern_match = pattern_match;
    if (body && body->end_column > 0)
        result->end_column = body->end_column;
    free(docstring);
    free(ret_type);
    return result;
}

typedef struct {
    char *docstring;
    char *alias_name;
    bool naked;
    bool naked_set;    // whether :naked was explicitly provided
    size_t consumed;   // how many items were consumed
} DefineMetadata;

// Scans items[start .. end-1] for optional metadata before the body.
// The LAST item is always the body — we scan everything before it.
/* peek_has_body: scan forward from the current lexer state to decide
 * whether there is a non-metadata, non-closing token before ')'/EOF.
 * Returns true  -> something that looks like a body follows.
 * Returns false -> only metadata keywords / closing paren / EOF follow.
 * Used to distinguish a lone bare string (= body) from a prefix docstring
 * that is followed by a parameter clause or expression body.              */
static bool peek_has_body(Parser *p) {
    Lexer peek_lex = *p->lexer;
    Token peek_tok = p->current;
    if (peek_tok.value) peek_tok.value = my_strdup(peek_tok.value);
    int depth = 0;
    while (peek_tok.type != TOK_EOF) {
        if (peek_tok.type == TOK_RPAREN && depth == 0) {
            free(peek_tok.value);
            return false;
        }
        if (peek_tok.type == TOK_LPAREN || peek_tok.type == TOK_LBRACKET ||
            peek_tok.type == TOK_LBRACE || peek_tok.type == TOK_HASH_LBRACE) depth++;
        if ((peek_tok.type == TOK_RPAREN || peek_tok.type == TOK_RBRACKET ||
             peek_tok.type == TOK_RBRACE) && depth > 0) depth--;
        /* An arrow at depth 0 means a parameter clause or pmatch clause follows */
        if (depth == 0 && peek_tok.type == TOK_ARROW) {
            free(peek_tok.value);
            return true;
        }
        /* A pipe at depth 0 means pmatch clauses follow */
        if (depth == 0 && (peek_tok.type == TOK_PIPE ||
            (peek_tok.type == TOK_SYMBOL && peek_tok.value &&
             strcmp(peek_tok.value, "|") == 0))) {
            free(peek_tok.value);
            return true;
        }
        /* A keyword that is NOT a metadata keyword means body follows */
        if (depth == 0 && peek_tok.type == TOK_KEYWORD) {
            bool is_meta = (peek_tok.value &&
                           (strcmp(peek_tok.value, "doc")   == 0 ||
                            strcmp(peek_tok.value, "alias") == 0 ||
                            strcmp(peek_tok.value, "naked") == 0));
            free(peek_tok.value);
            if (!is_meta) return true;
            /* skip the metadata keyword and its argument */
            peek_tok = lexer_next_token(&peek_lex);
            if (peek_tok.type == TOK_STRING || peek_tok.type == TOK_SYMBOL) {
                free(peek_tok.value);
                peek_tok = lexer_next_token(&peek_lex);
            }
            continue;
        }
        /* Any non-keyword, non-string, non-closing token at depth 0 is a body */
        if (depth == 0 &&
            peek_tok.type != TOK_STRING &&
            peek_tok.type != TOK_KEYWORD) {
            free(peek_tok.value);
            return true;
        }
        /* A bare string at depth 0 — keep scanning; if only metadata and ')' follow
         * then this string IS the body; if something else follows it is a docstring */
        free(peek_tok.value);
        peek_tok = lexer_next_token(&peek_lex);
    }
    free(peek_tok.value);
    return false;
}

static DefineMetadata parse_define_metadata(Parser *p) {
    DefineMetadata m = {NULL, NULL, false, false, 0};

    while (true) {
        /* :doc "string" — explicit docstring keyword, always consumed as metadata */
        if (p->current.type == TOK_KEYWORD &&
            strcmp(p->current.value, "doc") == 0) {
            p->current = lexer_next_token(p->lexer);
            if (p->current.type == TOK_STRING) {
                free(m.docstring);
                m.docstring = my_strdup(p->current.value);
                p->current  = lexer_next_token(p->lexer);
            }
            m.consumed++;
            continue;
        }

        /* :alias symbol */
        if (p->current.type == TOK_KEYWORD &&
            strcmp(p->current.value, "alias") == 0) {
            p->current = lexer_next_token(p->lexer);
            if (p->current.type == TOK_SYMBOL) {
                size_t old_len = m.alias_name ? strlen(m.alias_name) : 0;
                size_t add_len = strlen(p->current.value);
                m.alias_name = realloc(m.alias_name,
                                       old_len + (old_len ? 1 : 0) + add_len + 1);
                if (old_len) m.alias_name[old_len++] = '\n';
                memcpy(m.alias_name + old_len, p->current.value, add_len + 1);
                p->current   = lexer_next_token(p->lexer);
            }
            m.consumed++;
            continue;
        }

        /* :naked True / :naked False */
        if (p->current.type == TOK_KEYWORD &&
            strcmp(p->current.value, "naked") == 0) {
            p->current = lexer_next_token(p->lexer);
            if (p->current.type == TOK_SYMBOL) {
                if (strcmp(p->current.value, "True") == 0) {
                    m.naked     = true;
                    m.naked_set = true;
                    p->current  = lexer_next_token(p->lexer);
                } else if (strcmp(p->current.value, "False") == 0) {
                    m.naked     = false;
                    m.naked_set = true;
                    p->current  = lexer_next_token(p->lexer);
                } else {
                    compiler_error(p->current.line, p->current.column,
                                   ":naked requires True or False");
                }
            } else {
                compiler_error(p->current.line, p->current.column,
                               ":naked requires True or False");
            }
            m.consumed++;
            continue;
        }

        /* Bare string — only treat as metadata docstring if something
         * that looks like a body (arrow, pmatch pipe, expression) follows.
         * If the string is the last thing before ')' or EOF it is the body,
         * not a docstring, so we stop and let the caller parse it.         */
        if (p->current.type == TOK_STRING && !m.docstring) {
            Lexer next_lex = *p->lexer;
            Token next_tok = lexer_next_token(&next_lex);
            bool string_is_pattern = next_tok.type == TOK_ARROW;
            free(next_tok.value);
            if (string_is_pattern) break;

            Lexer saved_lex = *p->lexer;
            Token saved_cur = p->current;
            char *s = my_strdup(p->current.value);
            p->current = lexer_next_token(p->lexer);

            if (!peek_has_body(p)) {
                /* Nothing body-like follows — restore, this string is the body */
                *p->lexer  = saved_lex;
                p->current = saved_cur;
                free(s);
                break;
            }
            m.docstring = s;
            m.consumed++;
            continue;
        }

        break; /* not a metadata token — must be the body */
    }

    return m;
}

static AST *build_let(ASTParam *params, int param_count,
                      AST **inits,
                      AST **body_exprs, int body_count,
                      int line, int col) {
    AST *lam = ast_new_lambda(params, param_count, NULL,
                               NULL, NULL, false,
                               body_exprs[body_count - 1],
                               body_exprs, body_count);
    lam->line   = line;
    lam->column = col;

    AST *call = ast_new_list();
    ast_list_append(call, lam);
    for (int i = 0; i < param_count; i++)
        ast_list_append(call, inits[i]);
    call->line   = line;
    call->column = col;
    return call;
}

static AST *parse_cond(Parser *p) {

    if (p->current.type == TOK_RPAREN || p->current.type == TOK_EOF) {
        compiler_error(p->current.line, p->current.column,
                       "'cond' requires at least one clause");
    }

    if (p->current.type != TOK_LBRACKET) {
        compiler_error(p->current.line, p->current.column,
                       "'cond' clauses must use bracket syntax [test body...]");
    }

    int clause_line = p->current.line;
    int clause_col  = p->current.column;

    p->current = lexer_next_token(p->lexer); // consume '['

    // Check for 'else'
    bool is_else = (p->current.type == TOK_SYMBOL &&
                    strcmp(p->current.value, "else") == 0);

    if (is_else) {
        p->current = lexer_next_token(p->lexer); // consume 'else'

        AST **body = NULL;
        int   body_count = 0;
        int   body_cap   = 0;
        while (p->current.type != TOK_RBRACKET && p->current.type != TOK_EOF) {
            DA_PUSH(body, body_count, body_cap, parse_expr(p));
        }
        if (p->current.type != TOK_RBRACKET)
            compiler_error(p->current.line, p->current.column,
                           "Expected ']' to close 'else' clause");
        p->current = lexer_next_token(p->lexer); // consume ']'

        if (p->current.type != TOK_RPAREN)
            compiler_error(p->current.line, p->current.column,
                           "Expected ')' after 'else' clause — 'else' must be last");
        p->current = lexer_next_token(p->lexer); // consume ')'

        if (body_count == 0)
            compiler_error(clause_line, clause_col,
                           "'else' clause requires at least one expression");

        if (body_count == 1) {
            AST *r = body[0];
            free(body);
            return r;
        }

        AST *begin = ast_new_list();
        ast_list_append(begin, ast_new_symbol("begin"));
        for (int i = 0; i < body_count; i++)
            ast_list_append(begin, body[i]);
        free(body);
        begin->line   = clause_line;
        begin->column = clause_col;
        return begin;
    }

    // Normal clause: parse test expression
    AST *test = parse_expr(p);

    // Short form: [test] with no body
    if (p->current.type == TOK_RBRACKET) {
        p->current = lexer_next_token(p->lexer); // consume ']'

        AST *rest = NULL;
        if (p->current.type != TOK_RPAREN)
            rest = parse_cond(p);
        else
            p->current = lexer_next_token(p->lexer); // consume ')'

        if (!rest)
            return test;

        // (let ([__cond_tmp_N test]) (if __cond_tmp_N __cond_tmp_N rest))
        static int cond_tmp_counter = 0;
        char tmp_name[32];
        snprintf(tmp_name, sizeof(tmp_name), "__cond_tmp_%d", cond_tmp_counter++);

        ASTParam *params = malloc(sizeof(ASTParam));
        params[0].name      = strdup(tmp_name);
        params[0].type_name = NULL;

        AST *if_node = ast_new_list();
        ast_list_append(if_node, ast_new_symbol("if"));
        ast_list_append(if_node, ast_new_symbol(tmp_name));
        ast_list_append(if_node, ast_new_symbol(tmp_name));
        ast_list_append(if_node, rest);
        if_node->line   = clause_line;
        if_node->column = clause_col;

        AST **inits      = malloc(sizeof(AST*));      inits[0]      = test;
        AST **body_exprs = malloc(sizeof(AST*));      body_exprs[0] = if_node;
        return build_let(params, 1, inits, body_exprs, 1, clause_line, clause_col);
    }

    // Check for => operator
    bool is_arrow = (p->current.type == TOK_SYMBOL &&
                     strcmp(p->current.value, "=>") == 0);

    if (is_arrow) {
        p->current = lexer_next_token(p->lexer); // consume '=>'

        AST *fn = parse_expr(p);

        if (p->current.type != TOK_RBRACKET)
            compiler_error(p->current.line, p->current.column,
                           "Expected ']' after function in '=>' clause");
        p->current = lexer_next_token(p->lexer); // consume ']'

        AST *rest = NULL;
        if (p->current.type != TOK_RPAREN)
            rest = parse_cond(p);
        else
            p->current = lexer_next_token(p->lexer); // consume ')'

        static int arrow_tmp_counter = 0;
        char tmp_name[32];
        snprintf(tmp_name, sizeof(tmp_name), "__cond_arrow_%d", arrow_tmp_counter++);

        // (fn __cond_arrow_N)
        AST *call = ast_new_list();
        ast_list_append(call, fn);
        ast_list_append(call, ast_new_symbol(tmp_name));
        call->line   = clause_line;
        call->column = clause_col;

        // (if __cond_arrow_N (fn __cond_arrow_N) rest)
        AST *if_node = ast_new_list();
        ast_list_append(if_node, ast_new_symbol("if"));
        ast_list_append(if_node, ast_new_symbol(tmp_name));
        ast_list_append(if_node, call);
        if (rest)
            ast_list_append(if_node, rest);
        if_node->line   = clause_line;
        if_node->column = clause_col;

        ASTParam *params = malloc(sizeof(ASTParam));
        params[0].name      = strdup(tmp_name);
        params[0].type_name = NULL;

        AST **inits      = malloc(sizeof(AST*));      inits[0]      = test;
        AST **body_exprs = malloc(sizeof(AST*));      body_exprs[0] = if_node;
        return build_let(params, 1, inits, body_exprs, 1, clause_line, clause_col);
    }

    // Normal clause: [test body...]
    AST **body = NULL;
    int   body_count = 0;
    int   body_cap   = 0;
    while (p->current.type != TOK_RBRACKET && p->current.type != TOK_EOF) {
        DA_PUSH(body, body_count, body_cap, parse_expr(p));
    }
    if (p->current.type != TOK_RBRACKET)
        compiler_error(p->current.line, p->current.column,
                       "Expected ']' to close cond clause");
    p->current = lexer_next_token(p->lexer); // consume ']'

    AST *rest = NULL;
    if (p->current.type != TOK_RPAREN)
        rest = parse_cond(p);
    else
        p->current = lexer_next_token(p->lexer); // consume ')'

    AST *then;
    if (body_count == 0) {
        then = test;
    } else if (body_count == 1) {
        then = body[0];
        free(body);
    } else {
        then = ast_new_list();
        ast_list_append(then, ast_new_symbol("begin"));
        for (int i = 0; i < body_count; i++)
            ast_list_append(then, body[i]);
        free(body);
        then->line   = clause_line;
        then->column = clause_col;
    }

    AST *if_node = ast_new_list();
    ast_list_append(if_node, ast_new_symbol("if"));
    ast_list_append(if_node, test);
    ast_list_append(if_node, then);
    if (rest)
        ast_list_append(if_node, rest);
    if_node->line   = clause_line;
    if_node->column = clause_col;
    return if_node;
}

static AST *desugar_cond_clauses(AST **clauses, int count, int line, int col) {
    if (count == 0) {
        // No more clauses — return 0 as fallthrough (should be unreachable
        // since pmatch always adds a final wildcard/undefined clause)
        return ast_new_number(0, "0");
    }

    AST *clause = clauses[0];
    if (clause->type != AST_LIST || clause->list.count < 2)
        return desugar_cond_clauses(clauses + 1, count - 1, line, col);

    AST *guard = clause->list.items[0];
    int  nbody = (int)clause->list.count - 1;

    // else clause
    if (guard->type == AST_SYMBOL && strcmp(guard->symbol, "else") == 0) {
        if (nbody == 1) return ast_clone(clause->list.items[1]);
        AST *begin = ast_new_list();
        ast_list_append(begin, ast_new_symbol("begin"));
        for (int i = 0; i < nbody; i++)
            ast_list_append(begin, ast_clone(clause->list.items[1 + i]));
        return begin;
    }

    AST *then;
    if (nbody == 1) {
        then = ast_clone(clause->list.items[1]);
    } else {
        then = ast_new_list();
        ast_list_append(then, ast_new_symbol("begin"));
        for (int i = 0; i < nbody; i++)
            ast_list_append(then, ast_clone(clause->list.items[1 + i]));
    }

    AST *rest = desugar_cond_clauses(clauses + 1, count - 1, line, col);

    AST *if_node = ast_new_list();
    ast_list_append(if_node, ast_new_symbol("if"));
    ast_list_append(if_node, ast_clone(guard));
    ast_list_append(if_node, then);
    ast_list_append(if_node, rest);
    if_node->line   = line;
    if_node->column = col;
    return if_node;
}

AST *desugar_cond_ast(AST *cond_list) {
    if (!cond_list || cond_list->type != AST_LIST || cond_list->list.count < 2)
        return cond_list;
    // items[0] is "cond", items[1..] are clauses
    int   nclause = (int)cond_list->list.count - 1;
    AST **clauses = &cond_list->list.items[1];
    return desugar_cond_clauses(clauses, nclause,
                                cond_list->line, cond_list->column);
}


// Desugar a synthetically built (let ([n e]...) body) AST_LIST
// into a build_let lambda-call. The input list owns its children —
// we steal them so do NOT free the input after calling this.
AST *desugar_let_ast(AST *let_list) {
    // let_list->list.items:
    //   [0] = symbol "let"
    //   [1] = list of binding pairs ([name expr]...)
    //   [2..] = body expressions
    if (!let_list || let_list->type != AST_LIST || let_list->list.count < 3)
        return let_list;

    AST *bindings_node = let_list->list.items[1];

    ASTParam *params     = NULL;
    int       param_count = 0;
    AST     **inits      = NULL;
    int       init_count = 0;

    for (size_t i = 0; i < bindings_node->list.count; i++) {
        AST *pair = bindings_node->list.items[i];
        if (pair->type != AST_LIST || pair->list.count < 2) continue;
        char *bname = my_strdup(pair->list.items[0]->symbol);
        AST  *init  = pair->list.items[1];
        // steal init from pair so it isn't freed with let_list
        pair->list.items[1] = NULL;

        params = realloc(params, sizeof(ASTParam) * (param_count + 1));
        params[param_count].name      = bname;
        params[param_count].type_name = NULL;
        params[param_count].is_rest   = false;
        params[param_count].is_anon   = false;
        param_count++;

        inits = realloc(inits, sizeof(AST*) * (init_count + 1));
        inits[init_count++] = init;
    }

    int   body_count = (int)let_list->list.count - 2;
    AST **body_exprs = malloc(sizeof(AST*) * (body_count ? body_count : 1));
    for (int i = 0; i < body_count; i++) {
        body_exprs[i] = let_list->list.items[2 + i];
        // steal from let_list
        let_list->list.items[2 + i] = NULL;
    }

    int line = let_list->line, col = let_list->column;
    for (int i = 0; i < param_count; i++)
        fprintf(stderr, "  param[%d] name='%s' type_name='%s'\n",
                i,
                params[i].name ? params[i].name : "NULL",
                params[i].type_name ? params[i].type_name : "NULL");
    return build_let(params, param_count, inits, body_exprs, body_count, line, col);
}

static bool is_infix_operator_symbol(const char *s) {
    return s &&
           (strcmp(s, "*") == 0 ||
            strcmp(s, "/") == 0 ||
            strcmp(s, "%") == 0 ||
            strcmp(s, "+") == 0 ||
            strcmp(s, "++") == 0 ||
            strcmp(s, "-") == 0 ||
            strcmp(s, "=") == 0 ||
            strcmp(s, "!=") == 0 ||
            strcmp(s, "<") == 0 ||
            strcmp(s, ">") == 0 ||
            strcmp(s, "<=") == 0 ||
            strcmp(s, ">=") == 0 ||
            strcmp(s, "&&") == 0 ||
            strcmp(s, "$") == 0 ||
            strcmp(s, "mod") == 0 ||
            strcmp(s, "and") == 0 ||
            strcmp(s, "or") == 0);
}

static bool reader_is_tuple_separator(Parser *p) {
    return p &&
           p->current.type == TOK_SYMBOL &&
           p->current.value &&
           strcmp(p->current.value, ",") == 0;
}

static bool reader_is_tuple_element_boundary(Parser *p) {
    if (!p)
        return true;

    return reader_is_tuple_separator(p) ||
           p->current.type == TOK_RPAREN ||
           p->current.type == TOK_EOF ||
           p->current.type == TOK_DOTDOT;
}

static bool reader_paren_has_top_level_comma(Parser *p) {
    if (!p || !p->lexer)
        return false;

    Lexer look = *p->lexer;
    Token tok = p->current;
    bool owned = false;
    int depth = 1;

    for (;;) {
        if (tok.type == TOK_EOF) {
            if (owned) free(tok.value);
            return false;
        }

        if (depth == 1 &&
            tok.type == TOK_SYMBOL &&
            tok.value &&
            strcmp(tok.value, ",") == 0) {
            if (owned) free(tok.value);
            return true;
        }

        if (tok.type == TOK_LPAREN ||
            tok.type == TOK_LBRACKET ||
            tok.type == TOK_LBRACE ||
            tok.type == TOK_HASH_LBRACE ||
            tok.type == TOK_QUASI_OPEN ||
            tok.type == TOK_UNQUOTE_OPEN) {
            depth++;
        } else if (tok.type == TOK_RPAREN ||
                   tok.type == TOK_RBRACKET ||
                   tok.type == TOK_RBRACE ||
                   tok.type == TOK_QUASI_CLOSE) {
            depth--;
            if (depth == 0) {
                if (owned) free(tok.value);
                return false;
            }
        }

        if (owned) free(tok.value);
        tok = lexer_next_token(&look);
        owned = true;
    }
}

static AST *reader_parse_tuple_element(Parser *p) {
    AST *first = parse_expr(p);

    if (reader_is_tuple_element_boundary(p))
        return first;

    AST *call = ast_new_list();
    call->line = first->line;
    call->column = first->column;
    call->end_column = first->end_column;
    ast_list_append(call, first);

    while (!reader_is_tuple_element_boundary(p)) {
        AST *arg = parse_expr(p);
        call->end_column = arg->end_column;
        ast_list_append(call, arg);
    }

    return call;
}

static void reader_error_message_trim_space(SB *out) {
    while (out->len > 0 && out->data[out->len - 1] == ' ')
        out->len--;
    out->data[out->len] = '\0';
}

static void reader_error_message_atom(SB *out,
                                      bool *need_space,
                                      const char *text) {
    if (!text || !text[0])
        return;

    if (*need_space && out->len > 0)
        sb_putc(out, ' ');

    sb_puts(out, text);
    *need_space = true;
}

static void reader_error_message_open(SB *out,
                                      bool *need_space,
                                      const char *text) {
    if (*need_space && out->len > 0)
        sb_putc(out, ' ');

    sb_puts(out, text);
    *need_space = false;
}

static void reader_error_message_close(SB *out,
                                       bool *need_space,
                                       const char *text) {
    reader_error_message_trim_space(out);
    sb_puts(out, text);
    *need_space = true;
}

static void reader_error_message_append_token(SB *out,
                                              bool *need_space,
                                              const Token *tok) {
    char tmp[16];

    switch (tok->type) {
    case TOK_LPAREN:
        reader_error_message_open(out, need_space, "(");
        break;
    case TOK_LBRACKET:
        reader_error_message_open(out, need_space, "[");
        break;
    case TOK_LBRACE:
        reader_error_message_open(out, need_space, "{");
        break;
    case TOK_HASH_LBRACE:
        reader_error_message_open(out, need_space, "#{");
        break;
    case TOK_RPAREN:
        reader_error_message_close(out, need_space, ")");
        break;
    case TOK_RBRACKET:
        reader_error_message_close(out, need_space, "]");
        break;
    case TOK_RBRACE:
        reader_error_message_close(out, need_space, "}");
        break;
    case TOK_ARROW:
        reader_error_message_atom(out, need_space, "->");
        break;
    case TOK_DOTDOT:
        reader_error_message_atom(out, need_space, "..");
        break;
    case TOK_DOT:
        reader_error_message_atom(out, need_space, ".");
        sb_puts(out, tok->value);
        break;
    case TOK_COLON:
        reader_error_message_atom(out, need_space, ":");
        break;
    case TOK_KEYWORD:
        if (*need_space && out->len > 0)
            sb_putc(out, ' ');
        sb_putc(out, ':');
        sb_puts(out, tok->value);
        *need_space = true;
        break;
    case TOK_SYMBOL:
        if (tok->value && strcmp(tok->value, ",") == 0) {
            reader_error_message_trim_space(out);
            sb_puts(out, ", ");
            *need_space = false;
        } else {
            reader_error_message_atom(out, need_space, tok->value);
        }
        break;
    case TOK_NUMBER:
    case TOK_STRING:
    case TOK_PATH:
        reader_error_message_atom(out, need_space, tok->value);
        break;
    case TOK_CHAR:
        tmp[0] = '\'';
        tmp[1] = tok->value ? tok->value[0] : '?';
        tmp[2] = '\'';
        tmp[3] = '\0';
        reader_error_message_atom(out, need_space, tmp);
        break;
    case TOK_QUOTE:
        reader_error_message_atom(out, need_space, "'");
        break;
    default:
        if (tok->value)
            reader_error_message_atom(out, need_space, tok->value);
        break;
    }
}

static AST *reader_parse_error_list(Parser *p, int start_line, int start_column) {
    p->current = lexer_next_token(p->lexer);

    SB message;
    sb_init(&message);
    bool need_space = false;
    int depth = 0;

    while (p->current.type != TOK_EOF) {
        if (p->current.type == TOK_RPAREN && depth == 0)
            break;

        if (p->current.type == TOK_LPAREN ||
            p->current.type == TOK_LBRACKET ||
            p->current.type == TOK_LBRACE ||
            p->current.type == TOK_HASH_LBRACE) {
            depth++;
        } else if (p->current.type == TOK_RPAREN ||
                   p->current.type == TOK_RBRACKET ||
                   p->current.type == TOK_RBRACE) {
            if (depth > 0)
                depth--;
        }

        reader_error_message_append_token(&message, &need_space, &p->current);
        p->current = lexer_next_token(p->lexer);
    }

    if (p->current.type != TOK_RPAREN) {
        sb_free(&message);
        compiler_error(p->current.line, p->current.column,
                       "Expected ')' to close error expression");
    }

    reader_error_message_trim_space(&message);
    if (message.len == 0) {
        sb_free(&message);
        compiler_error(start_line, start_column,
                       "error requires a message");
    }

    int end_column = p->current.column + 1;
    p->current = lexer_next_token(p->lexer);

    AST *call = ast_new_list();
    AST *head = ast_new_symbol("error");
    AST *arg = ast_new_string(message.data);

    head->line = start_line;
    head->column = start_column + 1;
    head->end_column = head->column + 5;
    arg->line = start_line;
    arg->column = head->end_column + 1;
    arg->end_column = end_column - 1;

    ast_list_append(call, head);
    ast_list_append(call, arg);
    call->line = start_line;
    call->column = start_column;
    call->end_column = end_column;

    sb_free(&message);
    return call;
}

static const char *data_type_token_text(const Token *tok) {
    if (tok->value) return tok->value;
    switch (tok->type) {
    case TOK_LPAREN: return "(";
    case TOK_RPAREN: return ")";
    case TOK_LBRACKET: return "[";
    case TOK_RBRACKET: return "]";
    case TOK_ARROW: return "->";
    case TOK_DOT: return ".";
    case TOK_COLON: return ":";
    default: return "";
    }
}

static void data_type_append(char *buf, size_t cap, const char *text) {
    if (!text || !text[0]) return;
    size_t len = strlen(buf);
    bool close = strcmp(text, ")") == 0 || strcmp(text, "]") == 0;
    bool open_after = len > 0 && (buf[len - 1] == '(' || buf[len - 1] == '[');
    if (len && !close && !open_after) strncat(buf, " ", cap - strlen(buf) - 1);
    strncat(buf, text, cap - strlen(buf) - 1);
}

static char *parse_data_type_line(Parser *p, int source_line) {
    char buf[1024] = {0};
    int depth = 0;
    while (p->current.type != TOK_EOF &&
           !(p->current.type == TOK_RPAREN && depth == 0) &&
           (depth > 0 || p->current.line == source_line)) {
        if (p->current.type == TOK_LPAREN || p->current.type == TOK_LBRACKET)
            depth++;
        data_type_append(buf, sizeof(buf), data_type_token_text(&p->current));
        if (p->current.type == TOK_RPAREN || p->current.type == TOK_RBRACKET)
            depth--;
        p->current = lexer_next_token(p->lexer);
    }
    return my_strdup(buf);
}

static bool data_at_constructor_signature(Parser *p) {
    if (!p) return false;
    Lexer look = *p->lexer;
    if (p->current.type == TOK_SYMBOL || p->current.type == TOK_DOT) {
        Token next = lexer_next_token(&look);
        bool result = next.type == TOK_COLON;
        free(next.value);
        return result;
    }
    if (p->current.type == TOK_LBRACKET) {
        Token close = lexer_next_token(&look);
        Token colon = lexer_next_token(&look);
        bool result = close.type == TOK_RBRACKET && colon.type == TOK_COLON;
        free(close.value); free(colon.value);
        return result;
    }
    return false;
}

static char *parse_data_kind(Parser *p, int source_line) {
    char buf[1024] = {0};
    int depth = 0;
    while (p->current.type != TOK_EOF &&
           !(p->current.type == TOK_RPAREN && depth == 0) &&
           !(depth == 0 && data_at_constructor_signature(p)) &&
           (depth > 0 || p->current.line == source_line)) {
        if (p->current.type == TOK_LPAREN || p->current.type == TOK_LBRACKET) depth++;
        data_type_append(buf, sizeof(buf), data_type_token_text(&p->current));
        if (p->current.type == TOK_RPAREN || p->current.type == TOK_RBRACKET) depth--;
        p->current = lexer_next_token(p->lexer);
    }
    return my_strdup(buf);
}

static void data_constructor_split_part(ASTDataConstructor *ctor,
                                        const char *sig, size_t len) {
    while (len && *sig == ' ') { sig++; len--; }
    while (len && sig[len - 1] == ' ') len--;
    if (len >= 2 && sig[0] == '(' && sig[len - 1] == ')') {
        int outer_depth = 0;
        bool wraps = true;
        for (size_t i = 0; i < len; i++) {
            if (sig[i] == '(') outer_depth++;
            else if (sig[i] == ')') outer_depth--;
            if (outer_depth == 0 && i + 1 < len) { wraps = false; break; }
        }
        if (wraps) {
            data_constructor_split_part(ctor, sig + 1, len - 2);
            return;
        }
    }
    int depth = 0;
    for (size_t i = 0; i + 3 < len; i++) {
        if (sig[i] == '(' || sig[i] == '[') depth++;
        else if (sig[i] == ')' || sig[i] == ']') depth--;
        bool arrow = depth == 0 && i + 3 < len &&
                     sig[i] == ' ' && sig[i + 1] == '-' &&
                     sig[i + 2] == '>' && sig[i + 3] == ' ';
        if (arrow) {
            size_t end = i;
            while (end && sig[end - 1] == ' ') end--;
            ctor->field_types = realloc(ctor->field_types,
                sizeof(char *) * (size_t)(ctor->field_count + 1));
            ctor->field_types[ctor->field_count++] = my_strndup(sig, end);
            data_constructor_split_part(ctor, sig + i + 4, len - i - 4);
            return;
        }
    }
    ctor->result_type = my_strndup(sig, len);
}

static void data_constructor_split_signature(ASTDataConstructor *ctor) {
    if (!ctor || !ctor->type_signature) return;
    data_constructor_split_part(ctor, ctor->type_signature,
                                strlen(ctor->type_signature));
}

static AST *parse_list(Parser *p) {
    int start_line = p->current.line;
    int start_column = p->current.column;

    AST *list = ast_new_list();

    p->current = lexer_next_token(p->lexer);

    if (p->current.type == TOK_SYMBOL &&
        p->current.value &&
        strcmp(p->current.value, "error") == 0) {
        ast_free(list);
        return reader_parse_error_list(p, start_line, start_column);
    }

    // Detect  (lambda ...)
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "lambda") == 0) {
        p->current = lexer_next_token(p->lexer);
        AST *lam = parse_lambda(p);

        /* parse_lambda already consumed the closing ')' for both
         * pmatch and normal bodies — do NOT consume it again here. */
        ast_free(list);
        lam->line       = start_line;
        lam->column     = start_column;
        return lam;
    }

    // Detect (cond [clause...] ...)
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "cond") == 0) {
        p->current = lexer_next_token(p->lexer);
        ast_free(list);
        AST *result = parse_cond(p);
        result->line   = start_line;
        result->column = start_column;
        return result;
    }

    // Detect (match target with clauses...)
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "match") == 0) {
        p->current = lexer_next_token(p->lexer);

        AST *target = parse_expr(p);

        if (p->current.type != TOK_SYMBOL || strcmp(p->current.value, "with") != 0) {
            compiler_error(p->current.line, p->current.column,
                           "Expected 'with' after match expression");
        }
        p->current = lexer_next_token(p->lexer);

        AST *pm = parse_pmatch_clauses(p, 1);
        if (!pm || pm->type != AST_PMATCH || pm->pmatch.clause_count == 0) {
            compiler_error(start_line, start_column,
                           "match expression requires at least one clause");
        }

        ASTParam *pm_params = malloc(sizeof(ASTParam));
        pm_params[0].name = my_strdup("__match_target");
        pm_params[0].type_name = NULL;
        pm_params[0].is_rest = false;
        pm_params[0].is_anon = true;

        AST *desugared = pmatch_desugar(pm, pm_params, 1);

        for (int _i = 0; _i < pm->pmatch.clause_count; _i++) {
            ASTPMatchClause *cl = &pm->pmatch.clauses[_i];
            for (int _j = 0; _j < cl->pattern_count; _j++) {
                ast_pattern_free(&cl->patterns[_j]);
            }
            free(cl->patterns);
        }
        free(pm->pmatch.clauses);
        free(pm);

        AST **body_exprs = malloc(sizeof(AST*));
        body_exprs[0] = desugared;
        AST *lam = ast_new_lambda(pm_params, 1, NULL, NULL, NULL, false, desugared, body_exprs, 1);

        AST *call = ast_new_list();
        ast_list_append(call, lam);
        ast_list_append(call, target);

        call->line = start_line;
        call->column = start_column;
        call->end_column = desugared->end_column;

        if (p->current.type != TOK_RPAREN) {
            compiler_error(p->current.line, p->current.column,
                           "Expected ')' to close match expression");
        }
        p->current = lexer_next_token(p->lexer);

        ast_free(list);
        return call;
    }

    if (p->current.type == TOK_SYMBOL &&
        (strcmp(p->current.value, "let") == 0 ||
         strcmp(p->current.value, "let*") == 0 ||
         strcmp(p->current.value, "letrec") == 0)) {
        bool is_sequential = (strcmp(p->current.value, "let*") == 0);
        bool is_letrec = (strcmp(p->current.value, "letrec") == 0);
        p->current = lexer_next_token(p->lexer);

        // Support both (let ([x e] ...) body) and (let [x e] body)
        bool single_binding = (p->current.type == TOK_LBRACKET);
        if (!single_binding) {
            if (p->current.type != TOK_LPAREN)
                compiler_error(p->current.line, p->current.column,
                               "Expected '(' or '[' after 'let'");
            p->current = lexer_next_token(p->lexer);
        }

        ASTParam *params  = NULL;
        int       param_count = 0;
        int       param_cap   = 0;
        AST     **inits   = NULL;
        int       init_count = 0;
        int       init_cap   = 0;

        if (single_binding) {
            // (let [x e] body) — single binding, no outer parens
            if (p->current.type != TOK_LBRACKET)
                compiler_error(p->current.line, p->current.column,
                               "Expected '[' in let binding");
            p->current = lexer_next_token(p->lexer);
            if (p->current.type != TOK_SYMBOL)
                compiler_error(p->current.line, p->current.column,
                               "Expected symbol in let binding");
            char *bname = strdup(p->current.value);
            register_local_func_arity(bname, 0);
            p->current = lexer_next_token(p->lexer);
            AST *init_expr = parse_expr(p);
            if (p->current.type != TOK_RBRACKET)
                compiler_error(p->current.line, p->current.column,
                               "Expected ']' after let binding value");
            p->current = lexer_next_token(p->lexer);
            ASTParam p_item = {
                .name = bname,
                .type_name = NULL,
                .is_rest = false,
                .is_anon = false,
                .binder_id = 0,
            };
            DA_PUSH(params, param_count, param_cap, p_item);
            DA_PUSH(inits, init_count, init_cap, init_expr);
        } else {
            while (p->current.type != TOK_RPAREN && p->current.type != TOK_EOF) {
                /* Accept Guile/Scheme's parenthesized binding spelling as
                 * well as Monad's bracket form: (let ((x expr)) body). */
                TokenType binding_close = TOK_RBRACKET;
                if (p->current.type == TOK_LPAREN)
                    binding_close = TOK_RPAREN;
                else if (p->current.type != TOK_LBRACKET)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected '[' or '(' in let binding");
                p->current = lexer_next_token(p->lexer);
                if (p->current.type != TOK_SYMBOL)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected symbol in let binding");
                char *bname = strdup(p->current.value);
                register_local_func_arity(bname, 0);
                p->current = lexer_next_token(p->lexer);
                AST *init_expr = parse_expr(p);
                if (p->current.type != binding_close)
                    compiler_error(p->current.line, p->current.column,
                                   binding_close == TOK_RPAREN
                                       ? "Expected ')' after let binding value"
                                       : "Expected ']' after let binding value");
                p->current = lexer_next_token(p->lexer);
                ASTParam p_item = {
                    .name = bname,
                    .type_name = NULL,
                    .is_rest = false,
                    .is_anon = false,
                    .binder_id = 0,
                };
                DA_PUSH(params, param_count, param_cap, p_item);
                DA_PUSH(inits, init_count, init_cap, init_expr);
            }
            p->current = lexer_next_token(p->lexer); // consume ')'
        }

        AST **body_exprs = NULL;
        int   body_count = 0;
        int   body_cap   = 0;
        while (p->current.type != TOK_RPAREN && p->current.type != TOK_EOF) {
            DA_PUSH(body_exprs, body_count, body_cap, parse_expr(p));
        }

        if (body_count == 0)
            compiler_error(p->current.line, p->current.column, "let body cannot be empty");
        p->current = lexer_next_token(p->lexer); // consume final ')'

        ast_free(list);
        if (is_letrec) {
            /* letrec: desugar to ((lambda () (begin (def name val) ... body)))
             * This perfectly leverages native recursion in define/def while
             * maintaining strict scoping, avoiding set! and dummy value hacks! */
            AST *begin = ast_new_list();
            ast_list_append(begin, ast_new_symbol("begin"));
            for (int i = 0; i < param_count; i++) {
                AST *defnode = ast_new_list();
                ast_list_append(defnode, ast_new_symbol("def"));
                ast_list_append(defnode, ast_new_symbol(params[i].name));
                ast_list_append(defnode, inits[i]);
                ast_list_append(begin, defnode);
            }
            for (int i = 0; i < body_count; i++)
                ast_list_append(begin, body_exprs[i]);

            AST **lam_body = malloc(sizeof(AST*));
            lam_body[0] = begin;
            AST *lam = ast_new_lambda(NULL, 0, NULL, NULL, NULL, false, begin, lam_body, 1);

            AST *call = ast_new_list();
            ast_list_append(call, lam);

            free(body_exprs);
            for (int i = 0; i < param_count; i++) free(params[i].name);
            free(params);
            free(inits);

            call->line   = start_line;
            call->column = start_column;
            return call;
        }
        if (!is_sequential || param_count <= 1) {
            return build_let(params, param_count, inits, body_exprs, body_count, start_line, start_column);
        }
        /* let* — desugar into nested single-binding lets, right to left.
         * (let* ([a e1] [b e2] [c e3]) body)
         * => (let ([a e1]) (let ([b e2]) (let ([c e3]) body))) */
        AST **inner_body   = body_exprs;
        int   inner_count  = body_count;
        for (int i = param_count - 1; i >= 0; i--) {
            ASTParam *p_single = malloc(sizeof(ASTParam));
            p_single[0] = params[i];
            AST **init_single = malloc(sizeof(AST*));
            init_single[0] = inits[i];
            AST *nested = build_let(p_single, 1, init_single,
                                    inner_body, inner_count,
                                    start_line, start_column);
            inner_body  = malloc(sizeof(AST*));
            inner_body[0] = nested;
            inner_count   = 1;
        }
        free(params);
        free(inits);
        return inner_body[0];
    }

///// Define

    // Detect (var name value) / (var [name :: Type] value) — mutable
    // top-level or local variable declaration. Mirrors the existing
    // "define name value" / "define [name :: Type] value" value-path
    // below, but is recorded under the head symbol "var" instead of
    // "define" so semantic analysis can tell mutable bindings apart
    // from immutable ones without any new AST struct fields.
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "var") == 0) {
        p->current = lexer_next_token(p->lexer); // consume 'var'

        AST *var_name_ast;

        if (p->current.type == TOK_LBRACKET) {
            int bracket_line = p->current.line;
            int bracket_col  = p->current.column;
            p->current = lexer_next_token(p->lexer); // consume '['
            if (p->current.type != TOK_SYMBOL)
                compiler_error(p->current.line, p->current.column,
                               "Expected variable name in typed var binding");
            AST *bracket_list = ast_new_list();
            bracket_list->line   = bracket_line;
            bracket_list->column = bracket_col;
            AST *nm = ast_new_symbol(p->current.value);
            nm->line   = p->current.line;
            nm->column = p->current.column;
            ast_list_append(bracket_list, nm);
            p->current = lexer_next_token(p->lexer); // consume name

            if ((p->current.type == TOK_SYMBOL &&
                 (strcmp(p->current.value, "::") == 0 ||
                  strcmp(p->current.value, ":") == 0)) ||
                p->current.type == TOK_ARROW) {
                bool is_arrow = (p->current.type == TOK_ARROW);
                ast_list_append(bracket_list, ast_new_symbol(is_arrow ? "->" : "::"));
                p->current = lexer_next_token(p->lexer); // consume ':', '::', or '->'
                if (is_arrow) {
                    while (p->current.type != TOK_RBRACKET &&
                           p->current.type != TOK_EOF) {
                        const char *tv = p->current.value
                            ? p->current.value
                            : (p->current.type == TOK_ARROW ? "->" : NULL);
                        if (tv) ast_list_append(bracket_list, ast_new_symbol(tv));
                        p->current = lexer_next_token(p->lexer);
                    }
                } else {
                    while (p->current.type != TOK_RBRACKET &&
                           p->current.type != TOK_EOF) {
                        if (p->current.type == TOK_SYMBOL) {
                            ast_list_append(bracket_list, ast_new_symbol(p->current.value));
                        } else if (p->current.type == TOK_NUMBER) {
                            AST *num = ast_new_number(0.0, p->current.value);
                            const char *v = p->current.value;
                            if (v[0] == '0' && (v[1] == 'x' || v[1] == 'X')) {
                                num->raw_int = strtoull(v, NULL, 16);
                                num->has_raw_int = true;
                                num->number = (double)(uint64_t)num->raw_int;
                            } else if (strchr(v, '.') || strchr(v, 'e')) {
                                num->number = atof(v);
                            } else {
                                num->raw_int = strtoull(v, NULL, 10);
                                num->has_raw_int = true;
                                num->number = (double)num->raw_int;
                            }
                            ast_list_append(bracket_list, num);
                        } else {
                            break;
                        }
                        p->current = lexer_next_token(p->lexer);
                        if (p->current.type == TOK_SYMBOL &&
                            (strcmp(p->current.value, "::") == 0 ||
                             strcmp(p->current.value, ":") == 0)) {
                            ast_list_append(bracket_list, ast_new_symbol("::"));
                            p->current = lexer_next_token(p->lexer);
                        }
                    }
                }
            }
            if (p->current.type != TOK_RBRACKET)
                compiler_error(p->current.line, p->current.column,
                               "Expected ']' to close typed var binding");
            p->current = lexer_next_token(p->lexer); // consume ']'
            var_name_ast = bracket_list;
        } else if (p->current.type == TOK_SYMBOL) {
            var_name_ast = ast_new_symbol(p->current.value);
            var_name_ast->line   = p->current.line;
            var_name_ast->column = p->current.column;
            register_local_func_arity(p->current.value, 0);
            p->current = lexer_next_token(p->lexer);
        } else {
            compiler_error(p->current.line, p->current.column,
                           "Expected variable name after 'var'");
        }

        AST *var_value_ast = parse_expr(p);

        if (p->current.type != TOK_RPAREN) {
            compiler_error(p->current.line, p->current.column,
                           "Expected ')' to close var");
        }
        int var_end_col = p->current.column + 1;
        p->current = lexer_next_token(p->lexer);

        AST *var_result = ast_new_list();
        ast_list_append(var_result, ast_new_symbol("define"));
        ast_list_append(var_result, var_name_ast);
        ast_list_append(var_result, var_value_ast);

        ast_free(list);
        var_result->line       = start_line;
        var_result->column     = start_column;
        var_result->end_column = var_end_col;
        return var_result;
    }

    // Detect (def ...) inside functions — local binding
    bool _came_from_def = false;
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "def") == 0) {
        if (g_scope_depth == 0) {
            compiler_error(p->current.line, p->current.column,
                "can't use 'def' for top-level definitions, use 'define' instead");
        }
        _came_from_def = true;
        p->current.value = realloc(p->current.value, 8);
        strcpy(p->current.value, "define");
    }

    // Detect (define (fname params...) body) - short-form function definition
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "define") == 0) {
        if (g_scope_depth > 0 && !_came_from_def) {
            /* Allow (define [name :: Type] value) inside a function body:
             * this form is produced by wisp-expanding  def name :: [N]
             * (typed local array binding).  The bracket distinguishes it
             * from a bare (define name value) which is always an error here. */
            Lexer peek_lex = *p->lexer;
            Token peek_tok = lexer_next_token(&peek_lex);
            bool is_typed_local = (peek_tok.type == TOK_LBRACKET);
            free(peek_tok.value);
            if (!is_typed_local) {
                compiler_error(p->current.line, p->current.column,
                    "can't use 'define' inside a function body, use 'def' instead");
            }
            _came_from_def = true;
        }

        // Peek ahead to see if it's (define (fname ...) or (define name ...)
        p->current = lexer_next_token(p->lexer);

        // Check if next token is '[' with no '->' inside — typed variable binding
        // e.g. (define [bufffer :: Arr :: 256 :: U8] [])
        if (p->current.type == TOK_LBRACKET) {
            Lexer peek_lex = *p->lexer;
            Token peek_tok = p->current;
            bool has_arrow = false;
            int peek_depth = 0;
            while (peek_tok.type != TOK_EOF) {
                if (peek_tok.type == TOK_LBRACKET) peek_depth++;
                if (peek_tok.type == TOK_RBRACKET) { peek_depth--; if (peek_depth <= 0) break; }
                if (peek_tok.type == TOK_ARROW) { has_arrow = true; break; }
                free(peek_tok.value);
                peek_tok = lexer_next_token(&peek_lex);
            }
            free(peek_tok.value);
            if (!has_arrow) {
                /* No arrow — fall through to the existing [name :: Type] variable
                 * binding path below which already builds bracket_list correctly
                 * and passes the full type annotation to codegen via name_ast.  */
                goto define_value_path;
            }
            /* Has arrow — fall through to function definition parsing below */
        }

        // Check if next token is '(' (function definition)
        if (p->current.type == TOK_LPAREN) {
            // Parse as (define (fname signature...) metadata? body)
            p->current = lexer_next_token(p->lexer); // consume '('

            // Get function name
            if (p->current.type != TOK_SYMBOL) {
                compiler_error(p->current.line, p->current.column,
                               "Expected function name after (define (");
            }
            AST *fname = ast_new_symbol(p->current.value);
            fname->line       = p->current.line;
            fname->column     = p->current.column;
            fname->end_column = p->current.column + strlen(p->current.value);
            p->current = lexer_next_token(p->lexer);

            // Parse signature
            ASTParam *params = NULL;
            int       count  = 0;
            char     *ret_type = NULL;
            bool      has_effect_arrows = false;
            char    **qualifier_rows = NULL;
            char    **qualifier_traits = NULL;
            size_t    qualifier_count = 0;
            parse_fn_signature(
                p, &params, &count, &ret_type, &has_effect_arrows,
                &qualifier_rows, &qualifier_traits, &qualifier_count);
            register_local_func_arity(fname->symbol, count);

            // Parse optional metadata BEFORE body
            // Skip metadata scan when zero params — the next expression
            // is always the body, never a docstring, since there is nothing
            // for a docstring to document before the body in a zero-param form.
            DefineMetadata meta = {NULL, NULL, false, false, 0};
            if (count > 0) {
                meta = parse_define_metadata(p);
            }
            while (parser_current_is_line_directive(p))
                parser_skip_line_directive(p);

            // Body
            AST **body_exprs = NULL;
            int   body_count = 0;
            int   body_cap   = 0;
            AST  *pattern_match = NULL;
            g_scope_depth++;

            // Pattern matching sugar: body does not start with (
            if (ret_type != NULL &&
                p->current.type != TOK_RPAREN &&
                p->current.type != TOK_EOF) {

                /* Peek ahead to confirm '->' exists at depth 0 before
                 * entering pmatch mode. A plain expression body (e.g.
                 * just `x`) has no '->' and must be parsed normally. */
                bool body_has_arrow = (p->current.type == TOK_ARROW ||
                                       p->current.type == TOK_PIPE  ||
                                       (p->current.type == TOK_SYMBOL &&
                                        p->current.value &&
                                        strcmp(p->current.value, "|") == 0));
                {
                    Lexer peek_lex = *p->lexer;
                    /* Start peeking from NEXT token — do NOT free p->current.value
                     * since p->current is still live and will be parsed below. */
                    Token peek_cur = lexer_next_token(&peek_lex);
                    int depth = 0;
                    while (!(peek_cur.type == TOK_RPAREN && depth == 0) &&
                           peek_cur.type != TOK_EOF     &&
                           peek_cur.type != TOK_KEYWORD) {
                        /* Skip #line directive tokens transparently:
                         * (#line N COL) — the lexer normally handles these but
                         * in peek mode we are using a cloned lexer that does NOT
                         * call lexer_next_token's #line handler, so the tokens
                         * leak through as LPAREN + SYMBOL("#line") + NUMBER + NUMBER + RPAREN.
                         * A stray LPAREN from a #line directive inflates depth and
                         * hides the '->' tokens we are looking for at depth 0.
                         * Detect and skip the entire (#line N COL) sequence here. */
                        if (peek_cur.type == TOK_LPAREN) {
                            Lexer tmp_lex = peek_lex;
                            Token tmp_tok = lexer_next_token(&tmp_lex);
                            bool is_line_directive = (tmp_tok.type == TOK_SYMBOL &&
                                                      tmp_tok.value &&
                                                      strcmp(tmp_tok.value, "#line") == 0);
                            free(tmp_tok.value);
                            if (is_line_directive) {
                                /* consume (#line N COL) entirely in peek_lex */
                                free(peek_cur.value);
                                peek_cur = lexer_next_token(&peek_lex); /* '#line' */
                                free(peek_cur.value);
                                peek_cur = lexer_next_token(&peek_lex); /* N */
                                free(peek_cur.value);
                                peek_cur = lexer_next_token(&peek_lex); /* COL */
                                free(peek_cur.value);
                                peek_cur = lexer_next_token(&peek_lex); /* ')' */
                                free(peek_cur.value);
                                peek_cur = lexer_next_token(&peek_lex); /* next real token */
                                continue;
                            }
                        }
                        if (peek_cur.type == TOK_LPAREN ||
                            peek_cur.type == TOK_LBRACKET) depth++;
                        if ((peek_cur.type == TOK_RPAREN ||
                             peek_cur.type == TOK_RBRACKET) && depth > 0) depth--;
                        if (peek_cur.type == TOK_ARROW && depth == 0) {
                            body_has_arrow = true;
                            free(peek_cur.value);
                            break;
                        }
                        if ((peek_cur.type == TOK_PIPE || (peek_cur.type == TOK_SYMBOL && peek_cur.value && strcmp(peek_cur.value, "|") == 0)) && depth == 0) {
                            body_has_arrow = true;
                            free(peek_cur.value);
                            break;
                        }
                        free(peek_cur.value);
                        peek_cur = lexer_next_token(&peek_lex);
                    }
                    if (!body_has_arrow) free(peek_cur.value);
                }
                if (body_has_arrow) {
                    AST *pm = parse_pmatch_clauses(p, count);
                    pm->line = fname->line;
                    pm->column = fname->column;
                    pmatch_validate_ignored_signature_params(pm, params, count);
                    pmatch_rename_anon_params(pm, params, count);
                    pattern_match = ast_clone(pm);
                    ASTParam *pm_params = params;
                    AST *desugared = pmatch_desugar(pm, pm_params, count);
                    for (int _i = 0; _i < pm->pmatch.clause_count; _i++) {
                        ASTPMatchClause *cl = &pm->pmatch.clauses[_i];
                        for (int _j = 0; _j < cl->pattern_count; _j++)
                            ast_pattern_free(&cl->patterns[_j]);
                        free(cl->patterns);
                    }
                    free(pm->pmatch.clauses);
                    free(pm);
                    body_cap = 1;
                    body_exprs = malloc(sizeof(AST*) * body_cap);
                    body_exprs[0] = desugared;
                    body_count = 1;
                } else {
                    while (p->current.type != TOK_RPAREN &&
                           p->current.type != TOK_EOF    &&
                           p->current.type != TOK_KEYWORD) {
                        DA_PUSH(body_exprs, body_count, body_cap, parse_expr(p));
                    }
                }
            }
            /* Fall-through: parse remaining body expressions if not already
             * handled by pmatch (body_count == 0 means nothing parsed yet). */
            while (parser_current_is_line_directive(p))
                parser_skip_line_directive(p);
            while (p->current.type != TOK_RPAREN &&
                   p->current.type != TOK_EOF    &&
                   p->current.type != TOK_KEYWORD) {
                AST *e = parse_expr(p);
                /* Skip #line directive nodes that leaked through as AST_LIST
                 * with head symbol "#line" — they are location markers only. */
                if (e->type == AST_LIST && e->list.count >= 1 &&
                    e->list.items[0]->type == AST_SYMBOL &&
                    strcmp(e->list.items[0]->symbol, "#line") == 0) {
                    ast_free(e);
                    continue;
                }
                DA_PUSH(body_exprs, body_count, body_cap, e);
            }
            g_scope_depth--;
            if (body_count == 0) {
                compiler_error(p->current.line, p->current.column,
                               "function body cannot be empty");
            }
            AST *body = body_exprs[body_count - 1];  // last expr = return value


            // Parse optional metadata AFTER body
            DefineMetadata meta2 = parse_define_metadata(p);
            if (meta2.docstring)  { free(meta.docstring);  meta.docstring  = meta2.docstring;  meta2.docstring  = NULL; }
            if (meta2.alias_name) { free(meta.alias_name); meta.alias_name = meta2.alias_name; meta2.alias_name = NULL; }
            if (meta2.naked_set)  { meta.naked = meta2.naked; meta.naked_set = true;}
            free(meta2.docstring);
            free(meta2.alias_name);

            // Expect closing ')' for the define
            if (p->current.type != TOK_RPAREN) {
                compiler_error(p->current.line, p->current.column,
                               "Expected ')' after define body");
            }
            int end_column = p->current.column + 1;
            p->current = lexer_next_token(p->lexer);

            // Validate naked functions have at least one (asm ...) block
            if (meta.naked) {
                bool has_asm = false;

                if (body->type == AST_ASM) {
                    has_asm = true;
                } else if (body->type == AST_LIST) {
                    for (size_t i = 0; i < body->list.count; i++) {
                        if (body->list.items[i]->type == AST_ASM) {
                            has_asm = true;
                            break;
                        }
                    }
                }

                if (!has_asm) {
                    compiler_error(body->line, body->column,
                                   "naked function '%s' must contain at least one "
                                   "(asm ...) block to manage the prologue and epilogue manually. ",
                                   fname->symbol);
                }
            }

            AST *lambda = ast_new_lambda(params, count, ret_type,
                                         meta.docstring, meta.alias_name, meta.naked,
                                         body, body_exprs, body_count);
            lambda->lambda.has_effect_arrows = has_effect_arrows;
            lambda->lambda.effect_qualifier_rows = qualifier_rows;
            lambda->lambda.effect_qualifier_traits = qualifier_traits;
            lambda->lambda.effect_qualifier_count = qualifier_count;
            lambda->lambda.pattern_match = pattern_match;

            free(meta.docstring);
            free(meta.alias_name);

            lambda->line       = fname->line;
            lambda->column     = fname->column;
            lambda->end_column = end_column;

            AST *result = ast_new_list();
            ast_list_append(result, ast_new_symbol("define"));
            ast_list_append(result, fname);
            ast_list_append(result, lambda);

            result->line       = start_line;
            result->column     = start_column;
            result->end_column = end_column;

            ast_free(list);
            return result;

        } else {
            // (define name value [:doc ""] [:alias sym])
          define_value_path:;
            AST *name_ast;
            char *inline_alias = NULL;

            if (p->current.type == TOK_LBRACKET) {
                int bracket_line = p->current.line;
                int bracket_col  = p->current.column;
                p->current = lexer_next_token(p->lexer); // consume '['
                if (p->current.type != TOK_SYMBOL)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected variable name in typed define");
                /* Build a list AST [name :: Type] so parse_type_annotation works */
                AST *bracket_list = ast_new_list();
                bracket_list->line   = bracket_line;
                bracket_list->column = bracket_col;
                name_ast = ast_new_symbol(p->current.value);
                name_ast->line   = p->current.line;
                name_ast->column = p->current.column;
                ast_list_append(bracket_list, name_ast);
                p->current = lexer_next_token(p->lexer); // consume name
                /* Value bindings may spell an exported alias directly in the
                 * bracket form: [ascii-name unicode-alias :: Type].  Keep the
                 * alias as define metadata while retaining the canonical
                 * binding name in the type annotation list. */
                if (p->current.type == TOK_SYMBOL && p->current.value &&
                    strcmp(p->current.value, ":") != 0 &&
                    strcmp(p->current.value, "::") != 0) {
                    Lexer saved_lex = *p->lexer;
                    Token peek_alias = lexer_next_token(p->lexer);
                    bool followed_by_separator =
                        peek_alias.type == TOK_COLON ||
                        peek_alias.type == TOK_ARROW ||
                        (peek_alias.type == TOK_SYMBOL && peek_alias.value &&
                         strcmp(peek_alias.value, "::") == 0);
                    free(peek_alias.value);
                    *p->lexer = saved_lex;
                    if (followed_by_separator) {
                        inline_alias = my_strdup(p->current.value);
                        p->current = lexer_next_token(p->lexer);
                    }
                }
                if (p->current.type == TOK_COLON ||
                    (p->current.type == TOK_SYMBOL &&
                     (strcmp(p->current.value, "::") == 0 ||
                      strcmp(p->current.value, ":") == 0)) ||
                    p->current.type == TOK_ARROW) {
                    bool is_arrow = (p->current.type == TOK_ARROW);
                    ast_list_append(bracket_list, ast_new_symbol(is_arrow ? "->" : "::"));
                    p->current = lexer_next_token(p->lexer); // consume ':', '::', or '->'
                    /* [name -> T] is sugar for [name :: Pointer :: T] */
                    if (is_arrow) {
                        /* collect all tokens until ']' */
                        while (p->current.type != TOK_RBRACKET &&
                               p->current.type != TOK_EOF) {
                            const char *tv = p->current.value
                                ? p->current.value
                                : (p->current.type == TOK_ARROW ? "->" : NULL);
                            if (tv) ast_list_append(bracket_list, ast_new_symbol(tv));
                            p->current = lexer_next_token(p->lexer);
                        }
                    } else {
                        /* Collect the full type annotation until the matching
                         * typed-binding ']'. Types may contain parentheses,
                         * nested brackets, arrows, numbers, and separators:
                         *   [x :: (Char)]
                         *   [x :: Arr :: 256 :: U8]
                         *   [x :: (a -> b)]
                         */
                        int type_depth = 0;
                        while (p->current.type != TOK_EOF) {
                            if (p->current.type == TOK_RBRACKET &&
                                type_depth == 0) {
                                break;
                            }

                            if (p->current.type == TOK_LPAREN) {
                                ast_list_append(bracket_list, ast_new_symbol("("));
                                type_depth++;
                                p->current = lexer_next_token(p->lexer);
                                continue;
                            }

                            if (p->current.type == TOK_RPAREN) {
                                ast_list_append(bracket_list, ast_new_symbol(")"));
                                if (type_depth > 0)
                                    type_depth--;
                                p->current = lexer_next_token(p->lexer);
                                continue;
                            }

                            if (p->current.type == TOK_LBRACKET) {
                                ast_list_append(bracket_list, ast_new_symbol("["));
                                type_depth++;
                                p->current = lexer_next_token(p->lexer);
                                continue;
                            }

                            if (p->current.type == TOK_LBRACE) {
                                ast_list_append(bracket_list, ast_new_symbol("{"));
                                type_depth++;
                                p->current = lexer_next_token(p->lexer);
                                continue;
                            }

                            if (p->current.type == TOK_RBRACKET) {
                                ast_list_append(bracket_list, ast_new_symbol("]"));
                                if (type_depth > 0)
                                    type_depth--;
                                p->current = lexer_next_token(p->lexer);
                                continue;
                            }

                            if (p->current.type == TOK_RBRACE) {
                                ast_list_append(bracket_list, ast_new_symbol("}"));
                                if (type_depth > 0)
                                    type_depth--;
                                p->current = lexer_next_token(p->lexer);
                                continue;
                            }

                            if (p->current.type == TOK_ARROW) {
                                ast_list_append(bracket_list, ast_new_symbol("->"));
                                p->current = lexer_next_token(p->lexer);
                                continue;
                            }

                            if (p->current.type == TOK_QUOTE && type_depth > 0) {
                                p->current = lexer_next_token(p->lexer);
                                if (p->current.type != TOK_SYMBOL)
                                    compiler_error(p->current.line,
                                                   p->current.column,
                                                   "symbolic relation roles use 'name notation");
                                ast_list_append(bracket_list,
                                                ast_new_symbol("Symbol"));
                                p->current = lexer_next_token(p->lexer);
                                continue;
                            }

                            if (p->current.type == TOK_COLON) {
                                /* The lexer may expose the two characters of
                                 * `::` as adjacent TOK_COLON tokens.  The
                                 * first one was already consumed as the
                                 * binding separator; do not manufacture a
                                 * second `::` in the canonical AST. */
                                bool previous_is_separator =
                                    bracket_list->list.count > 0 &&
                                    bracket_list->list.items[
                                        bracket_list->list.count - 1]->type == AST_SYMBOL &&
                                    strcmp(bracket_list->list.items[
                                        bracket_list->list.count - 1]->symbol, "::") == 0;
                                if (!previous_is_separator)
                                    ast_list_append(bracket_list, ast_new_symbol("::"));
                                p->current = lexer_next_token(p->lexer);
                                continue;
                            }

                            if (p->current.type == TOK_SYMBOL) {
                                if (strcmp(p->current.value, ":") == 0 ||
                                    strcmp(p->current.value, "::") == 0) {
                                    ast_list_append(bracket_list, ast_new_symbol("::"));
                                } else {
                                    ast_list_append(bracket_list,
                                                    ast_new_symbol(p->current.value));
                                }
                                p->current = lexer_next_token(p->lexer);
                                continue;
                            }

                            if (p->current.type == TOK_NUMBER) {
                                AST *num = ast_new_number(0.0, p->current.value);
                                const char *v = p->current.value;
                                if (v[0] == '0' && (v[1] == 'x' || v[1] == 'X')) {
                                    num->raw_int = strtoull(v, NULL, 16);
                                    num->has_raw_int = true;
                                    num->number = (double)(uint64_t)num->raw_int;
                                } else if (strchr(v, '.') || strchr(v, 'e')) {
                                    num->number = atof(v);
                                } else {
                                    num->raw_int = strtoull(v, NULL, 10);
                                    num->has_raw_int = true;
                                    num->number = (double)num->raw_int;
                                }
                                ast_list_append(bracket_list, num);
                                p->current = lexer_next_token(p->lexer);
                                continue;
                            }

                            break;
                        }
                    }
                }
                if (p->current.type != TOK_RBRACKET)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected ']' to close typed variable binding");
                p->current = lexer_next_token(p->lexer); // consume ']'
                name_ast = bracket_list;
            } else if (p->current.type == TOK_SYMBOL) {
                name_ast = ast_new_symbol(p->current.value);
                name_ast->line   = p->current.line;
                name_ast->column = p->current.column;
                register_local_func_arity(p->current.value, 0);
                p->current = lexer_next_token(p->lexer);
            } else {
                compiler_error(p->current.line, p->current.column,
                               "Expected variable name after define");
            }

            /* Inline type annotation sugar on value defines:
             *   (define name :: Type value)
             *   (define name :: Pointer :: T value)
             *   (define name -> Type value)
             * Consume and discard the annotation; [name :: T] is canonical.
             * Algorithm: consume the separator (:: or ->) then consume
             * symbol tokens as long as the NEXT token is also :: or ->.
             * Stop when next token is not a type separator — it is the value. */
            if (p->current.type == TOK_ARROW ||
                (p->current.type == TOK_SYMBOL && p->current.value &&
                 strcmp(p->current.value, "::") == 0)) {
                p->current = lexer_next_token(p->lexer); /* consume '::' or '->' */
                /* consume type component symbols greedily */
                while (p->current.type == TOK_SYMBOL && p->current.value) {
                    /* peek at the token after this symbol */
                    Lexer saved_lex = *p->lexer;
                    Token peek = lexer_next_token(p->lexer);
                    bool peek_is_sep = (peek.type == TOK_ARROW) ||
                                       (peek.type == TOK_SYMBOL && peek.value &&
                                        strcmp(peek.value, "::") == 0);
                    free(peek.value);
                    *p->lexer = saved_lex;
                    /* consume this type symbol */
                    p->current = lexer_next_token(p->lexer);
                    if (peek_is_sep) {
                        /* consume the separator and continue */
                        p->current = lexer_next_token(p->lexer);
                    } else {
                        /* next is the value expression — stop */
                        break;
                    }
                }
            }

            // Parse the value FIRST — no pre-value metadata scan
            AST *value_ast = parse_expr(p);
            /* Wisp's historical colon-section grouping can wrap an
             * expression judgment in a one-element array.  This is grouping,
             * not a collection value: preserve the judgment as the RHS of
             * the definition so `p = e : T` means `p = (e : T)`. */
            if (value_ast && value_ast->type == AST_ARRAY &&
                value_ast->array.element_count == 1 &&
                value_ast->array.elements[0] &&
                value_ast->array.elements[0]->type == AST_JUDGMENT) {
                AST *judgment = value_ast->array.elements[0];
                free(value_ast->array.elements);
                value_ast->array.elements = NULL;
                value_ast->array.element_count = 0;
                value_ast->array.element_capacity = 0;
                ast_free(value_ast);
                value_ast = judgment;
            }

            /* Skip any #line directive nodes that leaked through */
            while (p->current.type == TOK_LPAREN) {
                /* peek: is it a #line node? */
                Lexer saved_lex = *p->lexer;
                Token saved_cur = p->current;
                Token peek = lexer_next_token(p->lexer);
                if (peek.type == TOK_SYMBOL && peek.value &&
                    strcmp(peek.value, "#line") == 0) {
                    /* consume the whole (#line N COL) */
                    free(peek.value);
                    while (p->current.type != TOK_RPAREN &&
                           p->current.type != TOK_EOF)
                        p->current = lexer_next_token(p->lexer);
                    if (p->current.type == TOK_RPAREN)
                        p->current = lexer_next_token(p->lexer);
                } else {
                    free(peek.value);
                    *p->lexer  = saved_lex;
                    p->current = saved_cur;
                    break;
                }
            }

            // THEN parse metadata after the value
            DefineMetadata meta = parse_define_metadata(p);
            if (!meta.alias_name && inline_alias)
                meta.alias_name = inline_alias;
            else
                free(inline_alias);

            // Also accept a bare string as docstring (wisp style)
            if (!meta.docstring &&
                p->current.type == TOK_STRING) {
                meta.docstring = strdup(p->current.value);
                p->current = lexer_next_token(p->lexer);
            }

            if (p->current.type != TOK_RPAREN) {
                compiler_error(p->current.line, p->current.column,
                               "Expected ')' to close define");
            }

            int end_col = p->current.column + 1;
            p->current = lexer_next_token(p->lexer);

            AST *result = ast_new_list();
            ast_list_append(result, ast_new_symbol("define"));
            ast_list_append(result, name_ast);
            ast_list_append(result, value_ast);

            if (meta.docstring || meta.alias_name) {
                ast_list_append(result,
                                meta.docstring  ? ast_new_string(meta.docstring)
                                : ast_new_symbol("__no_doc__"));
                ast_list_append(result,
                                meta.alias_name ? ast_new_symbol(meta.alias_name)
                                : ast_new_symbol("__no_alias__"));
            }

            free(meta.docstring);
            free(meta.alias_name);

            ast_free(list);
            result->line       = start_line;
            result->column     = start_column;
            result->end_column = end_col;
            return result;
        }
    }

    // Detect (asm mnemonic operand1 operand2 ...)
    // Flat syntax: all tokens are part of one instruction line
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "asm") == 0) {

        int asm_start_line = p->current.line;
        int asm_start_column = p->current.column;

        p->current = lexer_next_token(p->lexer);

        // Collect all tokens as a single flat instruction
        AST *inst_list = ast_new_list();

        while (p->current.type != TOK_RPAREN &&
               p->current.type != TOK_EOF) {

            AST *token = parse_expr(p);
            ast_list_append(inst_list, token);
        }

        if (p->current.type != TOK_RPAREN) {
            compiler_error(p->current.line, p->current.column,
                         "Expected ')' to close asm block");
        }

        int end_column = p->current.column + 1;
        p->current = lexer_next_token(p->lexer);

        // Wrap the single instruction in an array
        AST **instructions = malloc(sizeof(AST *));
        instructions[0] = inst_list;

        AST *asm_node = ast_new_asm(instructions, 1);
        asm_node->line = asm_start_line;
        asm_node->column = asm_start_column;
        asm_node->end_column = end_column;

        ast_free(list);
        return asm_node;
    }

    // Type alias or refinement type
    // (type Code List)                        — simple alias
    // (type Positive { x ∈ Int | (> x 0) })  — refinement type
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "type") == 0) {

        int tline = p->current.line, tcol = p->current.column;
        p->current = lexer_next_token(p->lexer); // consume 'type'

        if (!p->current.value || p->current.type == TOK_EOF ||
            p->current.type == TOK_RPAREN) {
            compiler_error(p->current.line, p->current.column,
                           "Expected type name after 'type'");
        }
        char *type_name = my_strdup(p->current.value);
        if (type_name[0] >= 'a' && type_name[0] <= 'z')
            fprintf(stderr,
                    "%s:%d:%d: warning: type name '%s' should start with a capital letter\n",
                    parser_get_filename(), tline, tcol, type_name);
        p->current = lexer_next_token(p->lexer);
        /* Declaration punctuation is accepted in both mathematical forms:
         * `type T = {...}` and `type T :: {...}`.  It is not part of the
         * represented type and must be consumed before set disambiguation. */
        if (p->current.type == TOK_COLON) {
            p->current = lexer_next_token(p->lexer);
            if (p->current.type == TOK_COLON)
                p->current = lexer_next_token(p->lexer);
        } else if (p->current.type == TOK_SYMBOL && p->current.value &&
                   (strcmp(p->current.value, "=") == 0 ||
                    strcmp(p->current.value, "::") == 0)) {
            p->current = lexer_next_token(p->lexer);
        }

        /* Braced type definitions have two deliberately distinct forms:
         *   { x ∈ Base | predicate }  predicate refinement
         *   {Red Green Blue}          finite union of singleton types
         * parse_set performs the syntactic disambiguation. */
        if (p->current.type == TOK_LBRACE) {
            AST *body = parse_expr(p);
            if (!body || (body->type != AST_REFINEMENT &&
                          body->type != AST_SET &&
                          body->type != AST_RANGE)) {
                compiler_error(p->current.line, p->current.column,
                               "Expected finite type set {v1 v2 ...} or "
                               "refinement {x ∈ T | predicate}");
            }

            if (body->type == AST_RANGE) {
                char integer_base[16];
                int integer_policy = INTEGER_OVERFLOW_TRAP;
                bool bounded_integer = integer_policy_name_parse(
                    type_name, integer_base, sizeof(integer_base),
                    &integer_policy);
                if (!bounded_integer)
                    compiler_error(body->line, body->column,
                                   "Bare bounded ranges require an integer representation type");
                if (p->current.type == TOK_SYMBOL && p->current.value &&
                    (strcmp(p->current.value, "⟲") == 0 ||
                     strcmp(p->current.value, "⊓") == 0 ||
                     strcmp(p->current.value, "?") == 0))
                    p->current = lexer_next_token(p->lexer);
                if (p->current.type != TOK_RPAREN)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected overflow policy or ')' after bounded integer type");
                int end_col = p->current.column + 1;
                p->current = lexer_next_token(p->lexer);
                ast_free(body);
                ast_free(list);
                char hidden_name[64];
                const char *bounded_name = type_name;
                if (strcmp(type_name, integer_base) == 0) {
                    snprintf(hidden_name, sizeof(hidden_name),
                             "Builtin%sPolicy", integer_base);
                    bounded_name = hidden_name;
                }
                AST *bounded = ast_new_refinement(bounded_name, NULL, integer_base,
                                                  NULL, NULL, NULL);
                bounded->line = tline;
                bounded->column = tcol;
                bounded->end_column = end_col;
                free(type_name);
                return bounded;
            }

            if (body->type == AST_SET) {
                if (strcmp(type_name, "◯") == 0) {
                    if (p->current.type != TOK_RPAREN)
                        compiler_error(p->current.line, p->current.column,
                                       "Expected ')' after integer representation set");
                    int end_col = p->current.column + 1;
                    p->current = lexer_next_token(p->lexer);
                    ast_free(body);
                    ast_free(list);
                    AST *family = ast_new_refinement(type_name, NULL, "Int",
                                                     NULL, NULL, NULL);
                    family->line = tline;
                    family->column = tcol;
                    family->end_column = end_col;
                    free(type_name);
                    return family;
                }
                /* Policy-marked bounded integer sets are representation
                 * declarations, not finite enums.  Keep their native storage
                 * type and consume the surface overflow algebra here; later
                 * compiler phases attach the constructor policy. */
                char integer_base[16];
                int integer_policy = INTEGER_OVERFLOW_TRAP;
                bool bounded_integer = body->set.element_count == 1 &&
                    body->set.elements[0]->type == AST_RANGE &&
                    integer_policy_name_parse(type_name, integer_base,
                                              sizeof(integer_base),
                                              &integer_policy);
                if (bounded_integer) {
                    if (p->current.type == TOK_SYMBOL && p->current.value &&
                        (strcmp(p->current.value, "⟲") == 0 ||
                         strcmp(p->current.value, "⊓") == 0 ||
                         strcmp(p->current.value, "?") == 0))
                        p->current = lexer_next_token(p->lexer);
                    if (p->current.type != TOK_RPAREN)
                        compiler_error(p->current.line, p->current.column,
                                       "Expected overflow policy or ')' after bounded integer type");
                    int end_col = p->current.column + 1;
                    p->current = lexer_next_token(p->lexer);
                    ast_free(body);
                    ast_free(list);
                    char hidden_name[64];
                    const char *bounded_name = type_name;
                    if (strcmp(type_name, integer_base) == 0) {
                        snprintf(hidden_name, sizeof(hidden_name),
                                 "Builtin%sPolicy", integer_base);
                        bounded_name = hidden_name;
                    }
                    AST *bounded = ast_new_refinement(bounded_name, NULL,
                                                      integer_base,
                                                      NULL, NULL, NULL);
                    bounded->line = tline;
                    bounded->column = tcol;
                    bounded->end_column = end_col;
                    free(type_name);
                    return bounded;
                }
                /* A closed integral range denotes the corresponding finite
                 * set of singleton types: {m..n} = {m, m+1, ..., n}. */
                if (body->set.element_count == 1 &&
                    body->set.elements[0]->type == AST_RANGE) {
                    AST *range = body->set.elements[0];
                    if (!range->range.start || !range->range.end ||
                        range->range.step ||
                        range->range.start->type != AST_NUMBER ||
                        range->range.end->type != AST_NUMBER ||
                        !range->range.start->has_raw_int ||
                        !range->range.end->has_raw_int)
                        compiler_error(range->line, range->column,
                            "Finite type ranges require closed integral bounds");
                    int64_t lo = (int64_t)range->range.start->raw_int;
                    int64_t hi = (int64_t)range->range.end->raw_int;
                    if (hi < lo || (uint64_t)(hi - lo) > 65535)
                        compiler_error(range->line, range->column,
                            "Finite type range must be ascending and contain at most 65536 members");
                    size_t count = (size_t)(hi - lo) + 1;
                    AST **expanded = malloc(sizeof(AST *) * count);
                    for (size_t i = 0; i < count; i++) {
                        int64_t value = lo + (int64_t)i;
                        expanded[i] = ast_new_number((double)value, NULL);
                        expanded[i]->has_raw_int = true;
                        expanded[i]->raw_int = (uint64_t)value;
                    }
                    ast_free(range);
                    free(body->set.elements);
                    body->set.elements = expanded;
                    body->set.element_count = count;
                    body->set.element_capacity = count;
                }
                if (body->set.element_count == 0)
                    compiler_error(tline, tcol,
                                   "Finite type set '%s' must have at least one member",
                                   type_name);
                for (size_t i = 0; i < body->set.element_count; i++) {
                    ASTType kind = body->set.elements[i]->type;
                    if (kind != AST_SYMBOL && kind != AST_NUMBER &&
                        kind != AST_STRING && kind != AST_CHAR &&
                        kind != AST_KEYWORD) {
                        compiler_error(body->set.elements[i]->line,
                                       body->set.elements[i]->column,
                                       "Finite type-set members must be singleton literals");
                    }
                    if (kind == AST_SYMBOL) {
                        for (size_t j = 0; j < i; j++)
                            if (body->set.elements[j]->type == AST_SYMBOL &&
                                strcmp(body->set.elements[j]->symbol,
                                       body->set.elements[i]->symbol) == 0)
                                compiler_error(body->set.elements[i]->line,
                                               body->set.elements[i]->column,
                                               "Finite type set '%s' has duplicate member '%s'",
                                               type_name,
                                               body->set.elements[i]->symbol);
                    }
                }

                AST **members = body->set.elements;
                size_t member_count = body->set.element_count;
                body->set.elements = NULL;
                body->set.element_count = 0;
                ast_free(body);

                AST *type_set = ast_new_type_set(type_name, members, member_count);
                /* Make the declaration available to later clauses in this
                 * parse unit. dep.c re-registers and validates it as the
                 * semantic authority before accepting the program. */
                if (!finite_type_set_register_ast(type_name, members, member_count))
                    compiler_error(tline, tcol,
                                   "Finite type set '%s' conflicts with an existing definition",
                                   type_name);
                free(type_name);
                if (p->current.type != TOK_RPAREN)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected ')' to close finite type-set definition");
                int end_col = p->current.column + 1;
                p->current = lexer_next_token(p->lexer);
                ast_free(list);
                type_set->line = tline;
                type_set->column = tcol;
                type_set->end_column = end_col;
                return type_set;
            }

            AST *ref = body;
            /* set the name on the anonymous refinement */
            free(ref->refinement.name);
            ref->refinement.name = my_strdup(type_name);
            free(type_name);

            /* Optional metadata after {}: docstring and/or keywords */
            char *docstring  = NULL;
            char *alias_name = NULL;
            if (p->current.type == TOK_STRING) {
                docstring  = my_strdup(p->current.value);
                p->current = lexer_next_token(p->lexer);
            }

            while (p->current.type == TOK_KEYWORD) {
                if (strcmp(p->current.value, "doc") == 0) {
                    p->current = lexer_next_token(p->lexer);
                    if (p->current.type == TOK_STRING) {
                        free(docstring);
                        docstring  = my_strdup(p->current.value);
                        p->current = lexer_next_token(p->lexer);
                    }
                } else if (strcmp(p->current.value, "alias") == 0) {
                    p->current = lexer_next_token(p->lexer);
                    if (p->current.type == TOK_SYMBOL) {
                        free(alias_name);
                        alias_name = my_strdup(p->current.value);
                        p->current = lexer_next_token(p->lexer);
                    }
                } else break;
            }
            ref->refinement.docstring  = docstring;
            ref->refinement.alias_name = alias_name;

            if (p->current.type != TOK_RPAREN)
                compiler_error(p->current.line, p->current.column,
                               "Expected ')' to close type definition");
            int end_col = p->current.column + 1;
            p->current = lexer_next_token(p->lexer);

            ast_free(list);
            ref->line = tline; ref->column = tcol;
            ref->end_column = end_col;
            return ref;
        }

        /* Simple alias: (type Code List) — sugar for a refinement with no predicate */
        if (p->current.type != TOK_SYMBOL) {
            compiler_error(p->current.line, p->current.column,
                           "Expected target type name or '{' after type name");
        }
        char *target_name = my_strdup(p->current.value);
        p->current = lexer_next_token(p->lexer);

        /* Consume optional metadata: docstring and/or :doc/:alias */
        char *alias_doc  = NULL;
        char *alias_name = NULL;
        if (p->current.type == TOK_STRING) {
            alias_doc  = my_strdup(p->current.value);
            p->current = lexer_next_token(p->lexer);
        }
        while (p->current.type == TOK_KEYWORD) {
            if (strcmp(p->current.value, "doc") == 0) {
                p->current = lexer_next_token(p->lexer);
                if (p->current.type == TOK_STRING) {
                    free(alias_doc);
                    alias_doc  = my_strdup(p->current.value);
                    p->current = lexer_next_token(p->lexer);
                }
            } else if (strcmp(p->current.value, "alias") == 0) {
                p->current = lexer_next_token(p->lexer);
                if (p->current.type == TOK_SYMBOL) {
                    free(alias_name);
                    alias_name = my_strdup(p->current.value);
                    p->current = lexer_next_token(p->lexer);
                }
            } else break;
        }

        if (p->current.type != TOK_RPAREN) {
            compiler_error(p->current.line, p->current.column,
                           "Expected ')' to close type alias");
        }
        int end_col = p->current.column + 1;
        p->current = lexer_next_token(p->lexer);

        ast_free(list);
        /* Represent as AST_REFINEMENT with NULL predicate = pure alias */
        AST *node = ast_new_refinement(type_name, NULL, target_name,
                                       NULL, alias_doc, alias_name);
        free(type_name); free(target_name);
        free(alias_doc); free(alias_name);
        node->line = tline; node->column = tcol;
        node->end_column = end_col;
        return node;
    }

    // (class ClassName typevar where
    //     method :: type
    //     (default x y) => body)
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "class") == 0) {

        int cls_line = p->current.line, cls_col = p->current.column;
        p->current = lexer_next_token(p->lexer); // consume 'class'

        char **superclass_names = NULL;
        char **superclass_type_vars = NULL;
        int superclass_count = 0;

        if (p->current.type == TOK_LPAREN) {
            p->current = lexer_next_token(p->lexer);
            while (p->current.type != TOK_RPAREN &&
                   p->current.type != TOK_EOF) {
                if (p->current.type == TOK_SYMBOL && p->current.value &&
                    strcmp(p->current.value, ",") == 0) {
                    p->current = lexer_next_token(p->lexer);
                    continue;
                }
                if (p->current.type != TOK_SYMBOL)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected superclass name in class constraint");
                char *super_name = my_strdup(p->current.value);
                p->current = lexer_next_token(p->lexer);

                char *super_type_var = parse_class_constraint_type(p);

                superclass_names = realloc(superclass_names,
                                           sizeof(char*) * (superclass_count + 1));
                superclass_type_vars = realloc(superclass_type_vars,
                                               sizeof(char*) * (superclass_count + 1));
                superclass_names[superclass_count] = super_name;
                superclass_type_vars[superclass_count] = super_type_var;
                superclass_count++;
            }
            if (p->current.type != TOK_RPAREN)
                compiler_error(p->current.line, p->current.column,
                               "Expected ')' after superclass constraints");
            p->current = lexer_next_token(p->lexer);
            if (!(p->current.type == TOK_SYMBOL && p->current.value &&
                  strcmp(p->current.value, "=>") == 0))
                compiler_error(p->current.line, p->current.column,
                               "Expected '=>' after superclass constraints");
            p->current = lexer_next_token(p->lexer);
        }

        if (p->current.type != TOK_SYMBOL)
            compiler_error(p->current.line, p->current.column,
                           "Expected class name after 'class'");
        char *cls_name = my_strdup(p->current.value);
        p->current = lexer_next_token(p->lexer);

        if (p->current.type == TOK_RPAREN || p->current.type == TOK_EOF) {
            compiler_error(p->current.line, p->current.column,
                           "Expected type variable after class name");
        }

        char *type_var = parse_class_constraint_type(p);

        if (p->current.type == TOK_SYMBOL && p->current.value &&
            strcmp(p->current.value, "=>") == 0) {
            superclass_names = realloc(superclass_names, sizeof(char*) * (superclass_count + 1));
            superclass_type_vars = realloc(superclass_type_vars, sizeof(char*) * (superclass_count + 1));
            superclass_names[superclass_count] = cls_name;
            superclass_type_vars[superclass_count] = type_var;
            superclass_count++;
            p->current = lexer_next_token(p->lexer);
            if (p->current.type == TOK_LPAREN) {
                p->current = lexer_next_token(p->lexer);
            }
            if (p->current.type != TOK_SYMBOL)
                compiler_error(p->current.line, p->current.column,
                               "Expected class name after superclass constraint");
            cls_name = my_strdup(p->current.value);
            p->current = lexer_next_token(p->lexer);
            if (p->current.type != TOK_SYMBOL)
                compiler_error(p->current.line, p->current.column,
                               "Expected type variable after class name");
            type_var = my_strdup(p->current.value);
            p->current = lexer_next_token(p->lexer);
        }

        /* consume 'where' */
        if (p->current.type == TOK_SYMBOL &&
            strcmp(p->current.value, "where") == 0)
            p->current = lexer_next_token(p->lexer);

        char **assoc_types    = NULL;
        int    assoc_count    = 0;
        char **method_names   = NULL;
        char **method_types   = NULL;
        int    method_count   = 0;
        char **default_names  = NULL;
        AST  **default_bodies = NULL;
        int    default_count  = 0;
        char **law_names      = NULL;
        char **law_types      = NULL;
        AST  **law_bodies     = NULL;
        int    law_count      = 0;

        while (p->current.type != TOK_RPAREN &&
               p->current.type != TOK_EOF) {

            /* Executable class law metadata:
             *   (law associativity :: Eq a => a -> a -> a -> Bool
             *     (x y z) => body)
             *
             * Laws are stored separately from methods so they never enlarge
             * instance dictionaries or become implementation obligations. */
            if (p->current.type == TOK_LPAREN) {
                Lexer law_peek_lex = *p->lexer;
                Token law_peek = lexer_next_token(&law_peek_lex);
                bool is_law = law_peek.type == TOK_SYMBOL && law_peek.value &&
                              strcmp(law_peek.value, "law") == 0;
                free(law_peek.value);

                if (is_law) {
                    p->current = lexer_next_token(p->lexer); /* consume '(' */
                    p->current = lexer_next_token(p->lexer); /* consume law */
                    if (p->current.type != TOK_SYMBOL)
                        compiler_error(p->current.line, p->current.column,
                                       "Expected law name after 'law'");
                    char *law_name = my_strdup(p->current.value);
                    p->current = lexer_next_token(p->lexer);
                    if (!(p->current.type == TOK_SYMBOL && p->current.value &&
                          strcmp(p->current.value, "::") == 0))
                        compiler_error(p->current.line, p->current.column,
                                       "Expected '::' after law name");
                    p->current = lexer_next_token(p->lexer);

                    char type_buf[512] = {0};
                    while (p->current.type != TOK_EOF) {
                        /* A constrained law can contain an applied constraint,
                         * e.g. `Semigroup (c a) => ...`.  The first `(` is then
                         * type syntax, not the property parameter list. */
                        if (p->current.type == TOK_LPAREN &&
                            !strstr(type_buf, "=>") &&
                            !strstr(type_buf, "->")) {
                            int depth = 0;
                            do {
                                Token cur = p->current;
                                if (cur.type == TOK_LPAREN) depth++;
                                if (cur.type == TOK_RPAREN) depth--;
                                p->current = lexer_next_token(p->lexer);
                                type_buf_append(type_buf, sizeof(type_buf),
                                                type_token_fragment(&cur));
                                free(cur.value);
                            } while (depth > 0 && p->current.type != TOK_EOF);
                            continue;
                        }
                        if (p->current.type == TOK_LPAREN)
                            break;
                        Token cur = p->current;
                        p->current = lexer_next_token(p->lexer);
                        type_buf_append(type_buf, sizeof(type_buf),
                                        type_token_fragment(&cur));
                        free(cur.value);
                    }
                    if (p->current.type != TOK_LPAREN)
                        compiler_error(p->current.line, p->current.column,
                                       "Expected law parameter list");
                    p->current = lexer_next_token(p->lexer);

                    ASTParam *params = NULL;
                    int param_count = 0;
                    while (p->current.type != TOK_RPAREN &&
                           p->current.type != TOK_EOF) {
                        if (p->current.type != TOK_SYMBOL)
                            compiler_error(p->current.line, p->current.column,
                                           "Expected law parameter name");
                        params = realloc(params, sizeof(ASTParam) * (param_count + 1));
                        params[param_count].name = my_strdup(p->current.value);
                        params[param_count].type_name = NULL;
                        params[param_count].is_rest = false;
                        params[param_count].is_anon = false;
                        param_count++;
                        p->current = lexer_next_token(p->lexer);
                    }
                    if (p->current.type != TOK_RPAREN)
                        compiler_error(p->current.line, p->current.column,
                                       "Expected ')' after law parameters");

                    for (int i = 0; i < law_count; i++) {
                        if (strcmp(law_names[i], law_name) == 0)
                            compiler_error(p->current.line, p->current.column,
                                           "duplicate law '%s' in class '%s'",
                                           law_name, cls_name);
                    }
                    if (!law_signature_returns_bool(type_buf))
                        compiler_error(p->current.line, p->current.column,
                                       "law '%s' must return Bool, but its signature is '%s'",
                                       law_name, type_buf);
                    int declared_arity = law_signature_arity(type_buf);
                    if (declared_arity != param_count)
                        compiler_error(p->current.line, p->current.column,
                                       "law '%s' declares %d arguments but its property clause binds %d",
                                       law_name, declared_arity, param_count);

                    p->current = lexer_next_token(p->lexer);
                    if (!(p->current.type == TOK_SYMBOL && p->current.value &&
                          strcmp(p->current.value, "=>") == 0))
                        compiler_error(p->current.line, p->current.column,
                                       "Expected '=>' before law body");
                    p->current = lexer_next_token(p->lexer);
                    AST *body = parse_expr(p);
                    if (p->current.type != TOK_RPAREN)
                        compiler_error(p->current.line, p->current.column,
                                       "Expected ')' to close law declaration");
                    p->current = lexer_next_token(p->lexer);

                    AST **body_exprs = malloc(sizeof(AST*));
                    body_exprs[0] = body;
                    AST *law_lambda = ast_new_lambda(params, param_count, NULL,
                                                     NULL, NULL, false, body,
                                                     body_exprs, 1);
                    law_names = realloc(law_names, sizeof(char*) * (law_count + 1));
                    law_types = realloc(law_types, sizeof(char*) * (law_count + 1));
                    law_bodies = realloc(law_bodies, sizeof(AST*) * (law_count + 1));
                    law_names[law_count] = law_name;
                    law_types[law_count] = my_strdup(type_buf);
                    law_bodies[law_count] = law_lambda;
                    law_count++;
                    continue;
                }
            }

            /* Wisp method signature: [(<) : a] a -> a -> Bool
             * This is the layout-preserving form produced from:
             *   (<) :: a -> a -> Bool
             */
            if (p->current.type == TOK_LBRACKET) {
                Lexer saved_lex = *p->lexer;
                Token saved_cur = p->current;
                char *mname = NULL;
                char type_buf[512] = {0};

                p->current = lexer_next_token(p->lexer); /* consume '[' */
                if (p->current.type == TOK_LPAREN) {
                    p->current = lexer_next_token(p->lexer); /* consume '(' */
                    if (p->current.type == TOK_SYMBOL) {
                        mname = my_strdup(p->current.value);
                        p->current = lexer_next_token(p->lexer);
                    }
                    if (p->current.type == TOK_RPAREN)
                        p->current = lexer_next_token(p->lexer);
                } else if (p->current.type == TOK_SYMBOL) {
                    mname = my_strdup(p->current.value);
                    p->current = lexer_next_token(p->lexer);
                }

                bool has_type_sep =
                    p->current.type == TOK_COLON ||
                    (p->current.type == TOK_SYMBOL && p->current.value &&
                     strcmp(p->current.value, "::") == 0);
                if (mname && has_type_sep) {
                    p->current = lexer_next_token(p->lexer); /* consume ':'/'::' */

                    while (p->current.type != TOK_RBRACKET &&
                           p->current.type != TOK_EOF) {
                        Token cur = p->current;
                        p->current = lexer_next_token(p->lexer);
                        type_buf_append(type_buf, sizeof(type_buf),
                                        type_token_fragment(&cur));
                        if (cur.value) free(cur.value);
                    }
                    if (p->current.type == TOK_RBRACKET)
                        p->current = lexer_next_token(p->lexer);

                    int depth = 0;
                    while (p->current.type != TOK_EOF) {
                        if (depth == 0 &&
                            (p->current.type == TOK_RPAREN ||
                             p->current.type == TOK_LBRACKET)) {
                            break;
                        }

                        if (depth == 0 && p->current.type == TOK_LPAREN) {
                            Lexer law_lex = *p->lexer;
                            Token law_tok = lexer_next_token(&law_lex);
                            bool next_is_law = law_tok.type == TOK_SYMBOL &&
                                               law_tok.value &&
                                               strcmp(law_tok.value, "law") == 0;
                            free(law_tok.value);
                            if (next_is_law) break;

                            Lexer peek_lex = *p->lexer;
                            Token peek_tok = lexer_next_token(&peek_lex);
                            int peek_depth = 1;
                            while (peek_tok.type != TOK_EOF && peek_depth > 0) {
                                if (peek_tok.type == TOK_LPAREN) peek_depth++;
                                if (peek_tok.type == TOK_RPAREN) peek_depth--;
                                free(peek_tok.value);
                                if (peek_depth > 0) peek_tok = lexer_next_token(&peek_lex);
                            }
                            peek_tok = lexer_next_token(&peek_lex);
                            bool is_next_decl =
                                (peek_tok.type == TOK_SYMBOL && peek_tok.value &&
                                 (strcmp(peek_tok.value, "::") == 0 ||
                                  strcmp(peek_tok.value, "=>") == 0));
                            free(peek_tok.value);
                            if (is_next_decl) break;
                        }

                        if (depth == 0 && p->current.type == TOK_SYMBOL &&
                            p->current.value && strcmp(p->current.value, "class") == 0) {
                            break;
                        }

                        if (p->current.type == TOK_LPAREN) depth++;
                        if (p->current.type == TOK_RPAREN) depth--;

                        Token cur = p->current;
                        p->current = lexer_next_token(p->lexer);
                        type_buf_append(type_buf, sizeof(type_buf),
                                        type_token_fragment(&cur));
                        if (cur.value) free(cur.value);
                    }

                    method_names = realloc(method_names,
                                           sizeof(char*) * (method_count + 1));
                    method_types = realloc(method_types,
                                           sizeof(char*) * (method_count + 1));
                    method_names[method_count] = mname;
                    method_types[method_count] = my_strdup(type_buf);
                    register_local_func_arity(mname, 1);
                    method_count++;
                    continue;
                }

                free(mname);
                *p->lexer = saved_lex;
                p->current = saved_cur;
            }

            /* Associated type declaration: type Result a */
            if (p->current.type == TOK_SYMBOL && strcmp(p->current.value, "type") == 0) {
                p->current = lexer_next_token(p->lexer); // consume 'type'
                if (p->current.type == TOK_SYMBOL) {
                    assoc_types = realloc(assoc_types, sizeof(char*) * (assoc_count + 1));
                    assoc_types[assoc_count++] = my_strdup(p->current.value);
                    p->current = lexer_next_token(p->lexer); // consume Name

                    // optionally consume the type var (e.g. 'a')
                    if (p->current.type == TOK_SYMBOL && strcmp(p->current.value, type_var) == 0) {
                        p->current = lexer_next_token(p->lexer);
                    }
                }
                continue;
            }

            /* Method signature: (=) :: a -> a -> Bool
             * Must check for (method) :: pattern BEFORE checking
             * for default impls — peek ahead for '::' after the paren group */
            if (p->current.type == TOK_LPAREN) {
                /* Save position to distinguish (method) :: sig from (pat) => body */
                Lexer saved_lex = *p->lexer;
                Token saved_cur = p->current;

                p->current = lexer_next_token(p->lexer); // consume '('
                char *peek_name = NULL;
                if (p->current.type == TOK_SYMBOL) {
                    peek_name = my_strdup(p->current.value);
                    p->current = lexer_next_token(p->lexer); // consume name
                }
                bool is_sig = (p->current.type == TOK_RPAREN);
                if (is_sig) {
                    p->current = lexer_next_token(p->lexer); // consume ')'
                    /* Now check for '::' */
                    is_sig = (p->current.type == TOK_SYMBOL &&
                              strcmp(p->current.value, "::") == 0);
                }

                if (is_sig && peek_name) {
                    /* It's a method signature: (=) :: type */
                    p->current = lexer_next_token(p->lexer); // consume '::'

                    char type_buf[512] = {0};
                    int depth = 0;
                    while (p->current.type != TOK_EOF) {
                        if (depth == 0 && p->current.type == TOK_RPAREN) break;

                        /* Safely peek ahead to see if the NEXT token is '::' */
                        if (depth == 0 && p->current.type == TOK_SYMBOL) {
                            Lexer peek_lex = *p->lexer;
                            Token peek_tok = lexer_next_token(&peek_lex);
                            if (peek_tok.type == TOK_SYMBOL && strcmp(peek_tok.value, "::") == 0) {
                                free(peek_tok.value);
                                break;
                            }
                            free(peek_tok.value);
                        }

                        /* If it's a left paren at depth 0, peek ahead to see if it's the start of the next declaration */
                        if (depth == 0 && p->current.type == TOK_LPAREN) {
                            Lexer law_lex = *p->lexer;
                            Token law_tok = lexer_next_token(&law_lex);
                            bool next_is_law = law_tok.type == TOK_SYMBOL &&
                                               law_tok.value &&
                                               strcmp(law_tok.value, "law") == 0;
                            free(law_tok.value);
                            if (next_is_law) break;

                            Lexer peek_lex = *p->lexer;
                            Token peek_tok = lexer_next_token(&peek_lex);
                            int peek_depth = 1;
                            while (peek_tok.type != TOK_EOF && peek_depth > 0) {
                                if (peek_tok.type == TOK_LPAREN) peek_depth++;
                                if (peek_tok.type == TOK_RPAREN) peek_depth--;
                                free(peek_tok.value);
                                if (peek_depth > 0) peek_tok = lexer_next_token(&peek_lex);
                            }
                            peek_tok = lexer_next_token(&peek_lex);
                            bool is_next_decl = (peek_tok.type == TOK_SYMBOL && peek_tok.value &&
                                                (strcmp(peek_tok.value, "::") == 0 || strcmp(peek_tok.value, "=>") == 0));
                            free(peek_tok.value);
                            if (is_next_decl) break;
                        }

                        if (p->current.type == TOK_LPAREN) depth++;
                        if (p->current.type == TOK_RPAREN) depth--;

                        Token cur = p->current;
                        p->current = lexer_next_token(p->lexer);
                        const char *tok_str = cur.value ? cur.value
                                            : (cur.type == TOK_ARROW ? "->" :
                                               cur.type == TOK_LPAREN ? "(" :
                                               cur.type == TOK_RPAREN ? ")" :
                                               cur.type == TOK_LBRACKET ? "[" :
                                               cur.type == TOK_RBRACKET ? "]" : NULL);
                        if (tok_str) {
                            size_t cur_len = strlen(type_buf);
                            size_t tok_len = strlen(tok_str);
                            bool is_close = (tok_str[0] == ')' || tok_str[0] == ']' || tok_str[0] == '}');
                            bool prev_open = cur_len > 0 && (type_buf[cur_len-1] == '(' || type_buf[cur_len-1] == '[' || type_buf[cur_len-1] == '{');
                            if (cur_len > 0 && !is_close && !prev_open) {
                                type_buf[cur_len++] = ' ';
                                type_buf[cur_len] = '\0';
                            }
                            if (cur_len + tok_len < sizeof(type_buf))
                                memcpy(type_buf + cur_len, tok_str, tok_len + 1);
                        }
                        if (cur.value) free(cur.value);
                    }

                    method_names = realloc(method_names,
                                           sizeof(char*) * (method_count + 1));
                    method_types = realloc(method_types,
                                           sizeof(char*) * (method_count + 1));
                    method_names[method_count] = peek_name;
                    method_types[method_count] = my_strdup(type_buf);
                    register_local_func_arity(peek_name, 1);
                    method_count++;
                    continue;
                }

                /* Not a signature — restore and parse as default impl */
                free(peek_name);
                *p->lexer  = saved_lex;
                p->current = saved_cur;
            }

            /* Default implementation: (x `!=` y) => body */
            if (p->current.type == TOK_LPAREN) {
                p->current = lexer_next_token(p->lexer); // consume '('

                AST **items = NULL;
                int num_items = 0;
                while (p->current.type != TOK_RPAREN && p->current.type != TOK_EOF) {
                    items = realloc(items, sizeof(AST*) * (num_items + 1));
                    items[num_items++] = parse_expr(p);
                }

                if (p->current.type == TOK_RPAREN)
                    p->current = lexer_next_token(p->lexer);

                if (p->current.type == TOK_SYMBOL &&
                    strcmp(p->current.value, "=>") == 0)
                    p->current = lexer_next_token(p->lexer);

                AST *def_body = parse_expr(p);

                char *def_method = NULL;
                AST **pat_args = NULL;
                int pat_count = 0;

                if (num_items > 0) {
                    bool is_infix = false;
                    if (num_items == 3 && items[1]->type == AST_SYMBOL) {
                        for (int mi = 0; mi < method_count; mi++) {
                            if (strcmp(method_names[mi], items[1]->symbol) == 0) {
                                is_infix = true;
                                break;
                            }
                        }
                    }

                    if (is_infix) {
                        def_method = my_strdup(items[1]->symbol);
                        pat_count = 2;
                        pat_args = malloc(sizeof(AST*) * 2);
                        pat_args[0] = items[0];
                        pat_args[1] = items[2];
                    } else if (items[0]->type == AST_SYMBOL) {
                        def_method = my_strdup(items[0]->symbol);
                        pat_count = num_items - 1;
                        if (pat_count > 0) {
                            pat_args = malloc(sizeof(AST*) * pat_count);
                            for (int i = 0; i < pat_count; i++) {
                                pat_args[i] = items[i + 1];
                            }
                        }
                    }
                }

                if (def_method) {
                    ASTParam *dparams = NULL;
                    if (pat_count > 0) {
                        dparams = malloc(sizeof(ASTParam) * pat_count);
                        for (int i = 0; i < pat_count; i++) {
                            if (pat_args[i] && pat_args[i]->type == AST_SYMBOL) {
                                dparams[i].name = my_strdup(pat_args[i]->symbol);
                            } else {
                                char buf[32];
                                snprintf(buf, sizeof(buf), "__p%d", i);
                                dparams[i].name = my_strdup(buf);
                            }
                            dparams[i].type_name = NULL;
                            dparams[i].is_rest   = false;
                            dparams[i].is_anon   = false;
                        }
                    }

                    AST **dbody_exprs = malloc(sizeof(AST*));
                    dbody_exprs[0]    = def_body;
                    AST *def_lam = ast_new_lambda(dparams, pat_count, NULL, NULL, NULL,
                                                  false, def_body,
                                                  dbody_exprs, 1);
                    default_names  = realloc(default_names,
                                     sizeof(char*) * (default_count + 1));
                    default_bodies = realloc(default_bodies,
                                     sizeof(AST*)  * (default_count + 1));
                    default_names[default_count]  = def_method;
                    default_bodies[default_count] = def_lam;
                    default_count++;
                } else {
                    ast_free(def_body);
                }

                for (int i = 0; i < num_items; i++) {
                    ast_free(items[i]);
                }
                free(items);
                free(pat_args);
                continue;
            }

            /* Bare symbol method: = :: a -> a -> Bool (without parens) */
            if (p->current.type == TOK_SYMBOL) {
                Lexer saved_lex = *p->lexer;
                Token saved_cur = p->current;

                char *mname = my_strdup(p->current.value);
                p->current = lexer_next_token(p->lexer);

                if (p->current.type == TOK_SYMBOL &&
                    strcmp(p->current.value, "::") == 0) {
                    p->current = lexer_next_token(p->lexer);

                    char type_buf[512] = {0};
                    int depth = 0;
                    while (p->current.type != TOK_EOF) {
                        if (depth == 0 && p->current.type == TOK_RPAREN) break;

                        /* Safely peek ahead to see if the NEXT token is '::' */
                        if (depth == 0 && p->current.type == TOK_SYMBOL) {
                            Lexer peek_lex = *p->lexer;
                            Token peek_tok = lexer_next_token(&peek_lex);
                            if (peek_tok.type == TOK_SYMBOL && strcmp(peek_tok.value, "::") == 0) {
                                free(peek_tok.value);
                                break;
                            }
                            free(peek_tok.value);
                        }

                        /* If it's a left paren at depth 0, peek ahead to see if it's the start of the next declaration */
                        if (depth == 0 && p->current.type == TOK_LPAREN) {
                            Lexer law_lex = *p->lexer;
                            Token law_tok = lexer_next_token(&law_lex);
                            bool next_is_law = law_tok.type == TOK_SYMBOL &&
                                               law_tok.value &&
                                               strcmp(law_tok.value, "law") == 0;
                            free(law_tok.value);
                            if (next_is_law) break;

                            Lexer peek_lex = *p->lexer;
                            Token peek_tok = lexer_next_token(&peek_lex);
                            int peek_depth = 1;
                            while (peek_tok.type != TOK_EOF && peek_depth > 0) {
                                if (peek_tok.type == TOK_LPAREN) peek_depth++;
                                if (peek_tok.type == TOK_RPAREN) peek_depth--;
                                free(peek_tok.value);
                                if (peek_depth > 0) peek_tok = lexer_next_token(&peek_lex);
                            }
                            peek_tok = lexer_next_token(&peek_lex);
                            bool is_next_decl = (peek_tok.type == TOK_SYMBOL && peek_tok.value &&
                                                (strcmp(peek_tok.value, "::") == 0 || strcmp(peek_tok.value, "=>") == 0));
                            free(peek_tok.value);
                            if (is_next_decl) break;
                        }

                        if (p->current.type == TOK_LPAREN) depth++;
                        if (p->current.type == TOK_RPAREN) depth--;

                        Token cur = p->current;
                        p->current = lexer_next_token(p->lexer);
                        const char *tok_str = cur.value ? cur.value
                                            : (cur.type == TOK_ARROW  ? "->"
                                            : (cur.type == TOK_LPAREN ? "("
                                            : (cur.type == TOK_RPAREN ? ")"
                                            : (cur.type == TOK_LBRACKET ? "["
                                            : (cur.type == TOK_RBRACKET ? "]" : NULL)))));
                        if (tok_str) {
                            size_t cur_len = strlen(type_buf);
                            size_t tok_len = strlen(tok_str);
                            bool is_close = (tok_str[0] == ')' || tok_str[0] == ']');
                            bool prev_open = cur_len > 0 && (type_buf[cur_len-1] == '(' || type_buf[cur_len-1] == '[');
                            if (cur_len > 0 && !is_close && !prev_open) {
                                type_buf[cur_len++] = ' ';
                                type_buf[cur_len] = '\0';
                            }
                            if (cur_len + tok_len < sizeof(type_buf))
                                memcpy(type_buf + cur_len, tok_str, tok_len + 1);
                        }
                        if (cur.value) free(cur.value);
                    }
                    method_names = realloc(method_names,
                                           sizeof(char*) * (method_count + 1));
                    method_types = realloc(method_types,
                                           sizeof(char*) * (method_count + 1));
                    method_names[method_count] = mname;
                    method_types[method_count] = my_strdup(type_buf);
                    method_count++;
                    continue;
                } else {
                    free(mname);
                    *p->lexer = saved_lex;
                    p->current = saved_cur;
                }
            }

            /* Skip anything unexpected */
            p->current = lexer_next_token(p->lexer);
        }

        if (p->current.type != TOK_RPAREN)
            compiler_error(p->current.line, p->current.column,
                           "Expected ')' to close class definition");
        p->current = lexer_next_token(p->lexer);

        ast_free(list);
        AST *node = ast_new_class(cls_name, type_var,
                                   superclass_names, superclass_type_vars,
                                   superclass_count,
                                   assoc_types, assoc_count,
                                   method_names, method_types, method_count,
                                   default_names, default_bodies, default_count,
                                   law_names, law_types, law_bodies, law_count);
        free(cls_name); free(type_var);
        node->line = cls_line; node->column = cls_col;
        return node;
    }

    // (instance ClassName TypeName where
    //     (pattern) => body ...)
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "instance") == 0) {

        int ins_line = p->current.line, ins_col = p->current.column;
        p->current = lexer_next_token(p->lexer); // consume 'instance'

        char **constraint_names = NULL;
        char **constraint_type_vars = NULL;
        int constraint_count = 0;

        if (p->current.type == TOK_LPAREN) {
            p->current = lexer_next_token(p->lexer);
            while (p->current.type != TOK_RPAREN && p->current.type != TOK_EOF) {
                if (p->current.type == TOK_SYMBOL && p->current.value &&
                    strcmp(p->current.value, ",") == 0) {
                    p->current = lexer_next_token(p->lexer);
                    continue;
                }
                if (p->current.type != TOK_SYMBOL)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected class name in instance constraint");
                char *constraint_name = my_strdup(p->current.value);
                p->current = lexer_next_token(p->lexer);
                if (p->current.type != TOK_SYMBOL)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected type variable in instance constraint");
                char *constraint_var = my_strdup(p->current.value);
                p->current = lexer_next_token(p->lexer);
                constraint_names = realloc(constraint_names,
                    sizeof(char*) * (constraint_count + 1));
                constraint_type_vars = realloc(constraint_type_vars,
                    sizeof(char*) * (constraint_count + 1));
                constraint_names[constraint_count] = constraint_name;
                constraint_type_vars[constraint_count] = constraint_var;
                constraint_count++;
            }
            if (p->current.type != TOK_RPAREN)
                compiler_error(p->current.line, p->current.column,
                               "Expected ')' after instance constraints");
            p->current = lexer_next_token(p->lexer);
            if (!(p->current.type == TOK_SYMBOL && p->current.value &&
                  strcmp(p->current.value, "=>") == 0))
                compiler_error(p->current.line, p->current.column,
                               "Expected '=>' after instance constraints");
            p->current = lexer_next_token(p->lexer);
        } else if (p->current.type == TOK_SYMBOL) {
            Lexer lookahead = *p->lexer;
            Token constraint_var = lexer_next_token(&lookahead);
            Token context_arrow = lexer_next_token(&lookahead);
            bool has_context = constraint_var.type == TOK_SYMBOL &&
                               context_arrow.type == TOK_SYMBOL &&
                               context_arrow.value &&
                               strcmp(context_arrow.value, "=>") == 0;
            free(constraint_var.value);
            free(context_arrow.value);
            if (has_context) {
                char *constraint_name = my_strdup(p->current.value);
                p->current = lexer_next_token(p->lexer);
                char *constraint_var_name = my_strdup(p->current.value);
                p->current = lexer_next_token(p->lexer); /* => */
                p->current = lexer_next_token(p->lexer);
                constraint_names = malloc(sizeof(char*));
                constraint_type_vars = malloc(sizeof(char*));
                constraint_names[0] = constraint_name;
                constraint_type_vars[0] = constraint_var_name;
                constraint_count = 1;
            }
        }

        if (p->current.type != TOK_SYMBOL)
            compiler_error(p->current.line, p->current.column,
                           "Expected class name after 'instance'");
        char *cls_name = my_strdup(p->current.value);
        p->current = lexer_next_token(p->lexer);

        char *type_name = NULL;
        if (p->current.type == TOK_SYMBOL) {
            type_name = my_strdup(p->current.value);
            p->current = lexer_next_token(p->lexer);
        } else if (p->current.type == TOK_LBRACE &&
                   reader_type_syntax_is_active("{", "}")) {
            type_name = parse_anonymous_finite_type(p);
        } else if (p->current.type == TOK_LPAREN || p->current.type == TOK_LBRACKET) {
            type_name = parse_class_constraint_type(p);
        } else {
            compiler_error(p->current.line, p->current.column,
                           "Expected type name after class name");
        }

        /* consume 'where' */
        if (p->current.type == TOK_SYMBOL &&
            strcmp(p->current.value, "where") == 0)
            p->current = lexer_next_token(p->lexer);

        /* Collect all clauses grouped by method name.
         * Each clause: (pat1 `op` pat2) => body
         * or           (ctor `op` ctor2) => body               */

        /* We accumulate clauses per method, then build lambdas  */
        typedef struct {
            char *method;
            ASTPMatchClause *clauses;
            int clause_count;
            int clause_cap;
        } MethodClauses;

        MethodClauses *methods = NULL;
        int nethods = 0;

        char **assoc_names  = NULL;
        char **assoc_values = NULL;
        int    assoc_count  = 0;

        while (p->current.type != TOK_RPAREN &&
               p->current.type != TOK_EOF) {

            while (parser_current_is_line_directive(p))
                parser_skip_line_directive(p);
            if (p->current.type == TOK_RPAREN || p->current.type == TOK_EOF)
                break;

            /* Associated type value: type Result Vec3 = Float */
            if (p->current.type == TOK_SYMBOL && strcmp(p->current.value, "type") == 0) {
                p->current = lexer_next_token(p->lexer); // consume 'type'
                char *aname = NULL;
                if (p->current.type == TOK_SYMBOL) {
                    aname = my_strdup(p->current.value);
                    p->current = lexer_next_token(p->lexer);
                }

                if (!aname)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected associated type name");
                /* The owner argument may be omitted, as in type Element = Int. */
                if (!(p->current.type == TOK_SYMBOL &&
                      strcmp(p->current.value, "=") == 0)) {
                    char *owner = parse_class_constraint_type(p);
                    if (strcmp(owner, type_name) != 0)
                        compiler_error(p->current.line, p->current.column,
                            "associated type '%s' must match instance head '%s', got '%s'",
                            aname, type_name, owner);
                    free(owner);
                }
                if (!(p->current.type == TOK_SYMBOL &&
                      strcmp(p->current.value, "=") == 0))
                    compiler_error(p->current.line, p->current.column,
                                   "Expected '=' in associated type '%s' equation", aname);
                p->current = lexer_next_token(p->lexer);
                char *avalue = parse_class_constraint_type(p);

                if (aname && avalue) {
                    assoc_names = realloc(assoc_names, sizeof(char*) * (assoc_count + 1));
                    assoc_values = realloc(assoc_values, sizeof(char*) * (assoc_count + 1));
                    assoc_names[assoc_count] = aname;
                    assoc_values[assoc_count] = avalue;
                    assoc_count++;
                } else {
                    if (aname) free(aname);
                    if (avalue) free(avalue);
                }
                continue;
            }

            if (p->current.type != TOK_LPAREN)
                compiler_error(p->current.line, p->current.column,
                               "Expected '(' to start instance method clause");

            p->current = lexer_next_token(p->lexer); // consume '('

            /* Parse pattern: could be (Pat1 `op` Pat2) or (Pat1 Pat2) */
            /* We need to identify the method name and the patterns      */

            /* Use a mini-parser: collect tokens, find method name       */
            /* Strategy: parse as pmatch pattern using existing machinery */

            /* First: detect method name */
            char *method_name = NULL;
            ASTPattern pat1 = {0}, pat2 = {0};
            bool has_pat1 = true;
            bool has_pat2 = false;
            ASTPattern *extra_pats = NULL;
            int extra_pat_count = 0;

            /* Pattern token 1 */
            /* Re-use parse_single_pattern from pmatch via the Parser    */
            /* We'll build a temporary Parser around the current lexer   */
            Parser pm_parser;
            pm_parser.lexer   = p->lexer;
            pm_parser.current = p->current;

            /* Parse first pattern */
            pat1 = parse_single_pattern(&pm_parser);
            p->current = pm_parser.current;

            if (p->current.type == TOK_RPAREN &&
                pat1.kind == PAT_VAR && pat1.var_name) {
                method_name = my_strdup(pat1.var_name);
                free(pat1.var_name);
                pat1 = (ASTPattern){0};
                has_pat1 = false;
            }

            if ((p->current.type == TOK_SYMBOL && p->current.value) ||
                p->current.type == TOK_LBRACKET ||
                p->current.type == TOK_LPAREN ||
                p->current.type == TOK_NUMBER ||
                p->current.type == TOK_STRING ||
                p->current.type == TOK_CHAR) {
                /* Determine prefix vs infix by checking what token follows pat1.
                 * If p->current.value is '=>' or ')' then pat1 WAS the method name
                 * (prefix with no further args before body).
                 * If pat1.var_name matches a known method and p->current is a param,
                 * it is prefix: (method param1 param2).
                 * If p->current.value matches a known method, it is infix:
                 * (param1 method param2).
                 * Fallback: operator chars in pat1 = prefix, else infix. */

                bool next_is_arrow = p->current.type == TOK_SYMBOL &&
                                     p->current.value &&
                                     strcmp(p->current.value, "=>") == 0;
                bool next_is_rparen = (p->current.type == TOK_RPAREN);

                /* Check if the current token (p->current) is a known method */
                bool current_is_method = false;
                for (int _mi = 0; p->current.value && _mi < nethods; _mi++) {
                    if (strcmp(methods[_mi].method, p->current.value) == 0) {
                        current_is_method = true;
                        break;
                    }
                }

                /* Check if pat1's name is a known method */
                bool pat1_is_method = false;
                if (pat1.kind == PAT_VAR && pat1.var_name) {
                    for (int _mi = 0; _mi < nethods; _mi++) {
                        if (strcmp(methods[_mi].method, pat1.var_name) == 0) {
                            pat1_is_method = true;
                            break;
                        }
                    }
                }

                bool pat1_is_op = false;
                if (pat1.kind == PAT_VAR && pat1.var_name) {
                    char c = pat1.var_name[0];
                    if (!(c >= 'a' && c <= 'z') && !(c >= 'A' && c <= 'Z') && c != '_') {
                        pat1_is_op = true;
                    }
                }

                /* Determine if the CURRENT token (after pat1) looks like an operator.
                 * Operators contain non-alpha, non-underscore, non-digit characters.
                 * If the token after pat1 is an operator, we are in infix position:
                 *   (ma >>= f)  — ma is a value pattern, >>= is the infix method
                 * If the token after pat1 is a lowercase word or =>, we are prefix:
                 *   (return x)  — return is the method name, x is the pattern arg
                 *   (>>= ma f)  — >>= is the method (pat1_is_op catches this) */
                bool next_is_op_symbol = false;
                if (p->current.type == TOK_SYMBOL && p->current.value) {
                    const char *sv = p->current.value;
                    bool all_word = true;
                    for (int _ci = 0; sv[_ci]; _ci++) {
                        char _c = sv[_ci];
                        if (!((_c >= 'a' && _c <= 'z') || (_c >= 'A' && _c <= 'Z') ||
                              (_c >= '0' && _c <= '9') || _c == '_' || _c == '-')) {
                            all_word = false;
                            break;
                        }
                    }
                    next_is_op_symbol = !all_word;
                }

                bool is_prefix = pat1_is_op
                               || pat1.kind == PAT_CONSTRUCTOR
                               || pat1_is_method
                               || next_is_arrow
                               || next_is_rparen
                               || !next_is_op_symbol;

                /* If current token is explicitly a known method name, force infix */
                if (current_is_method && !pat1_is_op && pat1.kind != PAT_CONSTRUCTOR) {
                    is_prefix = false;
                }

                if (is_prefix) {
                    /* prefix: (method pat1 pat2) — pat1 was the method name */
                    method_name = my_strdup(pat1.var_name ? pat1.var_name : "");
                    if (pat1.var_name) free(pat1.var_name);
                    pat1 = (ASTPattern){0};
                    has_pat1 = false;
                    if (!next_is_arrow && !next_is_rparen) {
                        pm_parser.current = p->current;
                        pat1 = parse_single_pattern(&pm_parser);
                        has_pat1 = true;
                        p->current = pm_parser.current;
                        if (p->current.type != TOK_RPAREN &&
                            !(p->current.type == TOK_SYMBOL &&
                              strcmp(p->current.value, "=>") == 0)) {
                            pm_parser.current = p->current;
                            pat2 = parse_single_pattern(&pm_parser);
                            p->current = pm_parser.current;
                            has_pat2 = true;
                        }
                        while (p->current.type != TOK_RPAREN &&
                               !(p->current.type == TOK_SYMBOL &&
                                 strcmp(p->current.value, "=>") == 0) &&
                               p->current.type != TOK_EOF) {
                            pm_parser.current = p->current;
                            ASTPattern extra = parse_single_pattern(&pm_parser);
                            p->current = pm_parser.current;
                            extra_pats = realloc(extra_pats,
                                                 sizeof(ASTPattern) *
                                                 (extra_pat_count + 1));
                            extra_pats[extra_pat_count++] = extra;
                        }
                    }
                } else {
                    /* infix: pat1 method pat2 */
                    method_name = my_strdup(p->current.value);
                    p->current = lexer_next_token(p->lexer); // consume method
                    pm_parser.current = p->current;
                    pat2 = parse_single_pattern(&pm_parser);
                    p->current = pm_parser.current;
                    has_pat2 = true;
                }
            }

            if (p->current.type == TOK_RPAREN)
                p->current = lexer_next_token(p->lexer); // consume ')'

            /* consume '=>' */
            if (p->current.type == TOK_SYMBOL &&
                strcmp(p->current.value, "=>") == 0)
                p->current = lexer_next_token(p->lexer);

            AST *body = parse_expr(p);

            if (!method_name) {
                ast_free(body);
                continue;
            }

            /* Find or create method entry */
            int mi = -1;
            for (int i = 0; i < nethods; i++) {
                if (strcmp(methods[i].method, method_name) == 0) {
                    mi = i; break;
                }
            }
            if (mi < 0) {
                methods = realloc(methods, sizeof(MethodClauses) * (nethods + 1));
                methods[nethods].method      = my_strdup(method_name);
                methods[nethods].clauses     = NULL;
                methods[nethods].clause_count = 0;
                methods[nethods].clause_cap   = 0;
                mi = nethods++;
            }
            free(method_name);

            /* Add clause */
            MethodClauses *mc = &methods[mi];
            if (mc->clause_count >= mc->clause_cap) {
                mc->clause_cap = mc->clause_cap == 0 ? 4 : mc->clause_cap * 2;
                mc->clauses = realloc(mc->clauses,
                                      sizeof(ASTPMatchClause) * mc->clause_cap);
            }
            ASTPMatchClause *cl = &mc->clauses[mc->clause_count++];
            int npats = (has_pat2 ? 2 : (has_pat1 ? 1 : 0)) + extra_pat_count;
            cl->patterns      = malloc(sizeof(ASTPattern) * (npats ? npats : 1));
            if (has_pat1) cl->patterns[0] = pat1;
            if (has_pat2) cl->patterns[1] = pat2;
            for (int epi = 0; epi < extra_pat_count; epi++) {
                cl->patterns[(has_pat2 ? 2 : (has_pat1 ? 1 : 0)) + epi] =
                    extra_pats[epi];
            }
            free(extra_pats);
            cl->pattern_count = npats;
            cl->body          = body;
            cl->guard_conds   = NULL;
            cl->guard_bodies  = NULL;
            cl->guard_count   = 0;
        }

        if (p->current.type == TOK_RPAREN)
            p->current = lexer_next_token(p->lexer);

        /* Build method lambdas from collected clauses */
        char **inst_method_names  = malloc(sizeof(char*) * (nethods ? nethods : 1));
        AST  **inst_method_bodies = malloc(sizeof(AST*)  * (nethods ? nethods : 1));

        for (int mi = 0; mi < nethods; mi++) {
            MethodClauses *mc = &methods[mi];
            inst_method_names[mi] = my_strdup(mc->method);

            /* Constructor patterns identify instance-typed parameters without
             * assuming that the class head is the first method argument.
             * Functor.map, for example, receives its function first and the
             * `f a` value second. For variable-only legacy methods retain the
             * first-parameter hint; tc_register_instance later replaces every
             * hint from the specialized class signature. */
            int npats = mc->clauses[0].pattern_count;
            ASTParam *params = malloc(sizeof(ASTParam) * npats);
            bool has_constructor_pattern = false;
            for (int pi = 0; pi < npats; pi++)
                has_constructor_pattern |=
                    mc->clauses[0].patterns[pi].kind == PAT_CONSTRUCTOR;
            for (int pi = 0; pi < npats; pi++) {
                char pname[32];
                snprintf(pname, sizeof(pname), "__inst_p%d", pi);
                params[pi].name      = my_strdup(pname);
                bool instance_parameter =
                    mc->clauses[0].patterns[pi].kind == PAT_CONSTRUCTOR ||
                    (!has_constructor_pattern && pi == 0);
                params[pi].type_name = instance_parameter
                    ? my_strdup(type_name) : NULL;
                params[pi].is_rest   = false;
                params[pi].is_anon   = false;
            }

            /* Desugar pmatch clauses */
            AST *pm = ast_new_pmatch(mc->clauses, mc->clause_count);
            pmatch_rename_anon_params(pm, params, npats);
            AST *desugared = pmatch_desugar(pm, params, npats);
            /* Do NOT ast_free(pm) — pmatch_desugar takes ownership of
             * clause bodies. Just free the container without freeing
             * the clauses themselves.                                  */
            free(pm); /* free only the AST node, not via ast_free */

            /* pmatch_desugar forcefully sets untyped params to "Coll".
             * We must clear this so tc_register_instance can inject the
             * mathematically correct types from the class signature! */
            for (int pi = 0; pi < npats; pi++) {
                if (params[pi].type_name && strcmp(params[pi].type_name, "Coll") == 0) {
                    free(params[pi].type_name);
                    params[pi].type_name = NULL;
                }
            }

            AST **body_exprs = malloc(sizeof(AST*));
            body_exprs[0] = desugared;
            inst_method_bodies[mi] = ast_new_lambda(params, npats, NULL, NULL,
                                                     NULL, false, desugared,
                                                     body_exprs, 1);
            free(mc->method);
            /* clauses array freed but not the contents — owned by desugared */
            free(mc->clauses);
        }
        free(methods);

        ast_free(list);
        AST *node = ast_new_instance(cls_name, type_name,
                                     assoc_names, assoc_values, assoc_count,
                                     inst_method_names, inst_method_bodies,
                                     nethods);
        node->instance_decl.constraint_names = constraint_names;
        node->instance_decl.constraint_type_vars = constraint_type_vars;
        node->instance_decl.constraint_count = constraint_count;
        free(cls_name); free(type_name);
        node->line = ins_line; node->column = ins_col;
        return node;
    }

    // (data Name Ctor1 Type... | Ctor2 Type... deriving [show eq])
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "data") == 0) {

        int dat_line = p->current.line, dat_col = p->current.column;
        p->current = lexer_next_token(p->lexer); // consume 'data'

        if (p->current.type != TOK_SYMBOL)
            compiler_error(p->current.line, p->current.column,
                           "Expected type name after ‘data’");
        char *dat_name = my_strdup(p->current.value);
        if (dat_name[0] < 'A' || dat_name[0] > 'Z')
            compiler_error(p->current.line, p->current.column,
                           "data type name '%s' must start with an uppercase letter "
                           "(e.g. 'data %c%s' instead of 'data %s')",
                           dat_name,
                           (char)(dat_name[0] - 32), dat_name + 1,
                           dat_name);
        if (!type_nominal_register(dat_name))
            compiler_error(p->current.line, p->current.column,
                           "Could not register data type name '%s'", dat_name);
        p->current = lexer_next_token(p->lexer);

        /* Indexed/GADT form:
         *   data Vec :: Nat -> Type -> Type
         *     [] : Vec Z t
         *     .  : t -> Vec n t -> Vec (S n) t
         * Wisp's #line directives preserve each constructor's source line,
         * giving this where-free form an unambiguous boundary without pipes. */
        if (p->current.type == TOK_SYMBOL && p->current.value &&
            strcmp(p->current.value, "::") == 0) {
            int kind_line = p->current.line;
            p->current = lexer_next_token(p->lexer);
            char *kind_signature = parse_data_kind(p, kind_line);
            ASTDataConstructor *ctors = NULL;
            int nctors = 0;

            while (p->current.type != TOK_RPAREN &&
                   p->current.type != TOK_EOF) {
                ASTDataConstructor ctor = {0};
                int ctor_line = p->current.line;
                if (p->current.type == TOK_LBRACKET) {
                    p->current = lexer_next_token(p->lexer);
                    if (p->current.type != TOK_RBRACKET)
                        compiler_error(p->current.line, p->current.column,
                                       "indexed data constructor '[' must close as '[]'");
                    ctor.name = my_strdup("[]");
                    p->current = lexer_next_token(p->lexer);
                } else if (p->current.type == TOK_DOT) {
                    ctor.name = my_strdup(".");
                    p->current = lexer_next_token(p->lexer);
                } else if (p->current.type == TOK_SYMBOL && p->current.value) {
                    ctor.name = my_strdup(p->current.value);
                    p->current = lexer_next_token(p->lexer);
                } else {
                    compiler_error(p->current.line, p->current.column,
                                   "Expected constructor name in indexed data '%s'",
                                   dat_name);
                }

                if (p->current.type != TOK_COLON)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected ':' after indexed constructor '%s'",
                                   ctor.name);
                p->current = lexer_next_token(p->lexer);
                ctor.type_signature = parse_data_type_line(p, ctor_line);
                data_constructor_split_signature(&ctor);
                if (!ctor.result_type || !ctor.result_type[0])
                    compiler_error(ctor_line, dat_col,
                                   "Constructor '%s' requires a result type",
                                   ctor.name);
                ctors = realloc(ctors, sizeof(*ctors) * (size_t)(nctors + 1));
                ctors[nctors++] = ctor;
            }

            if (p->current.type != TOK_RPAREN)
                compiler_error(p->current.line, p->current.column,
                               "Expected ')' to close indexed data '%s'", dat_name);
            int end_col = p->current.column + 1;
            p->current = lexer_next_token(p->lexer);
            ast_free(list);
            AST *node = ast_new_data(dat_name, kind_signature, NULL, 0,
                                     ctors, nctors, NULL, 0);
            free(kind_signature);
            free(dat_name);
            node->line = dat_line;
            node->column = dat_col;
            node->end_column = end_col;
            return node;
        }

        /* Collect type parameters: lowercase symbols before '=' or '|' or ')' */
        /* e.g. data Maybe a = ...  or  data Either a b = ... */
        char **type_params = NULL;
        int    type_param_count = 0;
        while (p->current.type == TOK_SYMBOL && p->current.value &&
               p->current.value[0] >= 'a' && p->current.value[0] <= 'z') {
            type_params = realloc(type_params, sizeof(char*) * (type_param_count + 1));
            type_params[type_param_count++] = my_strdup(p->current.value);
            p->current = lexer_next_token(p->lexer);
        }

        /* Consume '=' separator if present: data Maybe a = Nothing | Just a */
        if (p->current.type == TOK_SYMBOL && p->current.value &&
            strcmp(p->current.value, "=") == 0) {
            p->current = lexer_next_token(p->lexer);
        }

        ASTDataConstructor *ctors   = NULL;
        int                 nctors  = 0;
        char              **deriving = NULL;
        int                 nderiving = 0;

        /* Shorthand: data Point Float Float
         * If the first token after the type name is an uppercase known type
         * (Float, Int, Bool, etc.) with no constructor name, treat as single
         * constructor sharing the type name.                                */
        {
            bool is_shorthand = false;
            if (p->current.type == TOK_SYMBOL && p->current.value &&
                p->current.value[0] >= 'A' && p->current.value[0] <= 'Z') {
                /* Peek: if this looks like a type name (known primitive) rather
                 * than a constructor name, use shorthand.
                 * Heuristic: if it's a known primitive type OR if there's no |
                 * separator and all remaining tokens until ) are uppercase,
                 * treat as shorthand single-constructor.                      */
                const char *known_types[] = {
                    "Float", "Int", "Bool", "Char", "Byte", "String", "Path",
                    "F32", "I8", "U8", "I16", "U16", "I32", "U32",
                    "I64", "U64", "I128", "U128", NULL
                };
                for (int _ki = 0; known_types[_ki]; _ki++) {
                    if (strcmp(p->current.value, known_types[_ki]) == 0) {
                        is_shorthand = true;
                        break;
                    }
                }
                /* Also shorthand if the first token matches a previously
                 * defined data type name (e.g. data Triangle Point Point Point) */
                /* We can't check env here, so use a simpler rule:
                 * if no | appears before ) then it's shorthand             */
                if (!is_shorthand) {
                    /* Scan ahead for | — if none found, it's shorthand */
                    /* We can't easily scan ahead with this lexer, so use
                     * the known_types check only for now. User-defined types
                     * as fields still need explicit constructor name.
                     * TODO: improve with lookahead                          */
                }
            }

            if (is_shorthand) {
                /* Single constructor, same name as type, fields are all remaining tokens */
                ASTDataConstructor ctor = {0};
                ctor.name = my_strdup(dat_name); /* constructor = type name */
                while (p->current.type != TOK_RPAREN &&
                       p->current.type != TOK_EOF    &&
                       !(p->current.type == TOK_SYMBOL &&
                         p->current.value &&
                         strcmp(p->current.value, "|") == 0)) {
                    if (p->current.type == TOK_SYMBOL && p->current.value) {
                        ctor.field_types = realloc(ctor.field_types,
                            sizeof(char*) * (ctor.field_count + 1));
                        ctor.field_types[ctor.field_count++] =
                            my_strdup(p->current.value);
                    }
                    p->current = lexer_next_token(p->lexer);
                }
                ctors = realloc(ctors, sizeof(ASTDataConstructor) * (nctors + 1));
                ctors[nctors++] = ctor;
            }
        }

        /* Parse constructors separated by | */
        while (p->current.type != TOK_RPAREN &&
               p->current.type != TOK_EOF) {

            /* skip leading | */
            if (p->current.type == TOK_SYMBOL &&
                p->current.value &&
                strcmp(p->current.value, "|") == 0) {
                p->current = lexer_next_token(p->lexer);
                continue;
            }

            /* deriving Eq  or  deriving [Eq Show ...] */
            if (p->current.type == TOK_SYMBOL &&
                strcmp(p->current.value, "deriving") == 0) {
                p->current = lexer_next_token(p->lexer);
                if (p->current.type == TOK_LBRACKET) {
                    /* deriving [Eq Show ...] */
                    p->current = lexer_next_token(p->lexer); // consume '['
                    while (p->current.type != TOK_RBRACKET &&
                           p->current.type != TOK_EOF) {
                        if (p->current.type == TOK_SYMBOL && p->current.value) {
                            deriving = realloc(deriving, sizeof(char*) * (nderiving + 1));
                            deriving[nderiving++] = my_strdup(p->current.value);
                        }
                        p->current = lexer_next_token(p->lexer);
                    }
                    if (p->current.type == TOK_RBRACKET)
                        p->current = lexer_next_token(p->lexer); // consume ']'
                } else if (p->current.type == TOK_SYMBOL && p->current.value) {
                    /* deriving Eq — single, no brackets */
                    deriving = realloc(deriving, sizeof(char*) * (nderiving + 1));
                    deriving[nderiving++] = my_strdup(p->current.value);
                    p->current = lexer_next_token(p->lexer);
                } else {
                    compiler_error(p->current.line, p->current.column,
                                   "'deriving' requires at least one typeclass — "
                                   "use 'deriving Eq' or 'deriving [Eq Show ...]'");
                }
                continue;
            }


            /* Constructor name — must start with uppercase */
            if (p->current.type != TOK_SYMBOL || !p->current.value)
                compiler_error(p->current.line, p->current.column,
                               "Expected constructor name in ‘data %s’", dat_name);
            if (p->current.value[0] < 'A' || p->current.value[0] > 'Z')
                compiler_error(p->current.line, p->current.column,
                               "constructor name ‘%s’ in ‘data %s’ must start with "
                               "an uppercase letter — did you mean ‘%c%s’?",
                               p->current.value, dat_name,
                               (char)(p->current.value[0] >= 'a' && p->current.value[0] <= 'z'
                                      ? p->current.value[0] - 32
                                      : p->current.value[0]),
                               p->current.value + 1);

            ASTDataConstructor ctor = {0};
            ctor.name = my_strdup(p->current.value);
            p->current = lexer_next_token(p->lexer);

            /* Collect field types until | or ) or 'deriving' */
            /* Supports both bare types (Just Float) and bracket syntax (Just [value :: Float]) */
            while (!(p->current.type == TOK_SYMBOL &&
                     p->current.value &&
                     strcmp(p->current.value, "|") == 0) &&
                   p->current.type != TOK_RPAREN   &&
                   p->current.type != TOK_EOF      &&
                   !(p->current.type == TOK_SYMBOL &&
                     p->current.value &&
                     strcmp(p->current.value, "deriving") == 0)) {
                if (p->current.type == TOK_SYMBOL && p->current.value) {
                    /* Bare type name, including type parameters: Just a, Left a, Right b */
                    /* If it matches a known type parameter, record it as-is */
                    ctor.field_types = realloc(ctor.field_types,
                        sizeof(char*) * (ctor.field_count + 1));
                    ctor.field_types[ctor.field_count++] =
                        my_strdup(p->current.value);
                    p->current = lexer_next_token(p->lexer);
                } else if (p->current.type == TOK_LBRACKET) {
                    /* Either a named field `[name :: Type]` or a collection
                     * type `[Type]`. Do not discard collection fields: the
                     * token following the first symbol distinguishes the two
                     * forms. */
                    p->current = lexer_next_token(p->lexer); /* consume '[' */
                    char first_token[256] = {0};
                    if (p->current.value) {
                        snprintf(first_token, sizeof(first_token), "%s",
                                 p->current.value);
                        p->current = lexer_next_token(p->lexer);
                    }
                    bool named_field = p->current.type == TOK_SYMBOL &&
                                       p->current.value &&
                                       strcmp(p->current.value, "::") == 0;
                    if (named_field)
                        p->current = lexer_next_token(p->lexer);
                    /* collect the type tokens until ']' */
                    char type_buf[512] = {0};
                    if (!named_field) {
                        snprintf(type_buf, sizeof(type_buf), "[ %s",
                                 first_token);
                    }
                    int depth = 0;
                    while ((p->current.type != TOK_RBRACKET || depth > 0) &&
                           p->current.type != TOK_EOF) {
                        if (p->current.type == TOK_LBRACKET) depth++;
                        if (p->current.type == TOK_RBRACKET && depth > 0) depth--;
                        if (p->current.type == TOK_RBRACKET && depth == 0) break;
                        if (p->current.value) {
                            if (type_buf[0]) strncat(type_buf, " ",
                                sizeof(type_buf) - strlen(type_buf) - 1);
                            strncat(type_buf, p->current.value,
                                sizeof(type_buf) - strlen(type_buf) - 1);
                        }
                        p->current = lexer_next_token(p->lexer);
                    }
                    if (p->current.type == TOK_RBRACKET)
                        p->current = lexer_next_token(p->lexer); /* consume ']' */
                    if (!named_field)
                        strncat(type_buf, " ]",
                                sizeof(type_buf) - strlen(type_buf) - 1);
                    if (type_buf[0]) {
                        ctor.field_types = realloc(ctor.field_types,
                            sizeof(char*) * (ctor.field_count + 1));
                        ctor.field_types[ctor.field_count++] = my_strdup(type_buf);
                    }
                } else if (p->current.type == TOK_LPAREN) {
                    /* Parenthesized type: (Json) or (String Json) or ((String Json))
                     * Collect the entire (...) including nested parens as a type string */
                    char type_buf[512] = {0};
                    int depth = 0;
                    while (p->current.type != TOK_EOF) {
                        if (p->current.type == TOK_LPAREN) {
                            depth++;
                            if (type_buf[0]) strncat(type_buf, " ",
                                sizeof(type_buf) - strlen(type_buf) - 1);
                            strncat(type_buf, "(",
                                sizeof(type_buf) - strlen(type_buf) - 1);
                            p->current = lexer_next_token(p->lexer);
                        } else if (p->current.type == TOK_RPAREN) {
                            depth--;
                            strncat(type_buf, ")",
                                sizeof(type_buf) - strlen(type_buf) - 1);
                            p->current = lexer_next_token(p->lexer);
                            if (depth == 0) break;
                        } else {
                            if (type_buf[0] && type_buf[strlen(type_buf)-1] != '(') {
                                strncat(type_buf, " ",
                                    sizeof(type_buf) - strlen(type_buf) - 1);
                            }
                            if (p->current.value) {
                                strncat(type_buf, p->current.value,
                                    sizeof(type_buf) - strlen(type_buf) - 1);
                            } else if (p->current.type == TOK_ARROW) {
                                strncat(type_buf, "->",
                                    sizeof(type_buf) - strlen(type_buf) - 1);
                            }
                            p->current = lexer_next_token(p->lexer);
                        }
                    }
                    if (type_buf[0]) {
                        ctor.field_types = realloc(ctor.field_types,
                            sizeof(char*) * (ctor.field_count + 1));
                        ctor.field_types[ctor.field_count++] = my_strdup(type_buf);
                    }
                } else {
                    p->current = lexer_next_token(p->lexer);
                }
            }

            ctors = realloc(ctors, sizeof(ASTDataConstructor) * (nctors + 1));
            ctors[nctors++] = ctor;
        }

        if (p->current.type != TOK_RPAREN)
            compiler_error(p->current.line, p->current.column,
                           "Expected ')' to close data '%s'", dat_name);
        int end_col = p->current.column + 1;
        p->current = lexer_next_token(p->lexer);

        ast_free(list);
        AST *node = ast_new_data(dat_name, NULL, type_params, type_param_count,
                                  ctors, nctors, deriving, nderiving);
        free(dat_name);
        node->line       = dat_line;
        node->column     = dat_col;
        node->end_column = end_col;
        return node;
    }

    // (layout Name [field :: Type] ... :packed True :align 16)
    // Supports a trailing 'where' block for method definitions.
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "layout") == 0) {

        int lay_line = p->current.line, lay_col = p->current.column;
        p->current = lexer_next_token(p->lexer); /* consume 'layout' */

        if (p->current.type != TOK_SYMBOL)
            compiler_error(p->current.line, p->current.column,
                           "Expected layout name after 'layout'");
        char *lay_name = my_strdup(p->current.value);
        p->current = lexer_next_token(p->lexer);

        ASTLayoutField *fields = NULL;
        int             nfields = 0;
        int             nfields_cap = 0;
        bool            packed  = false;
        int             align   = 0;

        while (p->current.type != TOK_RPAREN &&
               p->current.type != TOK_EOF) {

            /* :packed True/False */
            if (p->current.type == TOK_KEYWORD &&
                strcmp(p->current.value, "packed") == 0) {
                p->current = lexer_next_token(p->lexer);
                if (p->current.type == TOK_SYMBOL &&
                    strcmp(p->current.value, "True") == 0)
                    packed = true;
                p->current = lexer_next_token(p->lexer);
                continue;
            }
            /* :align N */
            if (p->current.type == TOK_KEYWORD &&
                strcmp(p->current.value, "align") == 0) {
                p->current = lexer_next_token(p->lexer);
                if (p->current.type == TOK_NUMBER && p->current.value)
                    align = atoi(p->current.value);
                p->current = lexer_next_token(p->lexer);
                continue;
            }

            if (p->current.type == TOK_KEYWORD) {
                p->current = lexer_next_token(p->lexer);
                parser_skip_layout_until_boundary(p);
                continue;
            }

            parser_skip_layout_until_boundary(p);

            if (p->current.type == TOK_RPAREN ||
                p->current.type == TOK_EOF)
                break;

            /* 'where' block: method declarations */
            if (p->current.type == TOK_SYMBOL &&
                strcmp(p->current.value, "where") == 0) {
                p->current = lexer_next_token(p->lexer); /* consume 'where' */

                while (p->current.type != TOK_RPAREN &&
                       p->current.type != TOK_EOF) {

                    while (parser_current_is_line_directive(p))
                        parser_skip_line_directive(p);

                    bool signature_wrapped = false;
                    if (p->current.type == TOK_LBRACKET) {
                        signature_wrapped = true;
                        p->current = lexer_next_token(p->lexer);
                    }

                    bool method_wrapped = false;
                    if (p->current.type == TOK_LPAREN) {
                        Lexer lookahead = *p->lexer;
                        Token next = lexer_next_token(&lookahead);
                        method_wrapped = next.type == TOK_SYMBOL &&
                                         next.value &&
                                         strcmp(next.value, "method") == 0;
                        free(next.value);
                        if (method_wrapped)
                            p->current = lexer_next_token(p->lexer);
                    }

                    if (p->current.type != TOK_SYMBOL ||
                        strcmp(p->current.value, "method") != 0) {
                        compiler_error(p->current.line, p->current.column,
                                       "Expected 'method' in layout where block, got '%s'",
                                       p->current.value ? p->current.value : "?");
                    }
                    p->current = lexer_next_token(p->lexer); /* consume 'method' */

                    if (p->current.type != TOK_SYMBOL)
                        compiler_error(p->current.line, p->current.column,
                                       "Expected method name after 'method'");
                    char *mname = my_strdup(p->current.value);
                    int mline   = p->current.line;
                    int mcol    = p->current.column;
                    p->current  = lexer_next_token(p->lexer);

                    if (!(p->current.type == TOK_SYMBOL &&
                          strcmp(p->current.value, "::") == 0))
                        compiler_error(p->current.line, p->current.column,
                                       "Expected '::' after method name '%s'", mname);
                    p->current = lexer_next_token(p->lexer); /* consume '::' */

                    /* Collect signature tokens, replacing 'Self' with lay_name,
                     * stopping when we detect the start of the body clause. */
                    char sig_buf[512] = {0};
                    while (p->current.type != TOK_EOF &&
                           p->current.type != TOK_RPAREN &&
                           !(signature_wrapped &&
                             p->current.type == TOK_RBRACKET) &&
                           p->current.type != TOK_KEYWORD &&
                           !(p->current.type == TOK_SYMBOL &&
                             strcmp(p->current.value, "method") == 0)) {

                        const char *tv = NULL;
                        if (p->current.type == TOK_SYMBOL && p->current.value) {
                            if (strcmp(p->current.value, "Self") == 0)
                                tv = lay_name;
                            else
                                tv = p->current.value;
                        } else if (p->current.type == TOK_ARROW) {
                            tv = "->";
                        }

                        /* Stop at body clause: lowercase sym followed by
                         * another lowercase sym or '->' after a sig with '->' */
                        if (p->current.type == TOK_SYMBOL && p->current.value &&
                            p->current.value[0] >= 'a' && p->current.value[0] <= 'z' &&
                            strstr(sig_buf, "->")) {
                            Lexer peek_lex = *p->lexer;
                            Token peek_tok = lexer_next_token(&peek_lex);
                            bool next_is_param_or_arrow =
                                (peek_tok.type == TOK_ARROW) ||
                                (peek_tok.type == TOK_SYMBOL && peek_tok.value &&
                                 peek_tok.value[0] >= 'a' && peek_tok.value[0] <= 'z');
                            free(peek_tok.value);
                            if (next_is_param_or_arrow)
                                break;
                        }

                        if (tv) {
                            if (sig_buf[0]) strncat(sig_buf, " ",
                                sizeof(sig_buf) - strlen(sig_buf) - 1);
                            strncat(sig_buf, tv,
                                sizeof(sig_buf) - strlen(sig_buf) - 1);
                        }
                        p->current = lexer_next_token(p->lexer);
                    }

                    if (signature_wrapped &&
                        p->current.type == TOK_RBRACKET)
                        p->current = lexer_next_token(p->lexer);

                    /* Count params: number of '->' in sig minus 1 (last is return) */
                    int mparam_count = 0;
                    {
                        const char *s = sig_buf;
                        while ((s = strstr(s, "->")) != NULL) {
                            mparam_count++;
                            s += 2;
                        }
                        if (mparam_count > 0) mparam_count--;
                        if (mparam_count < 0) mparam_count = 0;
                    }

                    /* Consume method metadata between the type signature and
                     * the body clause. Wisp emits:
                     *
                     *   (method name :: Type :doc "..." params -> body)
                     *
                     * Metadata is not part of the type signature and must not
                     * be treated as a body expression. */
                    while (p->current.type == TOK_KEYWORD) {
                        if (strcmp(p->current.value, "doc") == 0 ||
                            strcmp(p->current.value, "alias") == 0) {
                            p->current = lexer_next_token(p->lexer);

                            if (p->current.type == TOK_STRING ||
                                p->current.type == TOK_SYMBOL) {
                                p->current = lexer_next_token(p->lexer);
                            }
                        } else {
                            break;
                        }
                    }

                    /* Parse body clause: param_name* -> expr */
                    char *pnames[64];
                    int actual_params = 0;
                    while (p->current.type == TOK_SYMBOL &&
                           p->current.value &&
                           p->current.value[0] >= 'a' && p->current.value[0] <= 'z' &&
                           actual_params < mparam_count + 8 &&
                           actual_params < 64) {
                        Lexer peek_lex = *p->lexer;
                        Token peek_tok = lexer_next_token(&peek_lex);
                        bool is_param = (peek_tok.type == TOK_ARROW) ||
                                        (peek_tok.type == TOK_SYMBOL && peek_tok.value &&
                                         peek_tok.value[0] >= 'a' && peek_tok.value[0] <= 'z');
                        free(peek_tok.value);
                        if (!is_param) break;
                        pnames[actual_params++] = my_strdup(p->current.value);
                        p->current = lexer_next_token(p->lexer);
                    }

                    if (p->current.type == TOK_ARROW)
                        p->current = lexer_next_token(p->lexer);

                    if (p->current.type == TOK_RPAREN ||
                        p->current.type == TOK_EOF) {
                        compiler_error(p->current.line, p->current.column,
                                       "Expected method body after '->'");
                    }

                    AST *body_expr = parse_expr(p);

                    /* Split sig by '->' to get param types and return type */
                    char *sig_copy = my_strdup(sig_buf);
                    char *parts[32];
                    int nparts = 0;
                    char *tok_ptr = sig_copy;
                    char *arrow_pos;
                    while ((arrow_pos = strstr(tok_ptr, "->")) != NULL && nparts < 31) {
                        *arrow_pos = '\0';
                        char *s = tok_ptr;
                        while (*s == ' ') s++;
                        char *e = s + strlen(s);
                        while (e > s && *(e-1) == ' ') e--;
                        *e = '\0';
                        parts[nparts++] = s;
                        tok_ptr = arrow_pos + 2;
                    }
                    {
                        char *s = tok_ptr;
                        while (*s == ' ') s++;
                        char *e = s + strlen(s);
                        while (e > s && *(e-1) == ' ') e--;
                        *e = '\0';
                        parts[nparts++] = s;
                    }

                    ASTParam *mparams = malloc(sizeof(ASTParam) * (actual_params ? actual_params : 1));
                    for (int i = 0; i < actual_params; i++) {
                        mparams[i].name = my_strdup(pnames[i]);
                        if (i < nparts - 1 && parts[i][0]) {
                            char pt_buf[4096];
                            snprintf(pt_buf, sizeof(pt_buf), "%s", parts[i]);
                            char *self_pos;
                            while ((self_pos = strstr(pt_buf, "Self")) != NULL) {
                                char tmp[4096];
                                size_t prefix_len = self_pos - pt_buf;
                                snprintf(tmp, sizeof(tmp), "%.*s%s%s",
                                         (int)prefix_len, pt_buf,
                                         lay_name, self_pos + 4);
                                snprintf(pt_buf, sizeof(pt_buf), "%s", tmp);
                            }
                            mparams[i].type_name = my_strdup(pt_buf);
                        } else {
                            mparams[i].type_name = NULL;
                        }
                        mparams[i].is_rest = false;
                        mparams[i].is_anon = false;
                    }
                    for (int i = 0; i < actual_params; i++) free(pnames[i]);
                    free(sig_copy);

                    char *ret_type = (nparts > 0 && parts[nparts-1][0])
                                     ? my_strdup(parts[nparts-1]) : NULL;
                    if (ret_type) {
                        char rt_buf[4096];
                        snprintf(rt_buf, sizeof(rt_buf), "%s", ret_type);
                        char *self_pos;
                        while ((self_pos = strstr(rt_buf, "Self")) != NULL) {
                            char tmp[4096];
                            size_t prefix_len = self_pos - rt_buf;
                            snprintf(tmp, sizeof(tmp), "%.*s%s%s",
                                     (int)prefix_len, rt_buf, lay_name, self_pos + 4);
                            snprintf(rt_buf, sizeof(rt_buf), "%s", tmp);
                        }
                        free(ret_type);
                        ret_type = my_strdup(rt_buf);
                    }

                    AST **body_exprs = malloc(sizeof(AST*));
                    body_exprs[0] = body_expr;
                    AST *method_lam = ast_new_lambda(mparams, actual_params,
                                                     ret_type, NULL, NULL, false,
                                                     body_expr, body_exprs, 1);
                    method_lam->line   = mline;
                    method_lam->column = mcol;
                    free(ret_type);

                    char full_name[512];
                    snprintf(full_name, sizeof(full_name), "%s.%s", lay_name, mname);
                    free(mname);

                    AST *def = ast_new_list();
                    ast_list_append(def, ast_new_symbol("define"));
                    AST *fname_ast = ast_new_symbol(full_name);
                    fname_ast->line   = mline;
                    fname_ast->column = mcol;
                    ast_list_append(def, fname_ast);
                    ast_list_append(def, method_lam);
                    def->line   = mline;
                    def->column = mcol;

                    g_pending_defines = realloc(g_pending_defines,
                        sizeof(AST*) * (g_pending_define_count + 1));
                    g_pending_defines[g_pending_define_count++] = def;

                    if (method_wrapped && p->current.type == TOK_RPAREN)
                        p->current = lexer_next_token(p->lexer);
                }
                break; /* 'where' is always last in a layout block */
            }

            /* [field :: Type] or [field :: [ElemType Size]] */
            if (p->current.type != TOK_LBRACKET) {
                parser_skip_layout_item(p);
                continue;
            }
            p->current = lexer_next_token(p->lexer); /* consume '[' */

            if (p->current.type != TOK_SYMBOL)
                compiler_error(p->current.line, p->current.column,
                               "Expected field name in layout");
            char *fname = my_strdup(p->current.value);
            p->current = lexer_next_token(p->lexer);

            bool is_ptr = false;
            if (p->current.type == TOK_ARROW) {
                is_ptr = true;
                p->current = lexer_next_token(p->lexer);
            } else if (p->current.type == TOK_SYMBOL &&
                       strcmp(p->current.value, "::") == 0) {
                p->current = lexer_next_token(p->lexer);
            } else {
                compiler_error(p->current.line, p->current.column,
                               "Expected '::' or '->' after layout field name '%s'", fname);
            }

            ASTLayoutField field = {0};
            field.name   = fname;
            field.is_ptr = is_ptr;

            /* Check for array sugar: [field :: [ElemType Size]] */
            if (p->current.type == TOK_LBRACKET) {
                p->current = lexer_next_token(p->lexer); /* consume '[' */
                if (p->current.type != TOK_SYMBOL)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected element type in array field");
                field.array_elem = my_strdup(p->current.value);
                p->current = lexer_next_token(p->lexer);
                field.array_size = -1;
                if (p->current.type == TOK_NUMBER && p->current.value) {
                    field.array_size = atoi(p->current.value);
                    p->current = lexer_next_token(p->lexer);
                }
                if (p->current.type != TOK_RBRACKET)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected ']' to close array field type");
                p->current = lexer_next_token(p->lexer);
                field.is_array = true;
            } else {
                /* Plain type: collect tokens until ']' */
                char type_buf[512] = {0};
                while (p->current.type != TOK_RBRACKET &&
                       p->current.type != TOK_EOF) {
                    const char *tv = p->current.value
                        ? p->current.value
                        : (p->current.type == TOK_ARROW ? "->" : NULL);
                    if (tv) {
                        if (type_buf[0]) strncat(type_buf, " ",
                            sizeof(type_buf) - strlen(type_buf) - 1);
                        strncat(type_buf, tv,
                            sizeof(type_buf) - strlen(type_buf) - 1);
                    }
                    p->current = lexer_next_token(p->lexer);
                }
                field.type_name = my_strdup(type_buf);
                field.is_array  = false;
            }

            if (p->current.type != TOK_RBRACKET)
                compiler_error(p->current.line, p->current.column,
                               "Expected ']' to close layout field");
            p->current = lexer_next_token(p->lexer);

            char *field_docstring = parser_collect_layout_docstring(p);
            if (field_docstring) {
                register_layout_field_docstring(lay_name, field.name,
                                                field_docstring);
                free(field_docstring);
            }

            if (nfields >= nfields_cap) {
                nfields_cap = nfields_cap == 0 ? 8 : nfields_cap * 2;
                fields = realloc(fields, sizeof(ASTLayoutField) * nfields_cap);
            }
            fields[nfields++] = field;
        }

        if (p->current.type != TOK_RPAREN)
            compiler_error(p->current.line, p->current.column,
                           "Expected ')' to close layout '%s'", lay_name);
        int end_col = p->current.column + 1;
        p->current = lexer_next_token(p->lexer);

        ast_free(list);
        AST *node = ast_new_layout(lay_name, fields, nfields, packed, align);
        register_layout_fields(lay_name, fields, nfields);
        free(lay_name);
        node->line       = lay_line;
        node->column     = lay_col;
        node->end_column = end_col;
        return node;
    }

    /* Top-level method definition for type files (Int.mon, String.mon, etc.)
     * Syntax (from wisp):
     *   method [name : Self : -> :: RetType]
     *     param -> body
     * The current filename must be TypeName.mon — Self resolves to TypeName.
     * Emits: (define TypeName.name (lambda (self ...) body))
     * via g_pending_defines, same as layout where methods.              */
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "method") == 0) {

        int meth_line = p->current.line;
        int meth_col  = p->current.column;
        p->current = lexer_next_token(p->lexer); /* consume 'method' */

        /* Derive type name from filename: /path/to/Int.mon -> "Int" */
        char type_name_buf[256] = {0};
        if (current_filename) {
            /* Find last path separator */
            const char *base = current_filename;
            const char *sep  = strrchr(current_filename, '/');
            if (!sep) sep = strrchr(current_filename, '\\');
            if (sep) base = sep + 1;
            /* Copy stem (everything before last '.') */
            const char *dot = strrchr(base, '.');
            size_t stem_len = dot ? (size_t)(dot - base) : strlen(base);
            if (stem_len >= sizeof(type_name_buf))
                stem_len = sizeof(type_name_buf) - 1;
            memcpy(type_name_buf, base, stem_len);
            type_name_buf[stem_len] = '\0';
        }

        /* Validate: type name must start with uppercase */
        if (!type_name_buf[0] || type_name_buf[0] < 'A' || type_name_buf[0] > 'Z') {
            compiler_error(meth_line, meth_col,
                "top-level 'method' is only allowed in type files named Type.mon "
                "(e.g. Int.mon, String.mon) — this file ('%s') does not name a type",
                current_filename ? current_filename : "<unknown>");
        }

        const char *lay_name = type_name_buf;

        /* Parse the signature bracket: [name : Self : -> :: RetType]
         * or bare symbol name followed by :: tokens (Lisp mode).
         * We extract: method name, param types, return type.           */
        char mname[256]   = {0};
        char sig_buf[512] = {0};

        if (p->current.type == TOK_LBRACKET) {
            /* Wisp mode: [double : Self : -> :: Int]
             * First symbol inside is the method name.
             * Rest (after first colon) is the type signature.
             * We reassemble: strip the name, join remaining tokens
             * replacing ':' with '->' for type reconstruction.         */
            p->current = lexer_next_token(p->lexer); /* consume '[' */

            /* First token = method name */
            if (p->current.type != TOK_SYMBOL)
                compiler_error(p->current.line, p->current.column,
                               "Expected method name after 'method'");
            strncpy(mname, p->current.value, sizeof(mname) - 1);
            p->current = lexer_next_token(p->lexer); /* consume name */

            /* Consume leading ':' separator (wisp puts one here) */
            if (p->current.type == TOK_COLON)
                p->current = lexer_next_token(p->lexer);

            /* Now collect remaining tokens until ']' building type sig.
             * Wisp produces:  Self : -> :: Int
             * We want:        Self -> Int
             * Rules:
             *   bare ':'  before '->'  -> skip (it is the wisp separator)
             *   '::'                   -> keep as-is
             *   everything else        -> keep                           */
            while (p->current.type != TOK_RBRACKET &&
                   p->current.type != TOK_EOF) {

                /* bare colon — wisp separator, skip */
                if (p->current.type == TOK_COLON) {
                    p->current = lexer_next_token(p->lexer);
                    continue;
                }

                const char *tv = NULL;
                if (p->current.type == TOK_ARROW)       tv = "->";
                else if (p->current.type == TOK_SYMBOL)  tv = p->current.value;

                if (tv) {
                    /* Replace Self with lay_name */
                    const char *emit = (strcmp(tv, "Self") == 0) ? lay_name : tv;
                    if (sig_buf[0]) strncat(sig_buf, " ",
                        sizeof(sig_buf) - strlen(sig_buf) - 1);
                    strncat(sig_buf, emit,
                        sizeof(sig_buf) - strlen(sig_buf) - 1);
                }
                p->current = lexer_next_token(p->lexer);
            }
            if (p->current.type == TOK_RBRACKET)
                p->current = lexer_next_token(p->lexer); /* consume ']' */

        } else if (p->current.type == TOK_SYMBOL) {
            /* Lisp mode: method name :: Self -> Int */
            strncpy(mname, p->current.value, sizeof(mname) - 1);
            p->current = lexer_next_token(p->lexer); /* consume name */

            /* consume '::' */
            if (p->current.type == TOK_SYMBOL &&
                strcmp(p->current.value, "::") == 0)
                p->current = lexer_next_token(p->lexer);

            /* collect type sig until body.
             *
             * Tuple types and function types may contain parentheses inside
             * the method signature, so do not stop on every TOK_RPAREN.
             * Stop on TOK_RPAREN only when it closes the outer method form.
             *
             * Also, lowercase symbols are valid type variables. In:
             *
             *   method fst :: (a, b) -> a pair | True -> ...
             *
             * the first lowercase 'a' after '->' is the return type, and
             * 'pair' is the first body pattern. Therefore do not stop on a
             * lowercase symbol immediately after a signature arrow.
             */
            int sig_depth = 0;
            bool sig_last_was_arrow = false;
            bool has_explicit_clause_boundary = false;
            {
                Lexer boundary_lex = *p->lexer;
                Token boundary_tok = p->current;
                if (boundary_tok.value)
                    boundary_tok.value = my_strdup(boundary_tok.value);
                int boundary_depth = 0;
                while (boundary_tok.type != TOK_EOF) {
                    if (boundary_tok.type == TOK_KEYWORD &&
                        boundary_tok.value &&
                        strcmp(boundary_tok.value, "clauses") == 0) {
                        has_explicit_clause_boundary = true;
                        free(boundary_tok.value);
                        break;
                    }
                    if (boundary_tok.type == TOK_LPAREN ||
                        boundary_tok.type == TOK_LBRACKET ||
                        boundary_tok.type == TOK_LBRACE ||
                        boundary_tok.type == TOK_HASH_LBRACE) {
                        boundary_depth++;
                    } else if (boundary_tok.type == TOK_RPAREN ||
                               boundary_tok.type == TOK_RBRACKET ||
                               boundary_tok.type == TOK_RBRACE) {
                        if (boundary_depth == 0) {
                            free(boundary_tok.value);
                            break;
                        }
                        boundary_depth--;
                    }
                    free(boundary_tok.value);
                    boundary_tok = lexer_next_token(&boundary_lex);
                }
                if (boundary_tok.type == TOK_EOF) {
                    free(boundary_tok.value);
                }
            }

            while (p->current.type != TOK_EOF &&
                   !(sig_depth == 0 && p->current.type == TOK_RPAREN) &&
                   !(sig_depth == 0 && p->current.type == TOK_KEYWORD)) {
                /* Wisp keeps the signature on the `method` line and starts
                 * clauses on the following line.  This is the authoritative
                 * boundary for polymorphic applications such as
                 * `Either e a -> c` and pattern clauses beginning with `[]`.
                 * The older token-shape heuristic remains below for compact
                 * one-line Lisp forms. */
                if (sig_depth == 0 && strstr(sig_buf, "->") &&
                    p->current.line > meth_line) {
                    break;
                }

                if (!has_explicit_clause_boundary &&
                    sig_depth == 0 &&
                    !sig_last_was_arrow &&
                    p->current.type == TOK_SYMBOL &&
                    p->current.value &&
                    p->current.value[0] >= 'a' &&
                    p->current.value[0] <= 'z' &&
                    strstr(sig_buf, "->")) {
                    Lexer pk = *p->lexer;
                    Token pt = lexer_next_token(&pk);
                    bool starts_body =
                        (pt.type == TOK_ARROW) ||
                        (pt.type == TOK_PIPE) ||
                        (pt.type == TOK_SYMBOL && pt.value &&
                         (strcmp(pt.value, "|") == 0 ||
                          (pt.value[0] >= 'a' && pt.value[0] <= 'z')));
                    free(pt.value);
                    if (starts_body)
                        break;
                }

                const char *tv = NULL;
                char punct[2] = {0, 0};
                bool current_is_arrow = false;

                if (p->current.type == TOK_ARROW) {
                    tv = "->";
                    current_is_arrow = true;
                } else if (p->current.type == TOK_SYMBOL) {
                    /* In method signatures a bare dash is the compact
                     * parameter separator: A - B -> C == A -> B -> C. */
                    if (sig_depth == 0 && p->current.value &&
                        strcmp(p->current.value, "-") == 0) {
                        tv = "->";
                        current_is_arrow = true;
                    } else {
                        tv = p->current.value;
                    }
                } else if (p->current.type == TOK_LPAREN) {
                    punct[0] = '(';
                    tv = punct;
                    sig_depth++;
                } else if (p->current.type == TOK_LBRACKET) {
                    punct[0] = '[';
                    tv = punct;
                    sig_depth++;
                } else if (p->current.type == TOK_LBRACE ||
                           p->current.type == TOK_HASH_LBRACE) {
                    punct[0] = '{';
                    tv = punct;
                    sig_depth++;
                } else if (p->current.type == TOK_RPAREN) {
                    if (sig_depth <= 0)
                        break;
                    sig_depth--;
                    punct[0] = ')';
                    tv = punct;
                } else if (p->current.type == TOK_RBRACKET) {
                    if (sig_depth > 0)
                        sig_depth--;
                    punct[0] = ']';
                    tv = punct;
                } else if (p->current.type == TOK_RBRACE) {
                    if (sig_depth > 0)
                        sig_depth--;
                    punct[0] = '}';
                    tv = punct;
                }

                if (tv) {
                    const char *emit = (strcmp(tv, "Self") == 0) ? lay_name : tv;
                    if (sig_buf[0]) strncat(sig_buf, " ",
                        sizeof(sig_buf) - strlen(sig_buf) - 1);
                    strncat(sig_buf, emit,
                        sizeof(sig_buf) - strlen(sig_buf) - 1);
                }

                sig_last_was_arrow = current_is_arrow;
                p->current = lexer_next_token(p->lexer);
            }

            if (getenv("MONAD_METHOD_DEBUG")) {
                fprintf(stderr,
                        "[reader-method] top name=%s sig='%s' next_type=%d next='%s'\n",
                        mname,
                        sig_buf,
                        p->current.type,
                        p->current.value ? p->current.value : "NULL");
            }

        } else {
            compiler_error(p->current.line, p->current.column,
                           "Expected method name after 'method'");
        }

        if (!mname[0])
            compiler_error(meth_line, meth_col,
                           "method declaration is missing a name");

        /* Split sig_buf by top-level '->' only.
         * Inner arrows inside function parameter types must not count as
         * method parameters, e.g. ((a, b) -> c) -> a -> b -> c. */
        char *sig_copy = my_strdup(sig_buf);
        char *parts[32];
        int nparts = 0;
        char *type_sig = sig_copy;
        {
            int context_depth = 0;
            for (char *scan = sig_copy; scan[0] && scan[1]; scan++) {
                if (*scan == '(' || *scan == '[' || *scan == '{')
                    context_depth++;
                else if (*scan == ')' || *scan == ']' || *scan == '}') {
                    if (context_depth > 0) context_depth--;
                } else if (context_depth == 0 &&
                           scan[0] == '=' && scan[1] == '>') {
                    type_sig = scan + 2;
                    while (*type_sig == ' ' || *type_sig == '\t')
                        type_sig++;
                    break;
                }
            }
        }
        char *seg_start = type_sig;
        char *q = type_sig;
        int split_depth = 0;

        while (*q && nparts < 31) {
            if (*q == '(' || *q == '[' || *q == '{') {
                split_depth++;
                q++;
                continue;
            }

            if (*q == ')' || *q == ']' || *q == '}') {
                if (split_depth > 0)
                    split_depth--;
                q++;
                continue;
            }

            if (split_depth == 0 && q[0] == '-' && q[1] == '>') {
                q[0] = '\0';

                char *s = seg_start;
                while (*s == ' ') s++;
                char *e = s + strlen(s);
                while (e > s && *(e - 1) == ' ') e--;
                *e = '\0';

                parts[nparts++] = s;

                q += 2;
                seg_start = q;
                continue;
            }

            q++;
        }

        {
            char *s = seg_start;
            while (*s == ' ') s++;
            char *e2 = s + strlen(s);
            while (e2 > s && *(e2 - 1) == ' ') e2--;
            *e2 = '\0';
            parts[nparts++] = s;
        }

        /* Count params from arrows: N arrows = N params, last part = ret */
        int mparam_count = nparts > 1 ? nparts - 1 : 0;

        /* Build params with types from sig parts. Method clauses are parsed
         * as pmatch clauses, so the lambda argument names must be synthetic;
         * clause names like c are pattern binders, not lambda parameters. */
        ASTParam *mparams = malloc(sizeof(ASTParam) * (mparam_count ? mparam_count : 1));
        for (int i = 0; i < mparam_count; i++) {
            char pname_buf[64];
            snprintf(pname_buf, sizeof(pname_buf), "__method_arg_%d", i);
            mparams[i].name = my_strdup(pname_buf);

            if (i < nparts - 1 && parts[i][0]) {
                char pt_buf[4096];
                snprintf(pt_buf, sizeof(pt_buf), "%s", parts[i]);
                char *self_pos2;
                while ((self_pos2 = strstr(pt_buf, "Self")) != NULL) {
                    char tmp2[4096];
                    size_t plen = self_pos2 - pt_buf;
                    snprintf(tmp2, sizeof(tmp2), "%.*s%s%s",
                             (int)plen, pt_buf, lay_name, self_pos2 + 4);
                    strncpy(pt_buf, tmp2, sizeof(pt_buf) - 1);
                    pt_buf[sizeof(pt_buf) - 1] = '\0';
                }
                char *expanded_param = reader_type_syntax_expand(pt_buf);
                mparams[i].type_name = expanded_param
                    ? expanded_param : my_strdup(pt_buf);
            } else {
                mparams[i].type_name = NULL;
            }

            mparams[i].is_rest = false;
            mparams[i].is_anon = true;
        }

        char *ret_type2 = (nparts > 0 && parts[nparts-1][0])
                          ? my_strdup(parts[nparts-1]) : NULL;
        if (ret_type2) {
            char rt_buf2[4096];
            strncpy(rt_buf2, ret_type2, sizeof(rt_buf2) - 1);
            rt_buf2[sizeof(rt_buf2) - 1] = '\0';
            char *self_pos3;
            while ((self_pos3 = strstr(rt_buf2, "Self")) != NULL) {
                char tmp3[4096];
                size_t plen3 = self_pos3 - rt_buf2;
                snprintf(tmp3, sizeof(tmp3), "%.*s%s%s",
                         (int)plen3, rt_buf2, lay_name, self_pos3 + 4);
                strncpy(rt_buf2, tmp3, sizeof(rt_buf2) - 1);
                rt_buf2[sizeof(rt_buf2) - 1] = '\0';
            }
            free(ret_type2);
            char *expanded_return = reader_type_syntax_expand(rt_buf2);
            ret_type2 = expanded_return
                ? expanded_return : my_strdup(rt_buf2);
        }

        /* Wisp emits an explicit boundary between a method's type and its
         * clauses.  Without it, `Either e a -> c` followed by `f g value ->`
         * is grammatically ambiguous after layout has been removed. */
        if (p->current.type == TOK_KEYWORD && p->current.value &&
            strcmp(p->current.value, "clauses") == 0) {
            p->current = lexer_next_token(p->lexer);
        }

        bool method_has_pmatch = false;
        if (mparam_count > 0 &&
            p->current.type != TOK_RPAREN &&
            p->current.type != TOK_EOF) {
            Lexer scan_lex = *p->lexer;
            Token scan_tok = p->current;
            if (scan_tok.value) scan_tok.value = my_strdup(scan_tok.value);

            int scan_depth = 0;
            while (!(scan_tok.type == TOK_RPAREN && scan_depth == 0) &&
                   scan_tok.type != TOK_EOF &&
                   scan_tok.type != TOK_KEYWORD) {
                if (scan_tok.type == TOK_LPAREN ||
                    scan_tok.type == TOK_LBRACKET ||
                    scan_tok.type == TOK_LBRACE ||
                    scan_tok.type == TOK_HASH_LBRACE) {
                    scan_depth++;
                }

                if ((scan_tok.type == TOK_RPAREN ||
                     scan_tok.type == TOK_RBRACKET ||
                     scan_tok.type == TOK_RBRACE) &&
                    scan_depth > 0) {
                    scan_depth--;
                }

                if (scan_depth == 0 &&
                    (scan_tok.type == TOK_ARROW ||
                     scan_tok.type == TOK_PIPE ||
                     (scan_tok.type == TOK_SYMBOL &&
                      scan_tok.value &&
                      strcmp(scan_tok.value, "|") == 0))) {
                    method_has_pmatch = true;
                    free(scan_tok.value);
                    break;
                }

                free(scan_tok.value);
                scan_tok = lexer_next_token(&scan_lex);
            }

            if (!method_has_pmatch) {
                free(scan_tok.value);
            }
        }

        AST *body_expr = NULL;
        AST *method_pattern_match = NULL;
        if (method_has_pmatch && mparam_count > 0) {
            AST *pm = parse_pmatch_clauses(p, mparam_count);
            pm->line = meth_line;
            pm->column = meth_col;
            pmatch_validate_ignored_signature_params(pm, mparams, mparam_count);
            pmatch_rename_anon_params(pm, mparams, mparam_count);
            method_pattern_match = ast_clone(pm);
            body_expr = pmatch_desugar(pm, mparams, mparam_count);

            for (int _i = 0; _i < pm->pmatch.clause_count; _i++) {
                ASTPMatchClause *cl = &pm->pmatch.clauses[_i];
                for (int _j = 0; _j < cl->pattern_count; _j++) {
                    ast_pattern_free(&cl->patterns[_j]);
                }
                free(cl->patterns);
            }
            free(pm->pmatch.clauses);
            free(pm);
        } else {
            body_expr = parse_expr(p);
        }

        DefineMetadata meta = parse_define_metadata(p);

        if (p->current.type != TOK_RPAREN) {
            compiler_error(p->current.line, p->current.column,
                           "Expected ')' to close method definition");
        }
        p->current = lexer_next_token(p->lexer);

        AST **body_exprs2 = malloc(sizeof(AST*));
        body_exprs2[0] = body_expr;
        AST *method_lam = ast_new_lambda(mparams, mparam_count,
                                         ret_type2, meta.docstring,
                                         meta.alias_name, false,
                                         body_expr, body_exprs2, 1);
        method_lam->lambda.pattern_match = method_pattern_match;
        method_lam->line   = meth_line;
        method_lam->column = meth_col;
        free(ret_type2);
        free(meta.docstring);
        free(meta.alias_name);
        free(sig_copy);

        /* Emit as (define TypeName.methodname lambda) */
        char full_mname[512];
        snprintf(full_mname, sizeof(full_mname), "%s.%s", lay_name, mname);

        AST *def = ast_new_list();
        ast_list_append(def, ast_new_symbol("define"));
        AST *fname_ast2 = ast_new_symbol(full_mname);
        fname_ast2->line   = meth_line;
        fname_ast2->column = meth_col;
        ast_list_append(def, fname_ast2);
        ast_list_append(def, method_lam);
        def->line   = meth_line;
        def->column = meth_col;

        ast_free(list);
        return def;
    }

    /* Module declarations.
     *
     * Old style, still supported:
     *   (module Name [a b c])
     *   (module Data.Char [a b c])
     *
     * New grouped style:
     *   (module Data.Char where
     *     :ascii nul tab lf
     *     :predicates lower? upper?)
     *
     * Group keywords are metadata for later. For now we flatten the exported
     * names into the old export array so the existing backend keeps working.
     */
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "module") == 0) {
        int mod_line = p->current.line;
        int mod_col  = p->current.column;

        p->current = lexer_next_token(p->lexer); /* consume module */

        if (p->current.type != TOK_SYMBOL || !p->current.value) {
            compiler_error(p->current.line, p->current.column,
                           "Expected module name after 'module'");
        }

        char module_name[512] = {0};
        strncat(module_name, p->current.value,
                sizeof(module_name) - strlen(module_name) - 1);
        p->current = lexer_next_token(p->lexer);

        while (p->current.type == TOK_DOT) {
            strncat(module_name, ".",
                    sizeof(module_name) - strlen(module_name) - 1);
            if (p->current.value) {
                strncat(module_name, p->current.value,
                        sizeof(module_name) - strlen(module_name) - 1);
            }
            p->current = lexer_next_token(p->lexer);
        }

        AST *exports = ast_new_array();

        if (p->current.type == TOK_SYMBOL &&
            p->current.value &&
            strcmp(p->current.value, "where") == 0) {
            p->current = lexer_next_token(p->lexer); /* consume optional where */
        }

        if (p->current.type == TOK_LBRACKET) {
            p->current = lexer_next_token(p->lexer); /* consume '[' */

            while (p->current.type != TOK_RBRACKET &&
                   p->current.type != TOK_EOF) {
                if (p->current.type == TOK_SYMBOL && p->current.value) {
                    ast_array_append(exports, ast_new_symbol(p->current.value));
                    p->current = lexer_next_token(p->lexer);
                    continue;
                }

                if (p->current.type == TOK_DOT && p->current.value) {
                    ast_array_append(exports, ast_new_symbol(p->current.value));
                    p->current = lexer_next_token(p->lexer);
                    continue;
                }

                if (p->current.type == TOK_KEYWORD) {
                    p->current = lexer_next_token(p->lexer);
                    continue;
                }

                AST *item = parse_expr(p);
                ast_array_append(exports, item);
            }

            if (p->current.type != TOK_RBRACKET) {
                compiler_error(p->current.line, p->current.column,
                               "Expected ']' to close module export list");
            }

            p->current = lexer_next_token(p->lexer); /* consume ']' */
        } else {
            while (p->current.type != TOK_RPAREN &&
                   p->current.type != TOK_EOF) {
                if (p->current.type == TOK_KEYWORD) {
                    /* Group metadata like :ascii, :predicates, :case.
                     * For now ignore the group key and keep the names. */
                    p->current = lexer_next_token(p->lexer);
                    continue;
                }

                if (p->current.type == TOK_SYMBOL &&
                    p->current.value &&
                    strcmp(p->current.value, "where") == 0) {
                    p->current = lexer_next_token(p->lexer);
                    continue;
                }

                if (p->current.type == TOK_SYMBOL && p->current.value) {
                    ast_array_append(exports, ast_new_symbol(p->current.value));
                    p->current = lexer_next_token(p->lexer);
                    continue;
                }

                if (p->current.type == TOK_DOT && p->current.value) {
                    ast_array_append(exports, ast_new_symbol(p->current.value));
                    p->current = lexer_next_token(p->lexer);
                    continue;
                }

                AST *item = parse_expr(p);
                ast_array_append(exports, item);
            }
        }

        if (p->current.type != TOK_RPAREN) {
            compiler_error(p->current.line, p->current.column,
                           "Expected ')' to close module declaration");
        }

        p->current = lexer_next_token(p->lexer); /* consume ')' */

        AST *result = ast_new_list();
        ast_list_append(result, ast_new_symbol("module"));
        ast_list_append(result, ast_new_symbol(module_name));
        ast_list_append(result, exports);

        ast_free(list);

        result->line   = mod_line;
        result->column = mod_col;
        return result;
    }

    /* (include <stdio.h>) or (include "myheader.h") */
    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "include") == 0) {

        int inc_line = p->current.line;
        int inc_col  = p->current.column;
        p->current = lexer_next_token(p->lexer); /* consume 'include' */

        /* Read the header name — could be a symbol like <stdio.h>
         * which the lexer tokenises as a comparison chain, or a string */
        bool system_include = false;
        char header_name[256] = {0};

        if (p->current.type == TOK_STRING) {
            /* "myheader.h" */
            strncpy(header_name, p->current.value, sizeof(header_name) - 1);
            system_include = false;
            p->current = lexer_next_token(p->lexer);
        } else if (p->current.type == TOK_SYMBOL &&
                   p->current.value[0] == '<') {
            /* <stdio.h> tokenised as a single symbol by some lexers */
            const char *s = p->current.value;
            size_t len = strlen(s);
            if (s[len-1] == '>') {
                /* strip < and > */
                strncpy(header_name, s + 1, len - 2);
                header_name[len - 2] = '\0';
            } else {
                strncpy(header_name, s + 1, sizeof(header_name) - 1);
            }
            system_include = true;
            p->current = lexer_next_token(p->lexer);
        } else {
            /* Fallback: collect tokens until ) building the header name */
            /* This handles <stdio.h> that got split across tokens */
            char buf[256] = {0};
            while (p->current.type != TOK_RPAREN &&
                   p->current.type != TOK_EOF) {
                if (p->current.value) {
                    strncat(buf, p->current.value,
                            sizeof(buf) - strlen(buf) - 1);
                }
                p->current = lexer_next_token(p->lexer);
            }
            /* strip < > if present */
            if (buf[0] == '<') {
                size_t blen = strlen(buf);
                if (buf[blen-1] == '>') buf[blen-1] = '\0';
                snprintf(header_name, sizeof(header_name), "%s", buf + 1);
                system_include = true;
            } else {
                snprintf(header_name, sizeof(header_name), "%s", buf);
                system_include = false;
            }
        }

        /* Parse optional :unprefix PREFIX1 PREFIX2 ... */
        char *unprefix_strs[16] = {0};
        int   unprefix_count    = 0;
        if (p->current.type == TOK_KEYWORD &&
            strcmp(p->current.value, "unprefix") == 0) {
            p->current = lexer_next_token(p->lexer); /* consume :unprefix */
            while (p->current.type == TOK_SYMBOL &&
                   p->current.type != TOK_RPAREN &&
                   p->current.type != TOK_EOF &&
                   unprefix_count < 16) {
                unprefix_strs[unprefix_count++] = strdup(p->current.value);
                p->current = lexer_next_token(p->lexer);
            }
        }
        if (p->current.type == TOK_RPAREN)
            p->current = lexer_next_token(p->lexer);
        /* Build (include "header_name" system_flag "pfx1" "pfx2" ...) */
        AST *result = ast_new_list();
        ast_list_append(result, ast_new_symbol("include"));
        ast_list_append(result, ast_new_string(header_name));
        ast_list_append(result, ast_new_symbol(system_include ? "system" : "local"));
        for (int i = 0; i < unprefix_count; i++) {
            ast_list_append(result, ast_new_string(unprefix_strs[i]));
            free(unprefix_strs[i]);
        }
        ast_free(list);
        result->line   = inc_line;
        result->column = inc_col;
        return result;
    }

    if (p->current.type == TOK_SYMBOL &&
        strcmp(p->current.value, "tests") == 0) {
        p->current = lexer_next_token(p->lexer);

        AST *node = ast_allocate();
        node->type = AST_TESTS;
        node->tests.assertions = NULL;
        node->tests.count = 0;

        /* Optional progress cookie:
         *   tests [1/5]
         *   tests [/]
         * For now this is metadata only. Parse it and ignore it.
         * Later the test runner can update it automatically. */
        if (p->current.type == TOK_LBRACKET) {
            int depth = 1;
            p->current = lexer_next_token(p->lexer);

            while (depth > 0 && p->current.type != TOK_EOF) {
                if (p->current.type == TOK_LBRACKET) {
                    depth++;
                } else if (p->current.type == TOK_RBRACKET) {
                    depth--;
                }

                p->current = lexer_next_token(p->lexer);
            }

            if (depth != 0) {
                compiler_error(p->current.line, p->current.column,
                               "Expected ']' to close tests progress cookie");
            }
        }

        while (p->current.type != TOK_RPAREN && p->current.type != TOK_EOF) {
            AST *assertion = parse_expr(p);
            node->tests.count++;
            node->tests.assertions = realloc(node->tests.assertions,
                                             sizeof(AST*) * node->tests.count);
            node->tests.assertions[node->tests.count - 1] = assertion;
        }

        if (p->current.type != TOK_RPAREN) {
            compiler_error(p->current.line, p->current.column,
                           "Expected ')' to close tests block");
        }
        p->current = lexer_next_token(p->lexer);

        ast_free(list);
        node->line = start_line;
        node->column = start_column;
        return node;
    }


    // Normal list — but check for range after first element
    // (start..end) or (start,step..end) or (start..)
    {
        // peek: is first non-whitespace token a number/symbol followed by .. ?
        // We parse first element then check
        if (p->current.type == TOK_RPAREN || p->current.type == TOK_EOF) {
            /* empty list () */
        } else if (reader_paren_has_top_level_comma(p)) {
            AST *first = reader_parse_tuple_element(p);

            if (!reader_is_tuple_separator(p))
                compiler_error(p->current.line, p->current.column,
                               "Expected ',' in tuple expression");

            p->current = lexer_next_token(p->lexer);

            if (p->current.type == TOK_RPAREN || p->current.type == TOK_EOF)
                compiler_error(p->current.line, p->current.column,
                               "Expected tuple element after ','");

            AST *second = reader_parse_tuple_element(p);

            /* The tuple lookahead also sees the comma in stepped range
             * syntax.  In `(start,step..end)`, parsing the second element
             * naturally consumes `step..end` as a range; fold that range
             * back into the stepped range whose start is `first`. */
            if (second->type == AST_RANGE &&
                second->range.start && second->range.end &&
                !second->range.step &&
                p->current.type == TOK_RPAREN) {
                AST *step_range = second;
                AST *node = ast_new_range(first, step_range->range.start,
                                          step_range->range.end, false);
                step_range->range.start = NULL;
                step_range->range.end = NULL;
                ast_free(step_range);
                int end_col = p->current.column + 1;
                p->current = lexer_next_token(p->lexer);
                ast_free(list);
                node->line = start_line;
                node->column = start_column;
                node->end_column = end_col;
                return node;
            }

            if (p->current.type == TOK_DOTDOT) {
                p->current = lexer_next_token(p->lexer);
                AST *end = NULL;
                if (p->current.type != TOK_RPAREN && p->current.type != TOK_EOF)
                    end = parse_expr(p);
                if (p->current.type != TOK_RPAREN)
                    compiler_error(p->current.line, p->current.column, "Expected ')'");
                int end_col = p->current.column + 1;
                p->current = lexer_next_token(p->lexer);
                ast_free(list);
                AST *node = ast_new_range(first, second, end, false);
                node->line = start_line;
                node->column = start_column;
                node->end_column = end_col;
                return node;
            }

            ast_list_append(list, first);
            ast_list_append(list, ast_new_symbol(","));
            ast_list_append(list, second);

            while (reader_is_tuple_separator(p)) {
                p->current = lexer_next_token(p->lexer);
                if (p->current.type == TOK_RPAREN || p->current.type == TOK_EOF)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected tuple element after ','");
                ast_list_append(list, ast_new_symbol(","));
                ast_list_append(list, reader_parse_tuple_element(p));
            }

            if (p->current.type != TOK_RPAREN)
                compiler_error(p->current.line, p->current.column, "Expected ')'");

            int end_col = p->current.column + 1;
            p->current = lexer_next_token(p->lexer);
            list->line = start_line;
            list->column = start_column;
            list->end_column = end_col;
            return list;
        } else {
            AST *first = parse_expr(p);

            /* parse_expr owns the unwrapped `start..end` form and may already
             * have consumed the closing delimiter.  In a parenthesized range
             * this is the complete expression, not a one-element application
             * list (`((start..end))`). */
            if (first && first->type == AST_RANGE &&
                p->current.type == TOK_RPAREN) {
                int end_col = p->current.column + 1;
                p->current = lexer_next_token(p->lexer);
                ast_free(list);
                first->line = start_line;
                first->column = start_column;
                first->end_column = end_col;
                return first;
            }

            /* step syntax: (1,3..10) — comma between start and step */
            AST *step = NULL;
            /* comma is lexed as a symbol in your lexer */
            if (p->current.type == TOK_SYMBOL &&
                strcmp(p->current.value, ",") == 0) {
                p->current = lexer_next_token(p->lexer);
                step = parse_expr(p);
            }

            if (p->current.type == TOK_DOTDOT) {
                /* RANGE */
                p->current = lexer_next_token(p->lexer);
                AST *end = NULL;
                if (p->current.type != TOK_RPAREN && p->current.type != TOK_EOF)
                    end = parse_expr(p);
                if (p->current.type != TOK_RPAREN)
                    compiler_error(p->current.line, p->current.column, "Expected ')'");
                int end_col = p->current.column + 1;
                p->current = lexer_next_token(p->lexer);
                ast_free(list);
                AST *node = ast_new_range(first, step, end, false);
                node->line = start_line; node->column = start_column;
                node->end_column = end_col;
                return node;
            }

            if (step) {
                ast_list_append(list, first);
                ast_list_append(list, ast_new_symbol(","));
                ast_list_append(list, step);

                while (p->current.type == TOK_SYMBOL &&
                       strcmp(p->current.value, ",") == 0) {
                    p->current = lexer_next_token(p->lexer);
                    if (p->current.type == TOK_RPAREN || p->current.type == TOK_EOF)
                        compiler_error(p->current.line, p->current.column,
                                       "Expected tuple element after ','");
                    ast_list_append(list, ast_new_symbol(","));
                    ast_list_append(list, parse_expr(p));
                }

                if (p->current.type != TOK_RPAREN)
                    compiler_error(p->current.line, p->current.column, "Expected ')'");

                int end_col = p->current.column + 1;
                p->current = lexer_next_token(p->lexer);
                list->line = start_line;
                list->column = start_column;
                list->end_column = end_col;
                return list;
            }

            /* Not a range — proceed as normal list with first already parsed */

            /* ── Automatic infix detection ─────────────────────────────────
             * (a f b) => (f a b)  when:
             *   - next token is a symbol (candidate infix op)
             *   - the token after that is NOT ')' or EOF (so f has a rhs)
             *   - first is NOT a known callable (already a prefix call head)
             *   - the head `first` does NOT expect a function at the next slot
             * Chains left-to-right: (a f b g c) => (g (f a b) c)          */
            bool first_is_infix_operator =
                first->type == AST_SYMBOL &&
                is_infix_operator_symbol(first->symbol);
            bool first_is_known_callable =
                first->type == AST_SYMBOL &&
                reader_is_known_callable_name(first->symbol);
            bool candidate_is_infix_operator =
                p->current.type == TOK_SYMBOL &&
                is_infix_operator_symbol(p->current.value);

            if (!first_is_infix_operator &&
                !first_is_known_callable &&
                p->current.type == TOK_SYMBOL && p->current.value &&
                strcmp(p->current.value, "__index") != 0 &&
                candidate_is_infix_operator) {
                /* peek: is there a rhs after the candidate? */
                /* We need at least one more token that isn't ')' */
                /* Strategy: tentatively check using saved lexer state */
                Lexer saved_lex = *p->lexer;
                Token after      = lexer_next_token(p->lexer);
                *p->lexer        = saved_lex; /* restore — we only peeked */

                bool has_rhs = (after.type != TOK_RPAREN &&
                                after.type != TOK_EOF);
                free(after.value);

                /* Check whether `first`'s head wants a func at slot 0 */
                bool head_wants_func = false;
                if (g_param_kind_is_func) {
                    const char *head_name = NULL;
                    int slot = 0;
                    if (first->type == AST_SYMBOL) {
                        head_name = first->symbol;
                        slot = 0;
                    } else if (first->type == AST_LIST &&
                               first->list.count >= 1 &&
                               first->list.items[0]->type == AST_SYMBOL) {
                        head_name = first->list.items[0]->symbol;
                        slot = (int)first->list.count - 1;
                    }
                    if (head_name)
                        head_wants_func = g_param_kind_is_func(head_name, slot);
                }

                if (has_rhs && !head_wants_func) {
                    Lexer infix_saved_lexer = *p->lexer;
                    Token infix_saved_current = p->current;
                    bool infix_failed = false;

                    /* Infix rewrite with proper operator precedence */
                    int op_cap = 4;
                    int op_count = 0;
                    AST **operands = malloc(sizeof(AST*) * op_cap);
                    char **operators = malloc(sizeof(char*) * op_cap);
                    int *op_lines = malloc(sizeof(int) * op_cap);
                    int *op_cols = malloc(sizeof(int) * op_cap);

                    operands[0] = first;
                    int num_operands = 1;

                    while (p->current.type == TOK_SYMBOL && p->current.value) {
                        bool chain_is_infix_operator =
                            is_infix_operator_symbol(p->current.value);
                        if (!chain_is_infix_operator)
                            break;

                        /* peek again to confirm rhs exists */
                        Lexer sl2   = *p->lexer;
                        Token after2 = lexer_next_token(p->lexer);
                        *p->lexer   = sl2;
                        bool has_rhs2 = (after2.type != TOK_RPAREN &&
                                         after2.type != TOK_EOF);
                        free(after2.value);
                        if (!has_rhs2) break;

                        /* check the current acc head's next slot (for left-most only) */
                        bool wants_func = false;
                        if (g_param_kind_is_func) {
                            const char *hname = NULL;
                            int sl = 0;
                            if (operands[num_operands-1]->type == AST_LIST &&
                                operands[num_operands-1]->list.count >= 1 &&
                                operands[num_operands-1]->list.items[0]->type == AST_SYMBOL) {
                                hname = operands[num_operands-1]->list.items[0]->symbol;
                                sl    = (int)operands[num_operands-1]->list.count - 1;
                            } else if (operands[num_operands-1]->type == AST_SYMBOL) {
                                hname = operands[num_operands-1]->symbol;
                                sl    = 0;
                            }
                            if (hname)
                                wants_func = g_param_kind_is_func(hname, sl);
                        }
                        if (wants_func) break;

                        if (num_operands >= op_cap) {
                            op_cap *= 2;
                            operands = realloc(operands, sizeof(AST*) * op_cap);
                            operators = realloc(operators, sizeof(char*) * op_cap);
                            op_lines = realloc(op_lines, sizeof(int) * op_cap);
                            op_cols = realloc(op_cols, sizeof(int) * op_cap);
                        }

                        op_lines[op_count] = p->current.line;
                        op_cols[op_count]  = p->current.column;
                        operators[op_count++] = my_strdup(p->current.value);
                        p->current = lexer_next_token(p->lexer);

                        operands[num_operands++] = parse_expr(p);

                        if (p->current.type == TOK_RPAREN) break;
                        if (!(p->current.type == TOK_SYMBOL && p->current.value)) {
                            infix_failed = true;
                            break;
                        }
                    }

                    if (infix_failed) {
                        for (int i = 1; i < num_operands; i++)
                            ast_free(operands[i]);
                        for (int i = 0; i < op_count; i++)
                            free(operators[i]);
                        free(operands);
                        free(operators);
                        free(op_lines);
                        free(op_cols);
                        *p->lexer = infix_saved_lexer;
                        p->current = infix_saved_current;
                    } else {
                        /* Reduce operands according to precedence */
                        while (op_count > 0) {
                            int max_prec = -1;
                            int best_idx = -1;
                            for (int i = 0; i < op_count; i++) {
                                int prec = 6;
                                if (strcmp(operators[i], "*") == 0 || strcmp(operators[i], "/") == 0 || strcmp(operators[i], "%") == 0) prec = 5;
                                else if (strcmp(operators[i], "+") == 0 || strcmp(operators[i], "-") == 0) prec = 4;
                                else if (strcmp(operators[i], "=") == 0 || strcmp(operators[i], "!=") == 0 ||
                                         strcmp(operators[i], "<") == 0 || strcmp(operators[i], ">") == 0 ||
                                         strcmp(operators[i], "<=") == 0 || strcmp(operators[i], ">=") == 0) prec = 3;
                                else if (strcmp(operators[i], "$") == 0) prec = 0;
                                else if (strcmp(operators[i], "and") == 0 ||
                                         strcmp(operators[i], "&&") == 0) prec = 2;
                                else if (strcmp(operators[i], "or") == 0) prec = 1;

                                if (prec > max_prec ||
                                    (prec == max_prec &&
                                     strcmp(operators[i], "$") == 0)) {
                                    max_prec = prec;
                                    best_idx = i;
                                }
                            }

                            AST *fn_sym = ast_new_symbol(operators[best_idx]);
                            fn_sym->line   = op_lines[best_idx];
                            fn_sym->column = op_cols[best_idx];

                            AST *call = ast_new_list();
                            call->line   = op_lines[best_idx];
                            call->column = op_cols[best_idx];
                            ast_list_append(call, fn_sym);
                            ast_list_append(call, operands[best_idx]);
                            ast_list_append(call, operands[best_idx + 1]);

                            free(operators[best_idx]);

                            operands[best_idx] = call;
                            for (int i = best_idx + 1; i < num_operands - 1; i++)
                                operands[i] = operands[i + 1];
                            for (int i = best_idx; i < op_count - 1; i++) {
                                operators[i] = operators[i + 1];
                                op_lines[i] = op_lines[i + 1];
                                op_cols[i] = op_cols[i + 1];
                            }
                            num_operands--;
                            op_count--;
                        }

                        AST *acc = operands[0];
                        free(operands);
                        free(operators);
                        free(op_lines);
                        free(op_cols);

                        if (p->current.type != TOK_RPAREN)
                            compiler_error(p->current.line, p->current.column,
                                           "Expected ')' after infix expression");
                        int end_col = p->current.column + 1;
                        p->current  = lexer_next_token(p->lexer);
                        /* list was never appended to — safe to free the empty shell */
                        free(list->list.items);
                        ast_free_shell(list);
                        acc->line       = start_line;
                        acc->column     = start_column;
                        acc->end_column = end_col;
                        return acc;
                    }
                }
            }

            /* A single parenthesized literal is grouping, not a call:
             * (-1.0) must remain a numeric value inside infix expressions. */
            if (g_quote_depth == 0 &&
                p->current.type == TOK_RPAREN &&
                (first->type == AST_NUMBER ||
                 first->type == AST_CHAR ||
                 first->type == AST_KEYWORD)) {
                int end_col = p->current.column + 1;
                p->current = lexer_next_token(p->lexer);
                free(list->list.items);
                ast_free_shell(list);
                first->line = start_line;
                first->column = start_column;
                first->end_column = end_col;
                return first;
            }

            /* Guard: literals cannot appear in function position
             * unless we are inside a quoted form or were rewritten as infix.
             * Ratios are intentionally excluded — (1/4 x) is valid sugar for scaling. */
            if (g_quote_depth == 0 &&
                (first->type == AST_NUMBER  ||
                 first->type == AST_CHAR    ||
                 first->type == AST_KEYWORD)) {
                const char *kind =
                    first->type == AST_NUMBER  ? "number"    :
                    first->type == AST_CHAR    ? "character" : "keyword";
                const char *lit =
                    first->literal_str         ? first->literal_str :
                    first->type == AST_KEYWORD ? first->keyword     : "?";
                compiler_error(first->line, first->column,
                               "'%s' is a %s literal and cannot be called as a function",
                               lit, kind);
            }

            ast_list_append(list, first);
            if (step) {
                compiler_error(p->current.line, p->current.column,
                               "Unexpected ',' in list — did you mean a range (start,step..end)?");
            }
        }

        while (p->current.type != TOK_RPAREN && p->current.type != TOK_EOF) {
            ast_list_append(list, parse_expr(p));
        }
        if (p->current.type != TOK_RPAREN)
            compiler_error(p->current.line, p->current.column, "Expected ')'");
        int end_column = p->current.column + 1;
        p->current = lexer_next_token(p->lexer);

        /* Keyword constructor desugaring: (Ctor :field1 v1 :field2 v2 ...)
         * Reorder keyword arguments into positional order using the layout
         * field registry.  Works for any registered layout type.
         * (Point :y 3 :x 4) -> (Point 4 3)  given layout Point [x] [y]   */
        if (list->list.count >= 3 &&
            list->list.items[0]->type == AST_SYMBOL) {
            const char *ctor_name = list->list.items[0]->symbol;
            /* Check if arg[1] is a keyword — if so, this is keyword-style */
            bool has_keywords = (list->list.items[1]->type == AST_KEYWORD);
            if (has_keywords) {
                /* Count fields for this layout */
                int nfields = 0;
                while (layout_get_field_name(ctor_name, nfields) != NULL)
                    nfields++;
                if (nfields > 0) {
                    /* Build positional array, initialized to NULL */
                    AST **positional = calloc(nfields, sizeof(AST *));
                    /* Walk keyword/value pairs: items[1]=:k items[2]=v ... */
                    size_t i = 1;
                    while (i + 1 < list->list.count) {
                        AST *kw  = list->list.items[i];
                        AST *val = list->list.items[i + 1];
                        if (kw->type != AST_KEYWORD) {
                            compiler_error(kw->line, kw->column,
                                "Expected keyword in keyword constructor call "
                                "'%s' — use (:field value) pairs or positional args, "
                                "not a mix", ctor_name);
                        }
                        /* Find field index */
                        int found = -1;
                        for (int fi = 0; fi < nfields; fi++) {
                            if (strcmp(layout_get_field_name(ctor_name, fi),
                                       kw->keyword) == 0) {
                                found = fi;
                                break;
                            }
                        }
                        if (found < 0) {
                            compiler_error(kw->line, kw->column,
                                "Unknown field ':%s' in keyword constructor "
                                "call for layout '%s'",
                                kw->keyword, ctor_name);
                        }
                        if (positional[found] != NULL) {
                            compiler_error(kw->line, kw->column,
                                "Duplicate field ':%s' in keyword constructor "
                                "call for layout '%s'",
                                kw->keyword, ctor_name);
                        }
                        positional[found] = val;
                        /* free the keyword AST node — no longer needed */
                        ast_free(kw);
                        list->list.items[i]     = NULL;
                        list->list.items[i + 1] = NULL;
                        i += 2;
                    }
                    /* Check all fields were supplied */
                    for (int fi = 0; fi < nfields; fi++) {
                        if (positional[fi] == NULL) {
                            compiler_error(list->line, list->column,
                                "Missing field ':%s' in keyword constructor "
                                "call for layout '%s'",
                                layout_get_field_name(ctor_name, fi), ctor_name);
                        }
                    }
                    /* Rebuild list: head + positional values in order */
                    AST *reordered = ast_new_list();
                    reordered->line       = list->line;
                    reordered->column     = list->column;
                    reordered->end_column = end_column;
                    ast_list_append(reordered, list->list.items[0]);
                    list->list.items[0] = NULL;
                    for (int fi = 0; fi < nfields; fi++)
                        ast_list_append(reordered, positional[fi]);
                    free(positional);
                    /* free the old list shell (items already stolen/freed) */
                    free(list->list.items);
                    ast_free_shell(list);
                    list = reordered;
                }
            }
        }

        if (list->list.count == 1 && list->list.items[0]->type == AST_LIST &&
            list->list.items[0]->list.count > 0 &&
            list->list.items[0]->list.items[0]->type == AST_SYMBOL &&
            list->list.items[0]->list.items[0]->literal_str &&
            (strcmp(list->list.items[0]->list.items[0]->literal_str, "<-") == 0 ||
             strcmp(list->list.items[0]->list.items[0]->literal_str,
                    "<postfix-dot-method>") == 0)) {

            AST *inner = list->list.items[0];
            free(list->list.items);
            ast_free_shell(list);

            inner->line = start_line;
            inner->column = start_column;
            inner->end_column = end_column;
            return inner;
        }

        list->line = start_line; list->column = start_column;
        list->end_column = end_column;
        return list;
    }
}

/* Helper: parse a size suffix (kb/mb/gb/tb) from a token string.
 * Returns byte count, or 0 if not a size literal.
 * elem_type_out receives the optional type token that follows (may be NULL). */
static unsigned long long parse_size_suffix(const char *s) {
    if (!s || s[0] < '0' || s[0] > '9') return 0;
    char *endptr;
    unsigned long long num = strtoull(s, &endptr, 10);
    if (endptr == s || num == 0) return 0;
    if ((endptr[0]=='k'||endptr[0]=='K') && (endptr[1]=='b'||endptr[1]=='B') && endptr[2]=='\0')
        return num * 1024ULL;
    if ((endptr[0]=='m'||endptr[0]=='M') && (endptr[1]=='b'||endptr[1]=='B') && endptr[2]=='\0')
        return num * 1024ULL * 1024;
    if ((endptr[0]=='g'||endptr[0]=='G') && (endptr[1]=='b'||endptr[1]=='B') && endptr[2]=='\0')
        return num * 1024ULL * 1024 * 1024;
    if ((endptr[0]=='t'||endptr[0]=='T') && (endptr[1]=='b'||endptr[1]=='B') && endptr[2]=='\0')
        return num * 1024ULL * 1024 * 1024 * 1024;
    return 0;
}

static unsigned long long elem_type_size(const char *t) {
    if (!t) return 1;
    if (strcmp(t,"I8")==0||strcmp(t,"U8")==0)   return 1;
    if (strcmp(t,"I16")==0||strcmp(t,"U16")==0)  return 2;
    if (strcmp(t,"I32")==0||strcmp(t,"U32")==0||strcmp(t,"F32")==0) return 4;
    if (strcmp(t,"I64")==0||strcmp(t,"U64")==0||strcmp(t,"F64")==0||strcmp(t,"Float")==0) return 8;
    if (strcmp(t,"I128")==0||strcmp(t,"U128")==0) return 16;
    return 0;
}

static AST *parse_bracket_list(Parser *p) {
    int start_line = p->current.line;
    int start_column = p->current.column;

    AST *list = ast_new_list();
    p->current = lexer_next_token(p->lexer);

    /* Size-literal sugar: [16kb] -> [16384 U8], [16kb I32] -> [4096 I32]
     * Detected when the first token is a symbol matching NNNkb/mb/gb/tb.  */
    if (p->current.type == TOK_SYMBOL && p->current.value) {
        unsigned long long byte_count = parse_size_suffix(p->current.value);
        if (byte_count > 0) {
            p->current = lexer_next_token(p->lexer); /* consume size token */
            const char *type_name = "U8";
            unsigned long long esz = 1;
            if (p->current.type == TOK_SYMBOL && p->current.value &&
                elem_type_size(p->current.value) > 0) {
                esz = elem_type_size(p->current.value);
                type_name = p->current.value;
                p->current = lexer_next_token(p->lexer); /* consume type */
            }
            if (p->current.type != TOK_RBRACKET)
                compiler_error(p->current.line, p->current.column,
                               "Expected ']' after size literal");
            int end_col = p->current.column + 1;
            p->current = lexer_next_token(p->lexer); /* consume ']' */
            if (byte_count % esz != 0)
                compiler_error(start_line, start_column,
                               "buffer size %llu bytes not divisible by element size %llu",
                               byte_count, esz);
            unsigned long long count = byte_count / esz;
            /* Build [count :: Type] list so codegen sees a typed array annotation */
            char count_buf[32];
            snprintf(count_buf, sizeof(count_buf), "%llu", count);
            AST *count_ast = ast_new_number((double)count, count_buf);
            count_ast->has_raw_int = true;
            count_ast->raw_int = count;
            count_ast->line = start_line;
            count_ast->column = start_column;
            AST *result = ast_new_list();
            ast_list_append(result, count_ast);
            ast_list_append(result, ast_new_symbol("::"));
            ast_list_append(result, ast_new_symbol(type_name));
            result->line       = start_line;
            result->column     = start_column;
            result->end_column = end_col;
            free(list->list.items);
            ast_free_shell(list);
            return result;
        }
    }

    /* Range detection: [start..end] or [start,step..end] */
    if (p->current.type != TOK_RBRACKET && p->current.type != TOK_EOF) {
        AST *first = parse_expr(p);

        /* parse_expr also recognizes an unwrapped range.  Inside brackets,
         * preserve the bracket contract instead of constructing a one-element
         * array whose sole element is a lazy range value. */
        if (first && first->type == AST_RANGE &&
            p->current.type == TOK_RBRACKET) {
            first->range.is_array = true;
            first->end_column = p->current.column + 1;
            p->current = lexer_next_token(p->lexer);
            ast_free(list);
            return first;
        }

        AST *step = NULL;
        if (p->current.type == TOK_SYMBOL &&
            strcmp(p->current.value, ",") == 0) {
            p->current = lexer_next_token(p->lexer);
            step = parse_expr(p);

            /* parse_expr recognizes an unwrapped range, so in [start,step..end]
             * it may consume the ``step..end`` tail as AST_RANGE before the
             * bracket parser gets to its own DOTDOT branch.  Recover the two
             * components here and construct the array range below. */
            if (step && step->type == AST_RANGE &&
                step->range.start && step->range.end &&
                p->current.type == TOK_RBRACKET) {
                AST *range_step = step->range.start;
                AST *range_end = step->range.end;
                step->range.start = NULL;
                step->range.end = NULL;
                ast_free_shell(step);
                ast_free(list);
                AST *node = ast_new_range(first, range_step, range_end, true);
                node->line = start_line;
                node->column = start_column;
                node->end_column = p->current.column + 1;
                p->current = lexer_next_token(p->lexer);
                return node;
            }
        }

        if (p->current.type == TOK_DOTDOT) {
            p->current = lexer_next_token(p->lexer);
            AST *end = NULL;
            if (p->current.type != TOK_RBRACKET && p->current.type != TOK_EOF)
                end = parse_expr(p);
            if (!end) {
                ast_free(first);
                ast_free(step);
                ast_free(list);
                READER_ERROR(p->current.line, p->current.column,
                    "Can't do infinite arrays. Are you trying to blow up the stack?");
            }
            if (p->current.type != TOK_RBRACKET)
                compiler_error(p->current.line, p->current.column, "Expected ']'");
            int end_col = p->current.column + 1;
            p->current = lexer_next_token(p->lexer);
            ast_free(list);
            AST *node = ast_new_range(first, step, end, true);
            node->line = start_line;
            node->column = start_column;
            node->end_column = end_col;
            return node;
        }

        /* Not a range — add first (and step if somehow parsed) back to list */
        ast_list_append(list, first);
        if (step) {
            compiler_error(p->current.line, p->current.column,
                           "Unexpected ',' — did you mean a range [start,step..end]?");
        }
    }

    while (p->current.type != TOK_RBRACKET && p->current.type != TOK_EOF) {
        ast_list_append(list, parse_expr(p));
    }
    if (p->current.type != TOK_RBRACKET) {
        compiler_error(p->current.line, p->current.column, "Expected ']'");
    }
    int end_column = p->current.column + 1;
    p->current = lexer_next_token(p->lexer);

    bool has_double_colon = false;
    for (size_t i = 0; i < list->list.count; i++) {
        if (list->list.items[i]->type == AST_SYMBOL &&
            (strcmp(list->list.items[i]->symbol, "::") == 0 ||
             strcmp(list->list.items[i]->symbol, "->") == 0)) {
            has_double_colon = true;
            break;
        }
    }
    if (has_double_colon) {
        list->line = start_line;
        list->column = start_column;
        list->end_column = end_column;
        return list;
    }

    ssize_t pipe_index = -1;
    for (size_t i = 0; i < list->list.count; i++) {
        AST *item = list->list.items[i];
        if (item->type == AST_SYMBOL && item->symbol &&
            strcmp(item->symbol, "|") == 0) {
            pipe_index = (ssize_t)i;
            break;
        }
    }
    if (pipe_index >= 0) {
        if (pipe_index == 0 || (size_t)pipe_index + 1 >= list->list.count) {
            compiler_error(start_line, start_column,
                           "[E-READER-LIST-CONS] list-cons syntax must be [head | tail]");
        }

        AST *result = NULL;
        if ((size_t)pipe_index + 2 == list->list.count) {
            result = list->list.items[pipe_index + 1];
        } else {
            result = ast_new_list();
            for (size_t i = (size_t)pipe_index + 1; i < list->list.count; i++)
                ast_list_append(result, list->list.items[i]);
            result->line = start_line;
            result->column = start_column;
            result->end_column = end_column;
        }
        for (ssize_t i = pipe_index - 1; i >= 0; i--) {
            AST *node = ast_new_list();
            ast_list_append(node, ast_new_symbol("rt_coll_concat"));
            ast_list_append(node, list->list.items[i]);
            ast_list_append(node, result);
            node->line = start_line;
            node->column = start_column;
            node->end_column = end_column;
            result = node;
        }

        ast_free(list->list.items[pipe_index]);
        free(list->list.items);
        ast_free_shell(list);
        result->line = start_line;
        result->column = start_column;
        result->end_column = end_column;
        return result;
    }

    AST *array = ast_new_array();
    for (size_t i = 0; i < list->list.count; i++)
        ast_array_append(array, list->list.items[i]);
    free(list->list.items);
    ast_free_shell(list);
    array->line = start_line;
    array->column = start_column;
    array->end_column = end_column;
    return array;
}

static bool is_elem_of(const char *s) {
    if (!s) return false;
    unsigned char u0 = (unsigned char)s[0];
    unsigned char u1 = (unsigned char)s[1];
    unsigned char u2 = (unsigned char)s[2];
    return (u0 == 0xE2 && u1 == 0x88 && u2 == 0x88);
}

/* Parse the predicate tail of a brace comprehension.  parse_expr deliberately
 * parses one prefix expression, so brace syntax owns the surrounding infix
 * chain and stops at its closing delimiter. */
static AST *parse_brace_predicate(Parser *p) {
    AST *predicate = parse_expr(p);
    while (p->current.type == TOK_SYMBOL && p->current.value &&
           strcmp(p->current.value, "|") != 0) {
        char *operator_name = my_strdup(p->current.value);
        p->current = lexer_next_token(p->lexer);
        if (p->current.type == TOK_RBRACE || p->current.type == TOK_EOF)
            compiler_error(p->current.line, p->current.column,
                           "Expected expression after '%s' in comprehension",
                           operator_name);
        AST *rhs = parse_expr(p);
        AST *application = ast_new_list();
        ast_list_append(application, ast_new_symbol(operator_name));
        ast_list_append(application, predicate);
        ast_list_append(application, rhs);
        free(operator_name);
        predicate = application;
    }
    return predicate;
}

/* Parse { x ∈ T | pred } as a refinement expression (anonymous).
 * Called from parse_set when we detect the set-builder pattern.
 * Returns an AST_REFINEMENT with name=NULL (anonymous). */
static AST *parse_refinement_expr(Parser *p, int start_line, int start_col) {
    /* var already confirmed to be current token */
    if (!p->current.value)
        compiler_error(p->current.line, p->current.column,
                       "Expected variable name in refinement { x ∈ T | pred }");
    char *var = my_strdup(p->current.value);
    p->current = lexer_next_token(p->lexer); // consume var

    /* consume ∈ or 'in' */
    if (!p->current.value)
        compiler_error(p->current.line, p->current.column,
                       "Expected '∈' after variable name");
    p->current = lexer_next_token(p->lexer); // consume ∈

    char *base = NULL;
    if (p->current.type == TOK_SYMBOL && p->current.value) {
        base = my_strdup(p->current.value);
        p->current = lexer_next_token(p->lexer); // consume base type
    } else if (p->current.type == TOK_LBRACKET) {
        /* Collection bases are types too: { xs ∈ [Char] | p xs }.
         * Preserve the type spelling for type_from_name rather than treating
         * the brackets as a value-level collection literal. */
        p->current = lexer_next_token(p->lexer); // consume '['
        if (p->current.type != TOK_SYMBOL || !p->current.value)
            compiler_error(p->current.line, p->current.column,
                           "Expected element type in refinement collection base");
        size_t n = strlen(p->current.value);
        base = malloc(n + 3);
        snprintf(base, n + 3, "[%s]", p->current.value);
        p->current = lexer_next_token(p->lexer); // consume element type
        if (p->current.type != TOK_RBRACKET)
            compiler_error(p->current.line, p->current.column,
                           "Expected ']' after refinement collection base");
        p->current = lexer_next_token(p->lexer); // consume ']'
    } else {
        compiler_error(p->current.line, p->current.column,
                       "Expected base type after '∈'");
    }

    if (!(p->current.type == TOK_SYMBOL &&
          p->current.value &&
          strcmp(p->current.value, "|") == 0))
        compiler_error(p->current.line, p->current.column,
                       "Expected '|' after base type");
    p->current = lexer_next_token(p->lexer); // consume '|'

    /* Predicate: everything until '}' parsed as one expression.
     * Support both s-expr (>= x 0) and infix x >= 0 by checking:
     * if next token is '(' parse normally, otherwise wrap tokens
     * until '}' into an infix expression using existing backtick logic */
    AST *pred = NULL;
    if (p->current.type == TOK_LPAREN ||
        p->current.type == TOK_LBRACE) {
        pred = parse_expr(p);
    } else {
        /* Collect tokens until '}' and build (op lhs rhs) */
        /* lhs */
        AST *lhs = parse_expr(p);
        if (p->current.type != TOK_RBRACE) {
            /* op */
            if (p->current.type != TOK_SYMBOL)
                compiler_error(p->current.line, p->current.column,
                               "Expected operator in refinement predicate");
            char *op = my_strdup(p->current.value);
            p->current = lexer_next_token(p->lexer);
            /* rhs — collect remaining until '}' into a begin if multiple */
            AST *rhs = parse_expr(p);
            /* handle chained: x >= 0 and x < 100 etc. */
            pred = ast_new_list();
            ast_list_append(pred, ast_new_symbol(op));
            ast_list_append(pred, lhs);
            ast_list_append(pred, rhs);
            free(op);
            /* chain: either arithmetic continuation (x % 2 = 0 → (= (% x 2) 0))
             * or logical connector (x > 0 and x < 10 → (and (> x 0) (< x 10))) */
            while (p->current.type != TOK_RBRACE &&
                   p->current.type != TOK_EOF &&
                   p->current.type == TOK_SYMBOL) {
                const char *sv = p->current.value;
                unsigned char c0 = (unsigned char)sv[0];
                unsigned char c1 = (unsigned char)sv[1];
                unsigned char c2 = (unsigned char)sv[2];

                /* logical connector: and ∧ or ∨ */
                const char *conn = NULL;
                if (strcmp(sv, "and") == 0 || (c0==0xE2 && c1==0x88 && c2==0xA7))
                    conn = "and";
                else if (strcmp(sv, "or") == 0 || (c0==0xE2 && c1==0x88 && c2==0xA8))
                    conn = "or";

                if (conn) {
                    p->current = lexer_next_token(p->lexer); // consume connector
                    /* parse next comparison: lhs op rhs */
                    AST *lhs2 = parse_expr(p);
                    if (p->current.type == TOK_RBRACE ||
                        p->current.type == TOK_EOF) {
                        /* bare predicate call like (prime? x) */
                        AST *node = ast_new_list();
                        ast_list_append(node, ast_new_symbol(conn));
                        ast_list_append(node, pred);
                        ast_list_append(node, lhs2);
                        pred = node;
                        break;
                    }
                    /* op rhs */
                    char *op2 = my_strdup(p->current.value);
                    p->current = lexer_next_token(p->lexer);
                    AST *rhs2 = parse_expr(p);
                    AST *cmp2 = ast_new_list();
                    ast_list_append(cmp2, ast_new_symbol(op2));
                    ast_list_append(cmp2, lhs2);
                    ast_list_append(cmp2, rhs2);
                    free(op2);
                    /* handle further chaining on rhs2: x % 2 = 0 */
                    while (p->current.type == TOK_SYMBOL &&
                           p->current.type != TOK_RBRACE) {
                        const char *sv2 = p->current.value;
                        unsigned char d0 = (unsigned char)sv2[0];
                        unsigned char d1 = (unsigned char)sv2[1];
                        unsigned char d2 = (unsigned char)sv2[2];
                        if (strcmp(sv2,"and")==0 || strcmp(sv2,"or")==0 ||
                            (d0==0xE2 && d1==0x88 && (d2==0xA7||d2==0xA8)))
                            break; /* logical connector — outer loop handles it */
                        char *op3 = my_strdup(sv2);
                        p->current = lexer_next_token(p->lexer);
                        AST *rhs3 = parse_expr(p);
                        AST *cmp3 = ast_new_list();
                        ast_list_append(cmp3, ast_new_symbol(op3));
                        ast_list_append(cmp3, cmp2);
                        ast_list_append(cmp3, rhs3);
                        free(op3);
                        cmp2 = cmp3;
                    }
                    AST *node = ast_new_list();
                    ast_list_append(node, ast_new_symbol(conn));
                    ast_list_append(node, pred);
                    ast_list_append(node, cmp2);
                    pred = node;
                } else {
                    /* arithmetic continuation: (pred) op rhs
                     * e.g. after (% x 2) we see = 0 → (= (% x 2) 0) */
                    char *op2 = my_strdup(sv);
                    p->current = lexer_next_token(p->lexer);
                    AST *rhs2 = parse_expr(p);
                    AST *node = ast_new_list();
                    ast_list_append(node, ast_new_symbol(op2));
                    ast_list_append(node, pred);
                    ast_list_append(node, rhs2);
                    free(op2);
                    pred = node;
                }
            }
        } else {
            pred = lhs; /* single predicate call like (prime? x) */
        }
    }

    if (p->current.type != TOK_RBRACE)
        compiler_error(p->current.line, p->current.column,
                       "Expected '}' to close refinement, got '%s'",
                       p->current.value ? p->current.value : "?");
    p->current = lexer_next_token(p->lexer); // consume '}'

    AST *node = ast_new_refinement(NULL, var, base, pred, NULL, NULL);
    free(var); free(base);
    node->line   = start_line;
    node->column = start_col;
    return node;
}

static AST *parse_set(Parser *p) {
    int start_line = p->current.line;
    int start_col  = p->current.column;
    p->current = lexer_next_token(p->lexer); /* consume '{' */

    const char *term_empty = NULL;
    const char *term_elements = NULL;
    const char *term_filter = NULL;
    bool declared_terms = reader_term_syntax_lookup(
        "{", "}", &term_empty, &term_elements, &term_filter);

    /* Detect set-builder / refinement: { x ∈ T | pred } */
    if (p->current.type == TOK_SYMBOL && p->current.value) {
        /* peek ahead — if next token is ∈ or 'in', it's a refinement */
        Lexer saved_lex = *p->lexer;
        Token peek2 = lexer_next_token(p->lexer);
        bool has_membership = peek2.type == TOK_COLON ||
                              (peek2.value && is_elem_of(peek2.value));
        bool unicode_membership = peek2.value && is_elem_of(peek2.value);
        free(peek2.value);
        *p->lexer = saved_lex; /* restore lexer position */
        /* `x : T` is shared by explicit judgment contexts and set builders.
         * Commit to a builder only when this same brace contains a top-level
         * predicate separator.  Nested domain braces do not count. */
        bool has_top_level_pipe = false;
        if (has_membership) {
            Lexer scan = saved_lex;
            int paren_depth = 0;
            int bracket_depth = 0;
            int brace_depth = 0;
            for (;;) {
                Token look = lexer_next_token(&scan);
                if (look.type == TOK_EOF) {
                    free(look.value);
                    break;
                }
                if (look.type == TOK_LPAREN) paren_depth++;
                else if (look.type == TOK_RPAREN && paren_depth > 0) paren_depth--;
                else if (look.type == TOK_LBRACKET) bracket_depth++;
                else if (look.type == TOK_RBRACKET && bracket_depth > 0) bracket_depth--;
                else if (look.type == TOK_LBRACE) brace_depth++;
                else if (look.type == TOK_RBRACE) {
                    if (brace_depth == 0 && paren_depth == 0 && bracket_depth == 0) {
                        free(look.value);
                        break;
                    }
                    if (brace_depth > 0) brace_depth--;
                } else if (paren_depth == 0 && bracket_depth == 0 &&
                           brace_depth == 0 &&
                           (look.type == TOK_PIPE ||
                            (look.type == TOK_SYMBOL && look.value &&
                             strcmp(look.value, "|") == 0))) {
                    has_top_level_pipe = true;
                    free(look.value);
                    break;
                }
                free(look.value);
            }
        }
        /* A Unicode ∈ builder is unambiguously refinement syntax even when
         * its predicate separator is missing; route it through the dedicated
         * parser so the user receives the expected `|` diagnostic instead of
         * the finite-set singleton error.  Colon entries remain ambiguous
         * context-set syntax until a top-level pipe is present. */
        bool is_ref = has_membership && (has_top_level_pipe || unicode_membership);
        /* p->current is unchanged — still the var token */
        if (is_ref && declared_terms) {
            Lexer after_membership = saved_lex;
            Token membership = lexer_next_token(&after_membership);
            Token domain = lexer_next_token(&after_membership);
            bool bounded = domain.type == TOK_LBRACE;
            free(membership.value);
            free(domain.value);
            if (bounded) {
                char *binder = my_strdup(p->current.value);
                p->current = lexer_next_token(p->lexer); /* binder */
                p->current = lexer_next_token(p->lexer); /* membership */
                AST *domain_expr = parse_expr(p);
                if (!(p->current.type == TOK_SYMBOL && p->current.value &&
                      strcmp(p->current.value, "|") == 0))
                    compiler_error(p->current.line, p->current.column,
                                   "Expected '|' after comprehension domain");
                p->current = lexer_next_token(p->lexer);
                AST *predicate = parse_brace_predicate(p);
                if (p->current.type != TOK_RBRACE)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected '}' to close comprehension");
                p->current = lexer_next_token(p->lexer);

                ASTParam *params = calloc(1, sizeof(*params));
                params[0].name = binder;
                AST **bodies = malloc(sizeof(*bodies));
                bodies[0] = predicate;
                AST *lambda = ast_new_lambda(params, 1, NULL, NULL, NULL,
                                             false, predicate, bodies, 1);
                AST *call = ast_new_list();
                ast_list_append(call, ast_new_symbol(term_filter));
                ast_list_append(call, lambda);
                ast_list_append(call, domain_expr);
                call->line = start_line;
                call->column = start_col;
                return call;
            }
        }
        if (is_ref)
            return parse_refinement_expr(p, start_line, start_col);
    }

    AST *node = ast_new_set();
    while (p->current.type != TOK_RBRACE &&
           p->current.type != TOK_EOF) {
        /* Commas are optional layout punctuation in sets.  They do not become
         * members, so {a,b}, {a, b}, and {a b} have the same AST. */
        if (p->current.type == TOK_SYMBOL && p->current.value &&
            strcmp(p->current.value, ",") == 0) {
            p->current = lexer_next_token(p->lexer);
            continue;
        }

        AST *elem = parse_expr(p);

        /* Preserve the historical context-entry spelling `x:` in explicit
         * judgment contexts while allowing the lexer to recognize adjacent
         * colons as delimiters elsewhere. */
        if (p->current.type == TOK_COLON && elem &&
            elem->type == AST_SYMBOL && elem->symbol) {
            size_t len = strlen(elem->symbol);
            char *joined = malloc(len + 2);
            memcpy(joined, elem->symbol, len);
            joined[len] = ':';
            joined[len + 1] = '\0';
            free(elem->symbol);
            elem->symbol = joined;
            p->current = lexer_next_token(p->lexer);
        }

        /* A top-level arrow makes the brace literal a relation.  AST_MAP is
         * used only as a temporary pair collector; below it is lowered to the
         * Core-owned relation-from-list constructor before inference. */
        if (p->current.type == TOK_ARROW) {
            free(node->set.elements);
            node->type = AST_MAP;
            node->map.capacity = 4;
            node->map.count = 0;
            node->map.keys = malloc(sizeof(AST*) * node->map.capacity);
            node->map.vals = malloc(sizeof(AST*) * node->map.capacity);

            while (true) {
                p->current = lexer_next_token(p->lexer); /* consume '->' */
                if (p->current.type == TOK_RBRACE ||
                    p->current.type == TOK_EOF)
                    compiler_error(p->current.line, p->current.column,
                                   "map entry requires a value after '->'");
                AST *value = parse_expr(p);
                if (node->map.count >= node->map.capacity) {
                    node->map.capacity *= 2;
                    node->map.keys = realloc(node->map.keys,
                                             sizeof(AST*) * node->map.capacity);
                    node->map.vals = realloc(node->map.vals,
                                             sizeof(AST*) * node->map.capacity);
                }
                node->map.keys[node->map.count] = elem;
                node->map.vals[node->map.count] = value;
                node->map.count++;

                while (p->current.type == TOK_SYMBOL && p->current.value &&
                       strcmp(p->current.value, ",") == 0)
                    p->current = lexer_next_token(p->lexer);
                if (p->current.type == TOK_RBRACE ||
                    p->current.type == TOK_EOF)
                    break;
                elem = parse_expr(p);
                if (p->current.type != TOK_ARROW)
                    compiler_error(p->current.line, p->current.column,
                                   "expected '->' between map key and value");
            }
            break;
        }
        if (node->set.element_count >= node->set.element_capacity) {
            node->set.element_capacity *= 2;
            node->set.elements = realloc(node->set.elements,
                sizeof(AST*) * node->set.element_capacity);
        }
        node->set.elements[node->set.element_count++] = elem;
    }
    if (p->current.type != TOK_RBRACE)
        compiler_error(p->current.line, p->current.column,
                       "Expected '}' to close set literal");
    int end_col = p->current.column + 1;
    p->current = lexer_next_token(p->lexer);

    node->line       = start_line;
    node->column     = start_col;
    node->end_column = end_col;

    if (node->type == AST_MAP) {
        /* Arrow braces are syntax for the ordinary Core Relation ADT, never
         * the runtime Map representation used by #{}.  Lower before both
         * dependent and HM inference so compilation, headers, and the REPL
         * all observe exactly the same value and type. */
        AST *edges = ast_new_list();
        ast_list_append(edges, ast_new_symbol("list"));
        for (size_t i = 0; i < node->map.count; i++) {
            AST *edge = ast_new_list();
            ast_list_append(edge, ast_new_symbol("relation-edge"));
            ast_list_append(edge, node->map.keys[i]);
            ast_list_append(edge, node->map.vals[i]);
            ast_list_append(edges, edge);
        }
        free(node->map.keys);
        free(node->map.vals);
        node->map.keys = NULL;
        node->map.vals = NULL;
        node->map.count = 0;
        node->map.capacity = 0;
        ast_free_shell(node);

        AST *relation = ast_new_list();
        ast_list_append(relation, ast_new_symbol("relation-from-list"));
        ast_list_append(relation, edges);
        relation->line = start_line;
        relation->column = start_col;
        relation->end_column = end_col;
        return relation;
    }

    if (declared_terms) {
        if (node->set.element_count == 0) {
            ast_free(node);
            AST *empty = ast_new_symbol(term_empty);
            empty->line = start_line;
            empty->column = start_col;
            empty->end_column = end_col;
            return empty;
        }
        AST *presentation = ast_new_array();
        for (size_t i = 0; i < node->set.element_count; i++)
            ast_array_append(presentation, node->set.elements[i]);
        free(node->set.elements);
        ast_free_shell(node);
        AST *call = ast_new_list();
        ast_list_append(call, ast_new_symbol(term_elements));
        ast_list_append(call, presentation);
        call->line = start_line;
        call->column = start_col;
        call->end_column = end_col;
        return call;
    }
    return node;
}

static AST *parse_map(Parser *p) {
    int start_line = p->current.line;
    int start_col  = p->current.column;
    p->current = lexer_next_token(p->lexer); /* consume '{' (after '#') */

    AST *node = ast_new_map();
    while (p->current.type != TOK_RBRACE &&
           p->current.type != TOK_EOF) {
        AST *key = parse_expr(p);
        if (p->current.type == TOK_RBRACE || p->current.type == TOK_EOF) {
            compiler_error(p->current.line, p->current.column,
                           "map literal requires an even number of forms — "
                           "key '%s' has no value", "?");
        }
        AST *val = parse_expr(p);

        if (node->map.count >= node->map.capacity) {
            node->map.capacity *= 2;
            node->map.keys = realloc(node->map.keys,
                                     sizeof(AST*) * node->map.capacity);
            node->map.vals = realloc(node->map.vals,
                                     sizeof(AST*) * node->map.capacity);
        }
        node->map.keys[node->map.count] = key;
        node->map.vals[node->map.count] = val;
        node->map.count++;
    }
    if (p->current.type != TOK_RBRACE)
        compiler_error(p->current.line, p->current.column,
                       "Expected '}' to close map literal");
    int end_col = p->current.column + 1;
    p->current = lexer_next_token(p->lexer);

    node->line       = start_line;
    node->column     = start_col;
    node->end_column = end_col;
    return node;
}

static AST *parse_expr_base(Parser *p) {
    Token tok = p->current;

    switch (tok.type) {
    case TOK_NUMBER: {
        int end_col = tok.column + (tok.value ? strlen(tok.value) : 1);
        p->current = lexer_next_token(p->lexer);

        // Implicit multiplication sugar: 3x -> (* 3 x)
        // Only when the symbol is immediately adjacent (no space) and is a plain identifier
        if (p->current.type == TOK_SYMBOL &&
            p->current.value &&
            p->current.column == end_col &&
            p->current.line == tok.line) {
            const char *sv = p->current.value;
            char fc = sv[0];
            // Only trigger for plain identifiers (alpha or underscore start), not operators
            if ((fc >= 'a' && fc <= 'z') || (fc >= 'A' && fc <= 'Z') || fc == '_' ||
                (unsigned char)fc > 127) {
                // Parse the adjacent expression as the RHS
                // We do NOT call parse_expr here to avoid consuming too much;
                // we just take the single symbol token as the variable.
                AST *num_ast = ast_new_number(0.0, tok.value);
                if (tok.value) {
                    if (tok.value[0] == '0' && (tok.value[1] == 'x' || tok.value[1] == 'X')) {
                        num_ast->raw_int = strtoull(tok.value, NULL, 16);
                        num_ast->has_raw_int = true;
                        num_ast->number = (double)(uint64_t)num_ast->raw_int;
                    } else if (tok.value[0] == '0' && (tok.value[1] == 'b' || tok.value[1] == 'B')) {
                        num_ast->raw_int = strtoull(tok.value + 2, NULL, 2);
                        num_ast->has_raw_int = true;
                        num_ast->number = (double)(uint64_t)num_ast->raw_int;
                    } else if (tok.value[0] == '0' && (tok.value[1] == 'o' || tok.value[1] == 'O')) {
                        num_ast->raw_int = strtoull(tok.value + 2, NULL, 8);
                        num_ast->has_raw_int = true;
                        num_ast->number = (double)(uint64_t)num_ast->raw_int;
                    } else {
                        if (!strpbrk(tok.value, ".eE")) {
                            num_ast->raw_int = (uint64_t)strtoll(tok.value, NULL, 10);
                            num_ast->has_raw_int = true;
                            num_ast->number = (double)(int64_t)num_ast->raw_int;
                        } else {
                            num_ast->number = atof(tok.value);
                        }
                    }
                }
                num_ast->line = tok.line;
                num_ast->column = tok.column;
                num_ast->end_column = end_col;

                AST *var_ast = ast_new_symbol(p->current.value);
                var_ast->line = p->current.line;
                var_ast->column = p->current.column;
                var_ast->end_column = p->current.column + (int)strlen(p->current.value);
                p->current = lexer_next_token(p->lexer);

                AST *mul = ast_new_list();
                ast_list_append(mul, ast_new_symbol("*"));
                ast_list_append(mul, num_ast);
                ast_list_append(mul, var_ast);
                mul->line = tok.line;
                mul->column = tok.column;
                mul->end_column = var_ast->end_column;
                return mul;
            }
        }

        // Check if it's a ratio (contains '/')
        if (tok.value && strchr(tok.value, '/')) {
            char *slash = strchr(tok.value, '/');
            *slash = '\0'; // temporarily split
            long long num = atoll(tok.value);
            long long denom = atoll(slash + 1);
            *slash = '/'; // restore

            AST *ast = ast_new_ratio(num, denom);
            ast->line = tok.line;
            ast->column = tok.column;
            ast->end_column = end_col;
            ast->literal_str = strdup(tok.value);
            return ast;
        }

        // Regular number
        AST *ast = ast_new_number(0.0, tok.value);
        if (tok.value) {
            if (tok.value[0] == '0' && (tok.value[1] == 'x' || tok.value[1] == 'X')) {
                ast->raw_int = strtoull(tok.value, NULL, 16);
                ast->has_raw_int = true;
                ast->number = (double)(uint64_t)ast->raw_int;
            } else if (tok.value[0] == '0' && (tok.value[1] == 'b' || tok.value[1] == 'B')) {
                ast->raw_int = strtoull(tok.value + 2, NULL, 2);
                ast->has_raw_int = true;
                ast->number = (double)(uint64_t)ast->raw_int;
            } else if (tok.value[0] == '0' && (tok.value[1] == 'o' || tok.value[1] == 'O')) {
                ast->raw_int = strtoull(tok.value + 2, NULL, 8);
                ast->has_raw_int = true;
                ast->number = (double)(uint64_t)ast->raw_int;
            } else {
                if (!strpbrk(tok.value, ".eE")) {
                    ast->raw_int = (uint64_t)strtoll(tok.value, NULL, 10);
                    ast->has_raw_int = true;
                    ast->number = (double)(int64_t)ast->raw_int;
                } else {
                    ast->number = atof(tok.value);
                }
            }
        }
        ast->line = tok.line;
        ast->column = tok.column;
        ast->end_column = end_col;
        return ast;

    }
    case TOK_SYMBOL: {
        // ~[ heap array literal: ~[1 2 3] -> AST_ARRAY with is_heap=true
        if (tok.value && strcmp(tok.value, "~") == 0) {
            int heap_line = tok.line;
            int heap_col  = tok.column;
            p->current = lexer_next_token(p->lexer);

            if (p->current.type == TOK_LBRACKET &&
                p->current.column == tok.column + 1 &&
                p->current.line == tok.line) {
                // parse_bracket_list consumes '[' through ']'
                AST *inner = parse_bracket_list(p);
                if (inner->type == AST_ARRAY) {
                    inner->array.is_heap = true;
                } else {
                    // Typed annotation or range inside ~[] — wrap in a heap marker.
                    AST *wrapper = ast_new_list();
                    ast_list_append(wrapper, ast_new_symbol("heap-array"));
                    ast_list_append(wrapper, inner);
                    wrapper->line       = heap_line;
                    wrapper->column     = heap_col;
                    wrapper->end_column = inner->end_column;
                    return wrapper;
                }
                inner->line   = heap_line;
                inner->column = heap_col;
                return inner;
            }

            AST *ast = ast_new_symbol("~");
            ast->line       = tok.line;
            ast->column     = tok.column;
            ast->end_column = tok.column + 1;
            return ast;
        }

        // & is address-of only when the & is immediately adjacent to the next
        // token (no whitespace between them), meaning tok.end_column == next tok.column.
        // We detect this by comparing columns: if & is at col N and next token
        // is also at col N+1, they are adjacent → address-of.
        // If there's a space between them → bitwise AND symbol.
        if (tok.value && strcmp(tok.value, "&") == 0) {
            /* Advance past & first, then check what follows */
            p->current = lexer_next_token(p->lexer);
            int next_col = p->current.column;
            int amp_col  = tok.column;
            bool adjacent = (next_col == amp_col + 1);
            if (adjacent &&
                (p->current.type == TOK_SYMBOL ||
                 p->current.type == TOK_NUMBER ||
                 p->current.type == TOK_STRING ||
                 p->current.type == TOK_PATH ||
                 p->current.type == TOK_CHAR ||
                 p->current.type == TOK_LPAREN)) {
                int addr_line = tok.line, addr_col = tok.column;
                AST *operand = parse_expr(p);
                AST *node = ast_new_address_of(operand);
                node->line       = addr_line;
                node->column     = addr_col;
                node->end_column = operand->end_column;
                return node;
            }
            /* Not adjacent — just a bitwise AND symbol, already advanced */
            AST *ast = ast_new_symbol("&");
            ast->line       = tok.line;
            ast->column     = tok.column;
            ast->end_column = tok.column + 1;
            return ast;
        }

        // Single-unicode prefix function application (e.g. √123 -> (√ 123))
        if (tok.value && (unsigned char)tok.value[0] > 127) {
            p->current = lexer_next_token(p->lexer);
            int next_col = p->current.column;
            int sym_col  = tok.column;
            bool adjacent = (next_col == sym_col + (int)strlen(tok.value));

            if (adjacent &&
                (p->current.type == TOK_SYMBOL ||
                 p->current.type == TOK_NUMBER ||
                 p->current.type == TOK_LPAREN ||
                 p->current.type == TOK_LBRACKET ||
                 p->current.type == TOK_STRING)) {

                int call_line = tok.line, call_col = tok.column;
                AST *operand = parse_expr(p);

                AST *call = ast_new_list();
                ast_list_append(call, ast_new_symbol(tok.value));
                ast_list_append(call, operand);

                call->line       = call_line;
                call->column     = call_col;
                call->end_column = operand->end_column;
                return call;
            }

            AST *ast = ast_new_symbol(tok.value);
            ast->line       = tok.line;
            ast->column     = tok.column;
            ast->end_column = tok.column + (int)strlen(tok.value);
            return ast;
        }

        int end_col = tok.column + (tok.value ? strlen(tok.value) : 1);
        p->current = lexer_next_token(p->lexer);
        AST *ast = ast_new_symbol(tok.value);
        ast->line       = tok.line;
        ast->column     = tok.column;
        ast->end_column = end_col;
        return ast;
    }
    case TOK_STRING: {
        int end_col = tok.column + (tok.value ? strlen(tok.value) : 1) + 2;
        p->current = lexer_next_token(p->lexer);
        if (p->current.type == TOK_STRING &&
            p->current.line == tok.line &&
            p->current.column == end_col) {
            compiler_error_range(
                p->current.line,
                p->current.column,
                p->current.column + 1,
                "adjacent string literals are not supported\n"
                "  - Hint: write one string literal, for example \"helloworld\"; strings may already span multiple lines inside one pair of quotes");
        }
        AST *ast = ast_new_string(tok.value);
        ast->line = tok.line;
        ast->column = tok.column;
        ast->end_column = end_col;
        return ast;
    }
    case TOK_PATH: {
        int end_col = tok.column + (tok.value ? (int)strlen(tok.value) : 1);
        p->current = lexer_next_token(p->lexer);
        AST *ast = ast_new_path(tok.value);
        ast->line       = tok.line;
        ast->column     = tok.column;
        ast->end_column = end_col;
        return ast;
    }
    case TOK_CHAR: {
        int end_col = tok.column + 3;
        p->current = lexer_next_token(p->lexer);
        AST *ast = ast_new_char(tok.value[0]);
        ast->line = tok.line;
        ast->column = tok.column;
        ast->end_column = end_col;
        return ast;
    }
    case TOK_LPAREN:
        return parse_list(p);
    case TOK_HASH_LBRACE:
        return parse_map(p);
    case TOK_LBRACKET:
        return parse_bracket_list(p);
    case TOK_LBRACE:
        return parse_set(p);
    case TOK_QUOTE: {
        int quote_line = tok.line;
        int quote_column = tok.column;
        p->current = lexer_next_token(p->lexer);
        g_quote_depth++;
        AST *quoted = parse_expr(p);
        g_quote_depth--;
        AST *list   = ast_new_list();
        ast_list_append(list, ast_new_symbol("quote"));
        ast_list_append(list, quoted);
        list->line = quote_line;
        list->column = quote_column;
        list->end_column = quoted->end_column;
        return list;
    }

    case TOK_QUASI_OPEN: {
        /* ⌜e1 e2 ⌞expr⌟ e3⌝
         * No ⌞⌟ holes  ->  (quote      (e1 e2 e3))
         * Has ⌞⌟ holes ->  (quasiquote (e1 e2 (unquote expr) e3))
         * parse_expr's infix rewriter handles  a + b  ->  (+ a b)  naturally;
         * TOK_UNQUOTE_CLOSE is not a symbol so the infix loop stops at ⌟. */
        int ql = tok.line, qc = tok.column;
        p->current = lexer_next_token(p->lexer); /* consume ⌜ */

        AST *inner = ast_new_list();
        inner->line   = ql;
        inner->column = qc;
        bool has_unquote = false;

        while (p->current.type != TOK_QUASI_CLOSE &&
               p->current.type != TOK_EOF) {
            if (p->current.type == TOK_UNQUOTE_OPEN) {
                /* ⌞expr⌟  ->  (unquote expr) */
                int ul = p->current.line, uc = p->current.column;
                p->current = lexer_next_token(p->lexer); /* consume ⌞ */

                if (p->current.type == TOK_UNQUOTE_CLOSE)
                    compiler_error(p->current.line, p->current.column,
                                   "Empty unquote ⌞⌟ — expected an expression inside");
                if (p->current.type == TOK_LPAREN)
                    compiler_error(p->current.line, p->current.column,
                                   "⌞(...)⌟ is invalid — do not wrap the expression in parens inside an unquote; write ⌞expr⌟ not ⌞(expr)⌟");

                /* Collect all tokens until ⌟ into a temporary source string,
                 * wrap in parens, and re-parse so the infix rewriter fires
                 * normally on the whole expression e.g. 2 + 2 -> (+ 2 2).
                 * We cannot call parse_expr once because it returns after the
                 * first atom and leaves  + 2 ⌟  unconsumed.                 */
                AST *uexpr = NULL;
                {
                    SB tmp; sb_init(&tmp);
                    sb_putc(&tmp, '(');
                    /* p->current is already lexed; put its text in first */
                    bool first_dt = true;
                    Token cur = p->current;
                    /* Find start: rewind by re-scanning from last known safe
                     * point is fragile. Instead just re-lex into SB.        */
                    /* Simpler: lex tokens from p->current forward into SB,
                     * stopping before TOK_UNQUOTE_CLOSE.                    */
                    {
                        /* cur = p->current (already consumed from lexer) */
                        Token t2 = cur;
                        Lexer l2 = *p->lexer; /* position AFTER cur */
                        while (t2.type != TOK_UNQUOTE_CLOSE &&
                               t2.type != TOK_QUASI_CLOSE   &&
                               t2.type != TOK_EOF) {
                            if (!first_dt) sb_putc(&tmp, ' ');
                            first_dt = false;
                            if (t2.value)
                                sb_puts(&tmp, t2.value);
                            else if (t2.type == TOK_ARROW)
                                sb_puts(&tmp, "->");
                            else if (t2.type == TOK_LPAREN)
                                sb_putc(&tmp, '(');
                            else if (t2.type == TOK_RPAREN)
                                sb_putc(&tmp, ')');
                            else if (t2.type == TOK_LBRACKET)
                                sb_putc(&tmp, '[');
                            else if (t2.type == TOK_RBRACKET)
                                sb_putc(&tmp, ']');
                            free(t2.value);
                            t2 = lexer_next_token(&l2);
                        }
                        /* l2 is positioned just after the ⌟ was lexed.
                         * t2 held TOK_UNQUOTE_CLOSE when the loop broke —
                         * we need p->current = that token, not the next one.
                         * Restore lexer to l2 state and synthesize the close
                         * token so the check below sees TOK_UNQUOTE_CLOSE.  */
                        *p->lexer         = l2;
                        p->current.type   = TOK_UNQUOTE_CLOSE;
                        p->current.value  = NULL;
                        p->current.line   = tok.line;
                        p->current.column = tok.column;
                        /* p->current is now TOK_UNQUOTE_CLOSE */
                    }
                    sb_putc(&tmp, ')');
                    char *expr_src = sb_take(&tmp);

                    /* Parse the wrapped expression */
                    int saved_qd = g_quote_depth;
                    g_quote_depth = 0;
                    Lexer el; lexer_init(&el, expr_src);
                    Parser ep; ep.lexer = &el; ep.current = lexer_next_token(&el);
                    uexpr = parse_expr(&ep);
                    g_quote_depth = saved_qd;
                    free(expr_src);
                }

                if (p->current.type != TOK_UNQUOTE_CLOSE)
                    compiler_error(p->current.line, p->current.column,
                                   "Expected ⌟ to close unquote expression");
                int ue = p->current.column + 3;
                p->current = lexer_next_token(p->lexer); /* consume ⌟ */

                AST *unquote_node = ast_new_list();
                ast_list_append(unquote_node, ast_new_symbol("unquote"));
                ast_list_append(unquote_node, uexpr);
                unquote_node->line       = ul;
                unquote_node->column     = uc;
                unquote_node->end_column = ue;
                ast_list_append(inner, unquote_node);
                has_unquote = true;
            } else {
                g_quote_depth++;
                AST *item = parse_expr(p);

                AST *step = NULL;
                if (p->current.type == TOK_SYMBOL &&
                    p->current.value &&
                    strcmp(p->current.value, ",") == 0) {
                    p->current = lexer_next_token(p->lexer);
                    step = parse_expr(p);
                }

                if (p->current.type == TOK_DOTDOT) {
                    p->current = lexer_next_token(p->lexer);
                    AST *end = NULL;
                    if (p->current.type != TOK_QUASI_CLOSE &&
                        p->current.type != TOK_EOF) {
                        end = parse_expr(p);
                    }
                    item = ast_new_range(item, step, end, false);
                    item->line = ql;
                    item->column = qc;
                } else if (step && step->type == AST_RANGE &&
                           step->range.start && !step->range.step &&
                           !step->range.end &&
                           p->current.type == TOK_QUASI_CLOSE) {
                    /* parse_expr may consume the `..` while reading the
                     * step operand.  Fold that recovered tail back into the
                     * stepped infinite range. */
                    AST *step_value = step->range.start;
                    step->range.start = NULL;
                    ast_free(step);
                    item = ast_new_range(item, step_value, NULL, false);
                } else if (step) {
                    compiler_error(p->current.line, p->current.column,
                                   "Unexpected ',' — did you mean a range start,step..end?");
                }

                ast_list_append(inner, item);
                g_quote_depth--;
            }
        }

        if (p->current.type != TOK_QUASI_CLOSE)
            compiler_error(ql, qc, "Expected ⌝ to close quasiquote");
        int qe = p->current.column + 3;
        p->current = lexer_next_token(p->lexer); /* consume ⌝ */
        inner->end_column = qe;

        AST *quoted_arg = inner;
        if (!has_unquote &&
            inner->list.count == 1 &&
            inner->list.items[0]->type == AST_RANGE) {
            quoted_arg = inner->list.items[0];
        }

        AST *result = ast_new_list();
        ast_list_append(result, ast_new_symbol(has_unquote ? "quasiquote" : "quote"));
        ast_list_append(result, quoted_arg);
        result->line       = ql;
        result->column     = qc;
        result->end_column = qe;
        return result;
    }

    case TOK_UNQUOTE_OPEN:
        compiler_error(tok.line, tok.column,
                       "Unquote bracket used outside of a quasiquote block");
        break;

    case TOK_QUASI_CLOSE:
        compiler_error(tok.line, tok.column,
                       "Unexpected closing corner bracket with no matching open");
        break;

    case TOK_ARROW: {
        int end_col = tok.column + 2;
        p->current = lexer_next_token(p->lexer);
        AST *ast = ast_new_symbol("->");
        ast->line = tok.line;
        ast->column = tok.column;
        ast->end_column = end_col;
        return ast;
    }

    case TOK_LAMBDA_LIT: {
        // tok.value holds space-separated param names ("x" or "x y" etc.)
        int lam_line = tok.line;
        int lam_col  = tok.column;
        p->current   = lexer_next_token(p->lexer);

        // Count param names by splitting on spaces
        char *val_copy = my_strdup(tok.value);
        int param_count = 1;
        for (char *s = val_copy; *s; s++)
            if (*s == ' ') param_count++;
        free(val_copy);

        ASTParam *params = malloc(sizeof(ASTParam) * param_count);
        char *rest = tok.value;
        for (int i = 0; i < param_count; i++) {
            char *space = strchr(rest, ' ');
            if (space) *space = '\0';
            char *annotation = strchr(rest, ':');
            if (annotation) *annotation++ = '\0';
            params[i].name    = my_strdup(rest);
            params[i].type_name = annotation ? my_strdup(annotation) : NULL;
            params[i].is_rest   = false;
            params[i].is_anon   = false;
            if (space) rest = space + 1;
        }

        AST *body = parse_expr(p);

        /* A lambda body extends to the enclosing delimiter.  In particular,
         * `(lambda x. x + 3)` means `lambda x. (+ x 3)`, not
         * `(+ (lambda x. x) 3)`.  The ordinary parenthesized infix rewriter
         * cannot know this because the lambda token has already introduced a
         * binder, so fold the body-local operator chain here. */
        while (p->current.type == TOK_SYMBOL && p->current.value &&
               is_infix_operator_symbol(p->current.value)) {
            Token op = p->current;
            p->current = lexer_next_token(p->lexer);
            AST *rhs = parse_expr(p);
            AST *call = ast_new_list();
            AST *fn = ast_new_symbol(op.value);
            fn->line = op.line;
            fn->column = op.column;
            ast_list_append(call, fn);
            ast_list_append(call, body);
            ast_list_append(call, rhs);
            call->line = body->line;
            call->column = body->column;
            call->end_column = rhs->end_column;
            body = call;
        }

        AST **body_exprs  = malloc(sizeof(AST*));
        body_exprs[0]     = body;

        AST *lam = ast_new_lambda(params, param_count,
                                  NULL, NULL, NULL, false,
                                  body, body_exprs, 1);
        lam->line   = lam_line;
        lam->column = lam_col;
        if (body->type == AST_ARRAY && body->array.element_count == 1 &&
            body->array.elements[0] &&
            body->array.elements[0]->type == AST_JUDGMENT) {
            AST *group = body;
            body = group->array.elements[0];
            free(group->array.elements);
            group->array.elements = NULL;
            group->array.element_count = 0;
            group->array.element_capacity = 0;
            ast_free(group);
            lam->lambda.body = body;
            lam->lambda.body_exprs[0] = body;
        }
        /* `lambda. body : T` judges the whole abstraction.  Since the body
         * parser necessarily sees the colon first, lift that low-precedence
         * judgment across the lambda node here. */
        if (body->type == AST_JUDGMENT && body->judgment.context &&
            body->judgment.context->type == AST_SET &&
            body->judgment.context->set.element_count == 0 &&
            !body->judgment.equal_to) {
            AST *judgment = body;
            AST *inner = judgment->judgment.expression;
            lam->lambda.body = inner;
            lam->lambda.body_exprs[0] = inner;
            judgment->judgment.expression = lam;
            judgment->line = lam_line;
            judgment->column = lam_col;
            return judgment;
        }
        return lam;
    }
    case TOK_KEYWORD: {
        int end_col = tok.column + (tok.value ? strlen(tok.value) : 1) + 1; // +1 for ':'
        p->current = lexer_next_token(p->lexer);
        AST *ast = ast_new_keyword(tok.value);
        ast->line = tok.line;
        ast->column = tok.column;
        ast->end_column = end_col;
        return ast;
    }

    case TOK_DOT: {
        /* A standalone dot is a legal symbolic constructor/function name.
         * Field access remains postfix because those TOK_DOT tokens carry
         * the adjacent field spelling in tok.value. */
        p->current = lexer_next_token(p->lexer);
        AST *ast = ast_new_symbol(".");
        ast->line = tok.line;
        ast->column = tok.column;
        ast->end_column = tok.column + 1;
        return ast;
    }

    default:
        compiler_error(tok.line, tok.column, "unexpected token type: %d", tok.type);
    }
}

static bool token_is_symbol(const Token *token, const char *spelling) {
    return token && token->type == TOK_SYMBOL && token->value &&
           strcmp(token->value, spelling) == 0;
}

/* Parse the expression portion of a surface judgment up to `≡` or `:`.
 * Application is juxtaposition and the usual symbolic operators remain infix.
 * This parser is deliberately delimiter-driven: unlike an ordinary top-level
 * expression, a judgment tells us exactly where its subject ends. */
static MONAD_THREAD_LOCAL bool g_parsing_explicit_judgment_term = false;

static AST *parse_judgment_term(Parser *p) {
    bool previous_judgment_mode = g_parsing_explicit_judgment_term;
    g_parsing_explicit_judgment_term = true;
    AST *term = parse_expr(p);
    if (term && term->type == AST_LIST && term->list.count == 1) {
        AST *inner = term->list.items[0];
        free(term->list.items);
        free(term);
        term = inner;
    }
    while (p->current.type != TOK_EOF && p->current.type != TOK_COLON &&
           p->current.type != TOK_RPAREN &&
           p->current.type != TOK_RBRACKET &&
           p->current.type != TOK_RBRACE &&
           !token_is_symbol(&p->current, "≡") &&
           !token_is_symbol(&p->current, "⊢") &&
           !token_is_symbol(&p->current, ":")) {
        if (p->current.type == TOK_SYMBOL && p->current.value &&
            is_infix_operator_symbol(p->current.value)) {
            Token op = p->current;
            p->current = lexer_next_token(p->lexer);
            AST *rhs = parse_expr(p);
            AST *call = ast_new_list();
            AST *fn = ast_new_symbol(op.value);
            fn->line = op.line;
            fn->column = op.column;
            ast_list_append(call, fn);
            ast_list_append(call, term);
            ast_list_append(call, rhs);
            call->line = term->line;
            call->column = term->column;
            call->end_column = rhs->end_column;
            term = call;
        } else {
            AST *argument = parse_expr(p);
            AST *application = ast_new_list();
            ast_list_append(application, term);
            ast_list_append(application, argument);
            application->line = term->line;
            application->column = term->column;
            application->end_column = argument->end_column;
            term = application;
        }
    }
    g_parsing_explicit_judgment_term = previous_judgment_mode;
    return term;
}

static AST *parse_explicit_judgment(Parser *p, AST *context) {
    int line = context->line;
    int column = context->column;
    p->current = lexer_next_token(p->lexer); /* consume turnstile */
    AST *left = parse_judgment_term(p);
    AST *right = NULL;
    if (token_is_symbol(&p->current, "≡")) {
        p->current = lexer_next_token(p->lexer);
        right = parse_judgment_term(p);
    }
    AST *embedded_claim = NULL;
    /* Wisp may group an infix subject and its judgment colon into one list,
     * e.g. (+ x 5 : Int).  Recover that delimiter without changing ordinary
     * list parsing. */
    AST *claim_source = right ? right : left;
    if (p->current.type != TOK_COLON && claim_source &&
        claim_source->type == AST_LIST && claim_source->list.count >= 3) {
        size_t n = claim_source->list.count;
        AST *separator = claim_source->list.items[n - 2];
        if (separator && separator->type == AST_SYMBOL && separator->symbol &&
            strcmp(separator->symbol, ":") == 0) {
            embedded_claim = claim_source->list.items[n - 1];
            ast_free(separator);
            claim_source->list.count = n - 2;
        }
    }
    /* Inside a preserved Wisp form, `e : T` can arrive as the legacy
     * section encoding [e, (lambda (:) T)].  This colon is still the judgment
     * delimiter, never a function section. */
    if (!embedded_claim && p->current.type != TOK_COLON && claim_source &&
        claim_source->type == AST_LIST && claim_source->list.count > 0) {
        size_t n = claim_source->list.count;
        AST *tail = claim_source->list.items[n - 1];
        if (tail && tail->type == AST_ARRAY && tail->array.element_count == 2) {
            AST *section = tail->array.elements[1];
            if (section && section->type == AST_LAMBDA &&
                section->lambda.param_count == 1 &&
                section->lambda.params[0].name &&
                (strcmp(section->lambda.params[0].name, ":") == 0 ||
                 section->lambda.params[0].name[0] == '\0') &&
                section->lambda.body_count == 1) {
                AST *subject_tail = ast_clone(tail->array.elements[0]);
                embedded_claim = ast_clone(section->lambda.body_exprs[0]);
                ast_free(tail);
                claim_source->list.items[n - 1] = subject_tail;
            }
        }
    }
    /* Wisp's infix/judgment bridge can leave the delimiter as a standalone
     * symbol anywhere in the preserved application list.  Recover the first
     * `: Type` pair before reporting a missing delimiter. */
    if (!embedded_claim && p->current.type != TOK_COLON && claim_source &&
        claim_source->type == AST_LIST) {
        for (size_t i = 1; i + 1 < claim_source->list.count; i++) {
            AST *sep = claim_source->list.items[i];
            if (!sep || sep->type != AST_SYMBOL || !sep->symbol ||
                strcmp(sep->symbol, ":") != 0) continue;
            embedded_claim = claim_source->list.items[i + 1];
            ast_free(sep);
            for (size_t j = i; j + 2 < claim_source->list.count; j++)
                claim_source->list.items[j] = claim_source->list.items[j + 2];
            claim_source->list.count -= 2;
            break;
        }
    }
    /* Wisp's infix bridge preserves `e : T` as a bracketed typed atom when
     * the whole subject is parenthesized: `(+ x [3 : Int])`.  In a judgment
     * that final bracket is the claim delimiter, not an array argument. */
    if (!embedded_claim && p->current.type != TOK_COLON && claim_source &&
        claim_source->type == AST_LIST && claim_source->list.count >= 2) {
        size_t n = claim_source->list.count;
        AST *tail = claim_source->list.items[n - 1];
        if (tail && tail->type == AST_ARRAY && tail->array.element_count == 2) {
            AST *candidate = tail->array.elements[1];
            if (candidate && (candidate->type == AST_SYMBOL ||
                              candidate->type == AST_LIST)) {
                embedded_claim = candidate;
                claim_source->list.items[n - 1] = tail->array.elements[0];
                tail->array.elements[0] = NULL;
                tail->array.elements[1] = NULL;
                ast_free(tail);
                claim_source->list.count = n;
            }
        }
    }
    if (p->current.type != TOK_COLON && !token_is_symbol(&p->current, ":"))
        if (!embedded_claim)
            compiler_error(p->current.line, p->current.column,
                           "Expected ':' in explicit judgment");
    AST *claimed_type = embedded_claim;
    if (!claimed_type) {
        p->current = lexer_next_token(p->lexer);
        claimed_type = parse_expr(p);
    }

    AST *judgment = ast_new_judgment(context, left, right, claimed_type);
    judgment->line = line;
    judgment->column = column;
    judgment->end_column = claimed_type->end_column;
    return judgment;
}

static bool token_is_symbol(const Token *token, const char *spelling);
static AST *parse_explicit_judgment(Parser *p, AST *context);

AST *parse_expr(Parser *p) {
    Token tok = p->current;

    AST *expr_result = parse_expr_base(p);

    /* Judgments are expressions, not merely top-level declarations.  Keeping
     * this in parse_expr lets quotation and the Lisp macro layer receive the
     * complete structured form. */
    if (expr_result && expr_result->type == AST_SET &&
        token_is_symbol(&p->current, "⊢"))
        return parse_explicit_judgment(p, expr_result);

    /* In expression position `e : T` is evidence-producing syntax.  Typed
     * definitions are parsed earlier as declaration heads `[name : T]`, so
     * this cannot reinterpret `name : T = e`. */
    if (expr_result && !g_parsing_explicit_judgment_term &&
        p->current.type == TOK_COLON) {
        p->current = lexer_next_token(p->lexer);
        AST *claimed = parse_expr(p);
        AST *empty_context = ast_new_set();
        AST *judgment = ast_new_judgment(empty_context, expr_result, NULL,
                                         claimed);
        judgment->line = expr_result->line;
        judgment->column = expr_result->column;
        judgment->end_column = claimed ? claimed->end_column
                                       : expr_result->end_column;
        return judgment;
    }

    /* Bare finite range syntax is a complete expression just like its
     * parenthesized form.  The lexer already keeps `..` separate from a
     * decimal point; consume it here before generic postfix processing. */
    if (p->current.type == TOK_DOTDOT) {
        p->current = lexer_next_token(p->lexer);
        AST *end = NULL;
        if (p->current.type != TOK_RBRACE &&
            p->current.type != TOK_RPAREN &&
            p->current.type != TOK_RBRACKET &&
            p->current.type != TOK_QUASI_CLOSE &&
            p->current.type != TOK_UNQUOTE_CLOSE &&
            p->current.type != TOK_EOF)
            end = parse_expr(p);
        AST *range = ast_new_range(expr_result, NULL, end, false);
        range->line = tok.line;
        range->column = tok.column;
        range->end_column = end ? end->end_column : p->current.column;
        expr_result = range;
    }

    /* Postfix superscripts: v²³ -> (^ v 23) */
    if (p->current.type == TOK_SYMBOL && p->current.value && p->current.column == expr_result->end_column) {
        int power = 0;
        bool is_super = false;
        int end_col = expr_result->end_column;

        while (p->current.type == TOK_SYMBOL && p->current.value && p->current.column == end_col) {
            const char *sv = p->current.value;
            size_t sv_len = strlen(sv);
            unsigned char u0 = sv_len > 0 ? (unsigned char)sv[0] : 0;
            unsigned char u1 = sv_len > 1 ? (unsigned char)sv[1] : 0;
            unsigned char u2 = sv_len > 2 ? (unsigned char)sv[2] : 0;
            int d = -1;
            /* Map UTF-8 superscript codepoints to their integer values */
            if (u0 == 0xC2 && u1 == 0xB9) d = 1;
            else if (u0 == 0xC2 && u1 == 0xB2) d = 2;
            else if (u0 == 0xC2 && u1 == 0xB3) d = 3;
            else if (u0 == 0xE2 && u1 == 0x81) {
                if (u2 == 0xB0) d = 0;
                else if (u2 >= 0xB4 && u2 <= 0xB9) d = u2 - 0xB0;
            }
            if (d == -1) break;

            power = power * 10 + d;
            is_super = true;
            end_col += sv_len;
            p->current = lexer_next_token(p->lexer);
        }

        if (is_super) {
            AST *pow_node = ast_new_list();
            ast_list_append(pow_node, ast_new_symbol("^"));
            ast_list_append(pow_node, expr_result);
            ast_list_append(pow_node, ast_new_number((double)power, NULL));

            pow_node->line = expr_result->line;
            pow_node->column = expr_result->column;
            pow_node->end_column = end_col;
            expr_result = pow_node;
        }
    }

/* Postfix index lowers to the collection-as-call AST shape. Source positions
 * retain the proof that this was indexing rather than an ordinary call. */
    /* Only when adjacent (no space): arr[0] yes, arr [0] no            */
    while (p->current.type == TOK_LBRACKET &&
           p->current.column == expr_result->end_column &&
           p->current.line == expr_result->line) {
        int idx_line = p->current.line;
        int idx_col  = p->current.column;
        p->current = lexer_next_token(p->lexer); /* consume '[' */

        AST *index_call = ast_new_list();
        ast_list_append(index_call, expr_result);

        while (p->current.type != TOK_RBRACKET && p->current.type != TOK_EOF)
            ast_list_append(index_call, parse_expr(p));

        if (p->current.type != TOK_RBRACKET)
            compiler_error(p->current.line, p->current.column,
                           "Expected ']' to close index expression");

        int end_col = p->current.column + 1;
        p->current = lexer_next_token(p->lexer); /* consume ']' */

        index_call->line       = idx_line;
        index_call->column     = idx_col;
        index_call->end_column = end_col;
        expr_result = index_call;
    }

///// Function-call sugars

    /* Postfix call: expr(args...) -> (expr args...), only when adjacent (no space) */
    while (p->current.type == TOK_LPAREN &&
           p->current.column == expr_result->end_column &&
           p->current.line == expr_result->line) {
        int call_line = p->current.line;
        int call_col  = p->current.column;
        p->current = lexer_next_token(p->lexer); /* consume '(' */
        AST *call = ast_new_list();
        ast_list_append(call, expr_result);
        while (p->current.type != TOK_RPAREN && p->current.type != TOK_EOF)
            ast_list_append(call, parse_expr(p));
        if (p->current.type != TOK_RPAREN)
            compiler_error(p->current.line, p->current.column,
                           "Expected ')' to close postfix call");
        int end_col = p->current.column + 1;
        p->current = lexer_next_token(p->lexer); /* consume ')' */
        call->line       = call_line;
        call->column     = call_col;
        call->end_column = end_col;
        expr_result = call;
    }

    /* Postfix dot: (expr).field.field2 */
    while (p->current.type == TOK_DOT && p->current.value) {
        const char *field = p->current.value;
        if (!field[0]) break;
        int dot_line = p->current.line;
        int dot_col  = p->current.column;
        p->current = lexer_next_token(p->lexer);
        /* Build a synthetic symbol "____postfix_dot" list:
         * represent as (dot-access expr "field") so codegen can handle it,
         * OR synthesize a combined symbol if expr is already a symbol.     */
        if (expr_result->type == AST_SYMBOL) {
            /* Merge any symbol.field into a fused string for codegen_dot_chain */
            char combined[512];
            snprintf(combined, sizeof(combined), "%s.%s",
                     expr_result->symbol, field);
            AST *merged = ast_new_symbol(combined);
            merged->line       = expr_result->line;
            merged->column     = expr_result->column;
            merged->end_column = dot_col + (int)strlen(field) + 1;
            ast_free(expr_result);
            expr_result = merged;
        } else {
            /* Non-symbol base with postfix dot is method-call sugar:
             *
             *   'a'.upcase
             *
             * lowers to:
             *
             *   (upcase 'a')
             *
             * Field access on symbol bases is still represented as a fused
             * symbol above, e.g. point.x, and continues through the normal
             * dot-chain/layout path. This keeps "dot" out of the runtime
             * function namespace entirely.
             */
            AST *method_call = ast_new_list();
            AST *method_sym = ast_new_symbol(field);
            method_sym->literal_str = my_strdup("<postfix-dot-method>");

            method_sym->line = dot_line;
            method_sym->column = dot_col + 1;
            method_sym->end_column = dot_col + (int)strlen(field) + 1;

            ast_list_append(method_call, method_sym);
            ast_list_append(method_call, expr_result);

            method_call->line = dot_line;
            method_call->column = dot_col;
            method_call->end_column = dot_col + (int)strlen(field) + 1;

            expr_result = method_call;
        }
    }

    /* Assignment sugar: expr <- rhs */
    if (p->current.type == TOK_SYMBOL && p->current.value &&
        strcmp(p->current.value, "<-") == 0) {

        int arrow_line = p->current.line;
        int arrow_col  = p->current.column;
        p->current = lexer_next_token(p->lexer); // consume '<-'

        AST *rhs = parse_expr(p);

        AST *set_node = ast_new_list();
        AST *set_sym = ast_new_symbol("set!");
        set_sym->literal_str = my_strdup("<-");

        ast_list_append(set_node, set_sym);
        ast_list_append(set_node, expr_result);
        ast_list_append(set_node, rhs);

        set_node->line       = arrow_line;
        set_node->column     = arrow_col;
        set_node->end_column = rhs->end_column;

        expr_result = set_node;
    }

    return expr_result;
}

// Helper to skip an expression without parsing it
static void skip_expr(Parser *p) {
    if (p->current.type == TOK_LPAREN) {
        p->current = lexer_next_token(p->lexer);
        int depth = 1;
        while (depth > 0 && p->current.type != TOK_EOF) {
            if (p->current.type == TOK_LPAREN) depth++;
            if (p->current.type == TOK_RPAREN) depth--;
            p->current = lexer_next_token(p->lexer);
        }
    } else if (p->current.type == TOK_LBRACKET) {
        p->current = lexer_next_token(p->lexer);
        int depth = 1;
        while (depth > 0 && p->current.type != TOK_EOF) {
            if (p->current.type == TOK_LBRACKET) depth++;
            if (p->current.type == TOK_RBRACKET) depth--;
            p->current = lexer_next_token(p->lexer);
        }
    } else if (p->current.type == TOK_LBRACE ||
               p->current.type == TOK_HASH_LBRACE) {
        /* Both {} (set) and #{} (map) close with TOK_RBRACE */
        p->current = lexer_next_token(p->lexer);
        int depth = 1;
        while (depth > 0 && p->current.type != TOK_EOF) {
            if (p->current.type == TOK_LBRACE ||
                p->current.type == TOK_HASH_LBRACE) depth++;
            if (p->current.type == TOK_RBRACE)       depth--;
            p->current = lexer_next_token(p->lexer);
        }
    } else {
        p->current = lexer_next_token(p->lexer);
    }
}


// Check if a feature is active
static bool is_feature_active(const char *feature_name) {
    return has_feature(feature_name);
}

// Parse feature blocks - #--- closes ALL nested blocks at current level
static void parse_feature_blocks(Parser *p, AST ***exprs, size_t *count, size_t *capacity, bool parent_enabled) {
    while (p->current.type == TOK_FEATURE_BEGIN) {
        // Read feature name
        p->current = lexer_next_token(p->lexer);

        if (p->current.type != TOK_KEYWORD && p->current.type != TOK_SYMBOL) {
            compiler_error(p->current.line, p->current.column,
                          "Expected feature name after #+");
        }

        const char *feature_name = p->current.value;

        // Feature is only enabled if parent is also enabled (for nesting)
        bool feature_enabled = parent_enabled && is_feature_active(feature_name);

        // Skip the feature name
        p->current = lexer_next_token(p->lexer);

        // Parse content for this feature block
        while (p->current.type != TOK_EOF &&
               p->current.type != TOK_FEATURE_END) {

            // If we hit another #+, it's a sibling block at same level
            if (p->current.type == TOK_FEATURE_BEGIN) {
                break;
            }

            if (feature_enabled) {
                AST *expr = parse_expr(p);

                if (*count >= *capacity) {
                    *capacity = *capacity == 0 ? 4 : *capacity * 2;
                    *exprs = realloc(*exprs, sizeof(AST *) * *capacity);
                }
                (*exprs)[(*count)++] = expr;
            } else {
                skip_expr(p);
            }
        }
    }

    // Must end with #---
    if (p->current.type != TOK_FEATURE_END) {
        compiler_error(p->current.line, p->current.column,
                      "Expected #--- to close feature block");
    }

    // Consume the #---
    p->current = lexer_next_token(p->lexer);
}

ASTList parse_all(const char *source) {
    Lexer lex;
    lexer_init(&lex, source);

    ASTList list = {0};
    list.exprs = NULL;
    list.count = 0;
    size_t capacity = 0;

    Parser p;
    parser_init(&p, &lex);

    while (p.current.type != TOK_EOF) {
        if (p.current.type == TOK_FEATURE_BEGIN) {
            parse_feature_blocks(&p, &list.exprs, &list.count, &capacity, true);
        } else {
            AST *expr = parse_expr(&p);

            if (list.count >= capacity) {
                size_t next_capacity = capacity == 0 ? 4 : capacity * 2;
                AST **grown = realloc(list.exprs,
                                      sizeof(AST *) * next_capacity);
                if (!grown) {
                    free(list.exprs);
                    list.exprs = NULL;
                    READER_ERROR(1, 1, "out of memory while growing parsed expressions");
                }
                list.exprs = grown;
                capacity = next_capacity;
            }
            list.exprs[list.count++] = expr;
        }
        /* Drain any pending defines emitted by layout where blocks */
        while (g_pending_define_count > 0) {
            AST *pending = g_pending_defines[--g_pending_define_count];
            if (list.count >= capacity) {
                size_t next_capacity = capacity == 0 ? 4 : capacity * 2;
                AST **grown = realloc(list.exprs,
                                      sizeof(AST *) * next_capacity);
                if (!grown) {
                    free(list.exprs);
                    list.exprs = NULL;
                    READER_ERROR(1, 1, "out of memory while growing parsed expressions");
                }
                list.exprs = grown;
                capacity = next_capacity;
            }
            list.exprs[list.count++] = pending;
        }
        if (g_pending_define_count == 0 && g_pending_defines) {
            free(g_pending_defines);
            g_pending_defines = NULL;
        }
    }

    return list;
}

/// String builder

void sb_init(SB *b) {
    if (!b) return;
    b->data = malloc(256);
    b->len = 0;
    b->cap = b->data ? 256 : 0;
    b->failed = b->data == NULL;
    if (b->data) b->data[0] = '\0';
}
void sb_free(SB *b)  { free(b->data); }
char *sb_take(SB *b) {
    if (!b || !b->data) return strdup("");
    char *r = b->data;
    b->data = NULL;
    b->len = 0;
    b->cap = 0;
    return r;
}

void sb_putc(SB *b, char c) {
    if (!b || b->failed || !b->data) return;
    if (b->len + 1 >= b->cap) {
        size_t capacity = b->cap * 2;
        char *grown = realloc(b->data, capacity);
        if (!grown) {
            b->failed = true;
            return;
        }
        b->data = grown;
        b->cap = capacity;
    }
    b->data[b->len++] = c;
    b->data[b->len]   = '\0';
}

void sb_puts(SB *b, const char *s) {
    if (!b || !s || b->failed || !b->data) return;
    size_t l = strlen(s);
    while (b->len + l + 1 >= b->cap) {
        size_t capacity = b->cap * 2;
        char *grown = realloc(b->data, capacity);
        if (!grown) {
            b->failed = true;
            return;
        }
        b->data = grown;
        b->cap = capacity;
    }
    memcpy(b->data + b->len, s, l + 1);
    b->len += l;
}



/// AST -> JSON

static void json_escape(SB *b, const char *s) {
    sb_putc(b, '"');
    for (; *s; s++) {
        switch (*s) {
        case '"':  sb_puts(b, "\\\""); break;
        case '\\': sb_puts(b, "\\\\"); break;
        case '\n': sb_puts(b, "\\n");  break;
        case '\r': sb_puts(b, "\\r");  break;
        case '\t': sb_puts(b, "\\t");  break;
        default:
            if ((unsigned char)*s < 0x20) {
                char buf[7];
                snprintf(buf, sizeof(buf), "\\u%04x", (unsigned char)*s);
                sb_puts(b, buf);
            } else {
                sb_putc(b, *s);
            }
            break;
        }
    }
    sb_putc(b, '"');
}

static void json_loc(SB *b, AST *a) {
    char buf[64];
    snprintf(buf, sizeof(buf), "\"line\":%d,\"col\":%d", a->line, a->column);
    sb_puts(b, buf);
}

static void ast_to_json_sb(SB *b, AST *ast);

static void json_pattern(SB *b, ASTPattern *p) {
    sb_puts(b, "{\"kind\":");
    switch (p->kind) {
    case PAT_WILDCARD:     sb_puts(b, "\"wildcard\""); break;
    case PAT_VAR:
        sb_puts(b, "\"var\",\"name\":");
        json_escape(b, p->var_name ? p->var_name : "");
        break;
    case PAT_LITERAL_INT:
        sb_puts(b, "\"literal_int\",\"value\":");
        { char buf[32]; snprintf(buf, sizeof(buf), "%lld", (long long)p->lit_value);
          sb_puts(b, buf); }
        break;
    case PAT_RANGE_INT:
        sb_puts(b, "\"range_int\",\"start\":");
        { char buf[32]; snprintf(buf, sizeof(buf), "%lld", (long long)p->lit_value);
          sb_puts(b, buf); }
        sb_puts(b, ",\"end\":");
        { char buf[32]; snprintf(buf, sizeof(buf), "%lld", (long long)p->range_end);
          sb_puts(b, buf); }
        break;
    case PAT_LITERAL_FLOAT:
        sb_puts(b, "\"literal_float\",\"value\":");
        { char buf[32]; snprintf(buf, sizeof(buf), "%g", p->lit_value);
          sb_puts(b, buf); }
        break;
    case PAT_LIST_EMPTY:
        sb_puts(b, "\"list_empty\"");
        break;
    case PAT_LIST:
        sb_puts(b, "\"list\",\"elements\":[");
        for (int i = 0; i < p->element_count; i++) {
            if (i) sb_putc(b, ',');
            json_pattern(b, &p->elements[i]);
        }
        sb_puts(b, "]");
        if (p->tail) {
            sb_puts(b, ",\"tail\":");
            json_pattern(b, p->tail);
        }
        break;
    case PAT_CONSTRUCTOR:
        sb_puts(b, "\"constructor\",\"name\":");
        json_escape(b, p->var_name ? p->var_name : "");
        if (p->ctor_field_count > 0) {
            sb_puts(b, ",\"fields\":[");
            for (int i = 0; i < p->ctor_field_count; i++) {
                if (i) sb_putc(b, ',');
                json_pattern(b, &p->ctor_fields[i]);
            }
            sb_puts(b, "]");
        }
        break;
    case PAT_LITERAL_STRING:
        sb_puts(b, "\"literal_string\",\"value\":");
        json_escape(b, p->var_name ? p->var_name : "");
        break;
    }
    sb_putc(b, '}');
}

static void ast_to_json_sb(SB *b, AST *ast) {
    if (!ast) { sb_puts(b, "null"); return; }

    sb_puts(b, "{");
    json_loc(b, ast);
    if (ast->syntax_context) {
        sb_puts(b, ",\"syntax_context\":");
        json_escape(b, ast->syntax_context);
    }
    sb_puts(b, ",\"type\":");

    switch (ast->type) {

    case AST_NUMBER:
        sb_puts(b, "\"number\",\"value\":");
        if (ast->literal_str) json_escape(b, ast->literal_str);
        else {
            char buf[64]; snprintf(buf, sizeof(buf), "%g", ast->number);
            sb_puts(b, buf);
        }
        break;

    case AST_SYMBOL:
        sb_puts(b, "\"symbol\",\"name\":");
        json_escape(b, ast->symbol ? ast->symbol : "");
        break;

    case AST_STRING:
        sb_puts(b, "\"string\",\"value\":");
        json_escape(b, ast->string ? ast->string : "");
        break;

    case AST_PATH:
        sb_puts(b, "\"path\",\"value\":");
        json_escape(b, ast->string ? ast->string : "");
        break;

    case AST_CHAR: {
        char buf[3] = {ast->character, 0};
        sb_puts(b, "\"char\",\"value\":");
        json_escape(b, buf);
        break;
    }

    case AST_KEYWORD:
        sb_puts(b, "\"keyword\",\"name\":");
        json_escape(b, ast->keyword ? ast->keyword : "");
        break;

    case AST_RATIO: {
        char buf[64];
        snprintf(buf, sizeof(buf), "\"ratio\",\"numerator\":%lld,\"denominator\":%lld",
                 ast->ratio.numerator, ast->ratio.denominator);
        sb_puts(b, buf);
        break;
    }

    case AST_LIST:
        sb_puts(b, "\"list\",\"items\":[");
        for (size_t i = 0; i < ast->list.count; i++) {
            if (i) sb_putc(b, ',');
            ast_to_json_sb(b, ast->list.items[i]);
        }
        sb_puts(b, "]");
        break;

    case AST_JUDGMENT:
        sb_puts(b, "\"judgment\",\"context\":");
        ast_to_json_sb(b, ast->judgment.context);
        sb_puts(b, ",\"expression\":");
        ast_to_json_sb(b, ast->judgment.expression);
        sb_puts(b, ",\"equal_to\":");
        ast_to_json_sb(b, ast->judgment.equal_to);
        sb_puts(b, ",\"claimed_type\":");
        ast_to_json_sb(b, ast->judgment.claimed_type);
        break;

    case AST_ARRAY:
        sb_puts(b, "\"array\",\"is_heap\":");
        sb_puts(b, ast->array.is_heap ? "true" : "false");
        sb_puts(b, ",\"elements\":[");
        for (size_t i = 0; i < ast->array.element_count; i++) {
            if (i) sb_putc(b, ',');
            ast_to_json_sb(b, ast->array.elements[i]);
        }
        sb_puts(b, "]");
        break;

    case AST_SET:
        sb_puts(b, "\"set\",\"elements\":[");
        for (size_t i = 0; i < ast->set.element_count; i++) {
            if (i) sb_putc(b, ',');
            ast_to_json_sb(b, ast->set.elements[i]);
        }
        sb_puts(b, "]");
        break;

    case AST_TYPE_SET:
        sb_puts(b, "\"type_set\",\"name\":");
        json_escape(b, ast->type_set.name ? ast->type_set.name : "");
        sb_puts(b, ",\"members\":[");
        for (size_t i = 0; i < ast->type_set.member_count; i++) {
            if (i) sb_putc(b, ',');
            ast_to_json_sb(b, ast->type_set.members[i]);
        }
        sb_puts(b, "]");
        break;

    case AST_MAP:
        sb_puts(b, "\"map\",\"entries\":[");
        for (size_t i = 0; i < ast->map.count; i++) {
            if (i) sb_putc(b, ',');
            sb_puts(b, "{\"key\":");
            ast_to_json_sb(b, ast->map.keys[i]);
            sb_puts(b, ",\"val\":");
            ast_to_json_sb(b, ast->map.vals[i]);
            sb_putc(b, '}');
        }
        sb_puts(b, "]");
        break;

    case AST_LAMBDA:
        sb_puts(b, "\"lambda\",\"params\":[");
        for (int i = 0; i < ast->lambda.param_count; i++) {
            if (i) sb_putc(b, ',');
            sb_puts(b, "{\"name\":");
            json_escape(b, ast->lambda.params[i].name ? ast->lambda.params[i].name : "");
            if (ast->lambda.params[i].type_name) {
                sb_puts(b, ",\"type\":");
                json_escape(b, ast->lambda.params[i].type_name);
            }
            if (ast->lambda.params[i].is_rest) sb_puts(b, ",\"rest\":true");
            if (ast->lambda.params[i].is_anon) sb_puts(b, ",\"anon\":true");
            sb_putc(b, '}');
        }
        sb_puts(b, "]");
        if (ast->lambda.return_type) {
            sb_puts(b, ",\"return_type\":");
            json_escape(b, ast->lambda.return_type);
        }
        if (ast->lambda.docstring) {
            sb_puts(b, ",\"docstring\":");
            json_escape(b, ast->lambda.docstring);
        }
        if (ast->lambda.naked) sb_puts(b, ",\"naked\":true");
        sb_puts(b, ",\"body\":[");
        for (int i = 0; i < ast->lambda.body_count; i++) {
            if (i) sb_putc(b, ',');
            ast_to_json_sb(b, ast->lambda.body_exprs[i]);
        }
        sb_puts(b, "]");
        break;

    case AST_RANGE:
        sb_puts(b, "\"range\"");
        sb_puts(b, ",\"is_array\":");
        sb_puts(b, ast->range.is_array ? "true" : "false");
        sb_puts(b, ",\"start\":");
        ast_to_json_sb(b, ast->range.start);
        if (ast->range.step) {
            sb_puts(b, ",\"step\":");
            ast_to_json_sb(b, ast->range.step);
        }
        if (ast->range.end) {
            sb_puts(b, ",\"end\":");
            ast_to_json_sb(b, ast->range.end);
        }
        break;

    case AST_ADDRESS_OF:
        sb_puts(b, "\"address_of\",\"operand\":");
        ast_to_json_sb(b, ast->list.items[0]);
        break;

    case AST_REFINEMENT:
        sb_puts(b, "\"refinement\"");
        if (ast->refinement.name) {
            sb_puts(b, ",\"name\":");
            json_escape(b, ast->refinement.name);
        }
        if (ast->refinement.var) {
            sb_puts(b, ",\"var\":");
            json_escape(b, ast->refinement.var);
        }
        if (ast->refinement.base_type) {
            sb_puts(b, ",\"base_type\":");
            json_escape(b, ast->refinement.base_type);
        }
        if (ast->refinement.predicate) {
            sb_puts(b, ",\"predicate\":");
            ast_to_json_sb(b, ast->refinement.predicate);
        }
        if (ast->refinement.docstring) {
            sb_puts(b, ",\"docstring\":");
            json_escape(b, ast->refinement.docstring);
        }
        break;

    case AST_LAYOUT:
        sb_puts(b, "\"layout\",\"name\":");
        json_escape(b, ast->layout.name ? ast->layout.name : "");
        sb_puts(b, ",\"fields\":[");
        for (int i = 0; i < ast->layout.field_count; i++) {
            if (i) sb_putc(b, ',');
            ASTLayoutField *f = &ast->layout.fields[i];
            sb_puts(b, "{\"name\":");
            json_escape(b, f->name ? f->name : "");
            if (f->is_array) {
                sb_puts(b, ",\"is_array\":true,\"array_elem\":");
                json_escape(b, f->array_elem ? f->array_elem : "");
                char buf[32];
                snprintf(buf, sizeof(buf), ",\"array_size\":%d", f->array_size);
                sb_puts(b, buf);
            } else {
                sb_puts(b, ",\"type\":");
                json_escape(b, f->type_name ? f->type_name : "");
            }
            sb_putc(b, '}');
        }
        sb_puts(b, "]");
        if (ast->layout.packed) sb_puts(b, ",\"packed\":true");
        if (ast->layout.align) {
            char buf[32];
            snprintf(buf, sizeof(buf), ",\"align\":%d", ast->layout.align);
            sb_puts(b, buf);
        }
        break;

    case AST_DATA:
        sb_puts(b, "\"data\",\"name\":");
        json_escape(b, ast->data.name ? ast->data.name : "");
        if (ast->data.kind_signature) {
            sb_puts(b, ",\"kind\":");
            json_escape(b, ast->data.kind_signature);
        }
        sb_puts(b, ",\"constructors\":[");
        for (int i = 0; i < ast->data.constructor_count; i++) {
            if (i) sb_putc(b, ',');
            ASTDataConstructor *ct = &ast->data.constructors[i];
            sb_puts(b, "{\"name\":");
            json_escape(b, ct->name ? ct->name : "");
            if (ct->type_signature) {
                sb_puts(b, ",\"signature\":");
                json_escape(b, ct->type_signature);
            }
            if (ct->result_type) {
                sb_puts(b, ",\"result\":");
                json_escape(b, ct->result_type);
            }
            sb_puts(b, ",\"fields\":[");
            for (int j = 0; j < ct->field_count; j++) {
                if (j) sb_putc(b, ',');
                json_escape(b, ct->field_types[j] ? ct->field_types[j] : "");
            }
            sb_puts(b, "]}");
        }
        sb_puts(b, "]");
        if (ast->data.deriving_count > 0) {
            sb_puts(b, ",\"deriving\":[");
            for (int i = 0; i < ast->data.deriving_count; i++) {
                if (i) sb_putc(b, ',');
                json_escape(b, ast->data.deriving[i] ? ast->data.deriving[i] : "");
            }
            sb_puts(b, "]");
        }
        break;

    case AST_PMATCH:
        sb_puts(b, "\"pmatch\",\"clauses\":[");
        for (int i = 0; i < ast->pmatch.clause_count; i++) {
            if (i) sb_putc(b, ',');
            ASTPMatchClause *cl = &ast->pmatch.clauses[i];
            sb_puts(b, "{\"patterns\":[");
            for (int j = 0; j < cl->pattern_count; j++) {
                if (j) sb_putc(b, ',');
                json_pattern(b, &cl->patterns[j]);
            }
            sb_puts(b, "],\"body\":");
            ast_to_json_sb(b, cl->body);
            sb_putc(b, '}');
        }
        sb_puts(b, "]");
        break;

    case AST_CLASS:
        sb_puts(b, "\"class\",\"name\":");
        json_escape(b, ast->class_decl.name ? ast->class_decl.name : "");
        sb_puts(b, ",\"type_var\":");
        json_escape(b, ast->class_decl.type_var ? ast->class_decl.type_var : "");
        if (ast->class_decl.superclass_count > 0) {
            sb_puts(b, ",\"superclasses\":[");
            for (int i = 0; i < ast->class_decl.superclass_count; i++) {
                if (i) sb_putc(b, ',');
                sb_puts(b, "{\"name\":");
                json_escape(b, ast->class_decl.superclass_names[i] ? ast->class_decl.superclass_names[i] : "");
                sb_puts(b, ",\"type_var\":");
                json_escape(b, ast->class_decl.superclass_type_vars[i] ? ast->class_decl.superclass_type_vars[i] : "");
                sb_putc(b, '}');
            }
            sb_puts(b, "]");
        }
        if (ast->class_decl.assoc_count > 0) {
            sb_puts(b, ",\"assoc_types\":[");
            for (int i = 0; i < ast->class_decl.assoc_count; i++) {
                if (i) sb_putc(b, ',');
                json_escape(b, ast->class_decl.assoc_types[i]);
            }
            sb_puts(b, "]");
        }
        sb_puts(b, ",\"methods\":[");
        for (int i = 0; i < ast->class_decl.method_count; i++) {
            if (i) sb_putc(b, ',');
            sb_puts(b, "{\"name\":");
            json_escape(b, ast->class_decl.method_names[i] ? ast->class_decl.method_names[i] : "");
            sb_puts(b, ",\"type\":");
            json_escape(b, ast->class_decl.method_types[i] ? ast->class_decl.method_types[i] : "");
            sb_putc(b, '}');
        }
        sb_puts(b, "]");
        if (ast->class_decl.default_count > 0) {
            sb_puts(b, ",\"defaults\":[");
            for (int i = 0; i < ast->class_decl.default_count; i++) {
                if (i) sb_putc(b, ',');
                sb_puts(b, "{\"name\":");
                json_escape(b, ast->class_decl.default_names[i] ? ast->class_decl.default_names[i] : "");
                sb_puts(b, ",\"body\":");
                ast_to_json_sb(b, ast->class_decl.default_bodies[i]);
                sb_putc(b, '}');
            }
            sb_puts(b, "]");
        }
        if (ast->class_decl.law_count > 0) {
            sb_puts(b, ",\"laws\":[");
            for (int i = 0; i < ast->class_decl.law_count; i++) {
                if (i) sb_putc(b, ',');
                AST *law = ast->class_decl.law_bodies[i];
                sb_puts(b, "{\"name\":");
                json_escape(b, ast->class_decl.law_names[i] ? ast->class_decl.law_names[i] : "");
                sb_puts(b, ",\"type\":");
                json_escape(b, ast->class_decl.law_types[i] ? ast->class_decl.law_types[i] : "");
                sb_puts(b, ",\"parameters\":[");
                if (law && law->type == AST_LAMBDA) {
                    for (int j = 0; j < law->lambda.param_count; j++) {
                        if (j) sb_putc(b, ',');
                        json_escape(b, law->lambda.params[j].name
                                       ? law->lambda.params[j].name : "");
                    }
                }
                sb_puts(b, "],\"body\":");
                if (law && law->type == AST_LAMBDA)
                    ast_to_json_sb(b, law->lambda.body);
                else
                    sb_puts(b, "null");
                sb_putc(b, '}');
            }
            sb_puts(b, "]");
        }
        break;

    case AST_INSTANCE:
        sb_puts(b, "\"instance\",\"class\":");
        json_escape(b, ast->instance_decl.class_name ? ast->instance_decl.class_name : "");
        sb_puts(b, ",\"type\":");
        json_escape(b, ast->instance_decl.type_name ? ast->instance_decl.type_name : "");
        if (ast->instance_decl.assoc_count > 0) {
            sb_puts(b, ",\"assoc_types\":[");
            for (int i = 0; i < ast->instance_decl.assoc_count; i++) {
                if (i) sb_putc(b, ',');
                sb_puts(b, "{\"name\":");
                json_escape(b, ast->instance_decl.assoc_names[i]);
                sb_puts(b, ",\"value\":");
                json_escape(b, ast->instance_decl.assoc_values[i]);
                sb_putc(b, '}');
            }
            sb_puts(b, "]");
        }
        sb_puts(b, ",\"methods\":[");
        for (int i = 0; i < ast->instance_decl.method_count; i++) {
            if (i) sb_putc(b, ',');
            sb_puts(b, "{\"name\":");
            json_escape(b, ast->instance_decl.method_names[i] ? ast->instance_decl.method_names[i] : "");
            sb_puts(b, ",\"body\":");
            ast_to_json_sb(b, ast->instance_decl.method_bodies[i]);
            sb_putc(b, '}');
        }
        sb_puts(b, "]");
        break;

    case AST_ASM:
        sb_puts(b, "\"asm\",\"instructions\":[");
        for (size_t i = 0; i < ast->asm_block.instruction_count; i++) {
            if (i) sb_putc(b, ',');
            ast_to_json_sb(b, ast->asm_block.instructions[i]);
        }
        sb_puts(b, "]");
        break;

    case AST_TESTS:
        sb_puts(b, "\"tests\",\"assertions\":[");
        for (int i = 0; i < ast->tests.count; i++) {
            if (i) sb_putc(b, ',');
            ast_to_json_sb(b, ast->tests.assertions[i]);
        }
        sb_puts(b, "]");
        break;

    default:
        sb_puts(b, "\"unknown\"");
        break;
    }

    sb_putc(b, '}');
}

char *ast_to_json(AST *ast) {
    SB b;
    sb_init(&b);
    ast_to_json_sb(&b, ast);
    return sb_take(&b);
}

AST *parse(const char *source) {
    Lexer lex;
    lexer_init(&lex, source);
    Parser p;
    parser_init(&p, &lex);
    return parse_expr(&p);
}
