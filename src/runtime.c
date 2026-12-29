#include <ctype.h>
#include <errno.h>
#include <inttypes.h>
#include <math.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#include <direct.h>
#include <fcntl.h>
#include <io.h>
#include <process.h>
#include <sys/stat.h>
#ifdef RT_STRING
#undef RT_STRING
#endif
#else
#include <dirent.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#endif
#include "arena.h"
#include "compat.h"
#include "compiler_diagnostic.h"
#include "embed/include/monad/process.h"
#include "runtime.h"

static uint64_t rt_hash_value(RuntimeValue *v);

#ifdef _WIN32
/* Core's System.Posix modules speak the Linux x86-64 system-call ABI. These
 * functions give the same calls the same meaning on Windows. A call Windows
 * cannot serve returns -ENOSYS, which Core reports like any other failure. */
enum { LINUX_ENOTTY = 25, LINUX_ENOSYS = 38, LINUX_ENOTEMPTY = 39 };

static int64_t host_errno_result(int64_t result) {
  if (result >= 0)
    return result;
  return errno == ENOTEMPTY ? -LINUX_ENOTEMPTY : -(int64_t)errno;
}

static HANDLE host_file_handle(int64_t descriptor) {
  return descriptor < 0 ? INVALID_HANDLE_VALUE
                        : (HANDLE)_get_osfhandle((int)descriptor);
}

static bool host_handle_is_directory(HANDLE handle) {
  BY_HANDLE_FILE_INFORMATION information;
  return GetFileInformationByHandle(handle, &information) &&
         (information.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY);
}

/* Bytes pass through untranslated, unlike the C library's text mode. */
static int64_t host_transfer(int64_t descriptor, void *buffer, uint64_t size,
                             bool writing) {
  HANDLE handle = host_file_handle(descriptor);
  if (handle == INVALID_HANDLE_VALUE)
    return -EBADF;
  DWORD request = size > 0x40000000 ? 0x40000000 : (DWORD)size;
  DWORD done = 0;
  if (writing ? WriteFile(handle, buffer, request, &done, NULL)
              : ReadFile(handle, buffer, request, &done, NULL))
    return done;
  switch (GetLastError()) {
  case ERROR_BROKEN_PIPE:
  case ERROR_NO_DATA:
    return writing ? -EPIPE : 0;
  case ERROR_HANDLE_EOF:
    return 0;
  case ERROR_ACCESS_DENIED:
    return -EBADF;
  default:
    return -EIO;
  }
}

static int64_t host_open(const char *path, int64_t flags, int64_t mode) {
  if (flags & 65536 /* O_DIRECTORY */) {
    DWORD attributes = GetFileAttributesA(path);
    if (attributes == INVALID_FILE_ATTRIBUTES)
      return -ENOENT;
    if (!(attributes & FILE_ATTRIBUTE_DIRECTORY))
      return -ENOTDIR;
    HANDLE handle = CreateFileA(
        path, GENERIC_READ,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL,
        OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, NULL);
    if (handle == INVALID_HANDLE_VALUE)
      return -EACCES;
    int descriptor = _open_osfhandle((intptr_t)handle, _O_RDONLY);
    if (descriptor < 0)
      CloseHandle(handle);
    return host_errno_result(descriptor);
  }
  if (flags & 1024 /* O_APPEND */) {
    /* Append access alone makes Windows put every write at the end. */
    DWORD disposition = !(flags & 64)  ? OPEN_EXISTING
                        : (flags & 128) ? CREATE_NEW
                                        : OPEN_ALWAYS;
    HANDLE handle = CreateFileA(
        path,
        FILE_APPEND_DATA | FILE_WRITE_ATTRIBUTES | SYNCHRONIZE |
            ((flags & 3) == 2 ? GENERIC_READ : 0),
        FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, disposition,
        FILE_ATTRIBUTE_NORMAL, NULL);
    if (handle == INVALID_HANDLE_VALUE) {
      DWORD error = GetLastError();
      return error == ERROR_FILE_EXISTS      ? -EEXIST
             : error == ERROR_ACCESS_DENIED ? -EACCES
                                            : -ENOENT;
    }
    int descriptor =
        _open_osfhandle((intptr_t)handle, _O_BINARY | _O_APPEND);
    if (descriptor < 0)
      CloseHandle(handle);
    return host_errno_result(descriptor);
  }
  int host_flags = _O_BINARY | (int)(flags & 3);
  if (flags & 64)
    host_flags |= _O_CREAT;
  if (flags & 128)
    host_flags |= _O_EXCL;
  if (flags & 512)
    host_flags |= _O_TRUNC;
  if (flags & 524288)
    host_flags |= _O_NOINHERIT;
  return host_errno_result(
      _open(path, host_flags, (mode & 0200) ? _S_IREAD | _S_IWRITE : _S_IREAD));
}

/* Writes the Linux x86-64 struct stat: eighteen 64-bit words, where the mode
 * and owner share the fourth. */
static int64_t host_stat(int result, const struct _stat64 *status,
                         int64_t *linux_stat) {
  if (result != 0)
    return host_errno_result(-1);
  memset(linux_stat, 0, 18 * sizeof(*linux_stat));
  linux_stat[0] = status->st_dev;
  linux_stat[1] = status->st_ino;
  linux_stat[2] = status->st_nlink;
  linux_stat[3] = status->st_mode;
  linux_stat[6] = status->st_size;
  linux_stat[7] = 4096;
  linux_stat[8] = (status->st_size + 511) / 512;
  linux_stat[9] = status->st_atime;
  linux_stat[11] = status->st_mtime;
  linux_stat[13] = status->st_ctime;
  return 0;
}

static int64_t host_sync(int64_t descriptor) {
  HANDLE handle = host_file_handle(descriptor);
  if (handle == INVALID_HANDLE_VALUE)
    return -EBADF;
  /* Windows cannot flush a directory; it journals the entries itself. */
  if (host_handle_is_directory(handle))
    return 0;
  return host_errno_result(_commit((int)descriptor));
}

static int64_t host_fcntl(int64_t descriptor, int64_t command, int64_t value) {
  HANDLE handle = host_file_handle(descriptor);
  DWORD information = 0;
  if (handle == INVALID_HANDLE_VALUE)
    return -EBADF;
  if (command == 1 /* F_GETFD */)
    return GetHandleInformation(handle, &information)
               ? !(information & HANDLE_FLAG_INHERIT)
               : -EBADF;
  if (command == 2 /* F_SETFD */)
    return SetHandleInformation(handle, HANDLE_FLAG_INHERIT,
                                (value & 1) ? 0 : HANDLE_FLAG_INHERIT)
               ? 0
               : -EBADF;
  return -LINUX_ENOSYS;
}

__attribute__((used)) int64_t monad_serve_host_syscall(int64_t number,
                                                       int64_t a, int64_t b,
                                                       int64_t c, int64_t d,
                                                       int64_t e, int64_t f) {
  struct _stat64 status;
  const char *path = (const char *)(intptr_t)a;
  void *memory = (void *)(intptr_t)b;
  (void)d;
  (void)e;
  (void)f;
  switch (number) {
  case 0:
    return host_transfer(a, memory, (uint64_t)c, false);
  case 1:
    return host_transfer(a, memory, (uint64_t)c, true);
  case 2:
    return host_open(path, b, c);
  case 3:
    return host_file_handle(a) == INVALID_HANDLE_VALUE
               ? -EBADF
               : host_errno_result(_close((int)a));
  case 5:
    return host_file_handle(a) == INVALID_HANDLE_VALUE
               ? -EBADF
               : host_stat(_fstat64((int)a, &status), &status, memory);
  case 6:
    return host_stat(_stat64(path, &status), &status, memory);
  case 8:
    return host_file_handle(a) == INVALID_HANDLE_VALUE
               ? -EBADF
               : host_errno_result(_lseeki64((int)a, b, (int)c));
  case 16:
    return -LINUX_ENOTTY;
  case 21:
    /* Windows has no execute permission to test. */
    return host_errno_result(_access(path, (int)(b & 6)));
  case 22:
    return host_errno_result(
        _pipe((int *)(intptr_t)a, 65536, _O_BINARY | _O_NOINHERIT));
  case 32:
    return host_file_handle(a) == INVALID_HANDLE_VALUE
               ? -EBADF
               : host_errno_result(_dup((int)a));
  case 33:
    if (host_file_handle(a) == INVALID_HANDLE_VALUE)
      return -EBADF;
    return _dup2((int)a, (int)b) == 0 ? b : host_errno_result(-1);
  case 39:
    return _getpid();
  case 60:
    _exit((int)a);
  case 72:
    return host_fcntl(a, b, c);
  case 74:
  case 75:
    return host_sync(a);
  case 77:
    if (host_file_handle(a) == INVALID_HANDLE_VALUE)
      return -EBADF;
    return -(int64_t)_chsize_s((int)a, b);
  case 82:
    if (monad_replace_file(path, memory) == 0)
      return 0;
    return GetFileAttributesA(path) == INVALID_FILE_ATTRIBUTES ? -ENOENT
                                                               : -EACCES;
  case 83:
    return host_errno_result(_mkdir(path));
  case 84:
    return host_errno_result(_rmdir(path));
  case 87:
    return host_errno_result(_unlink(path));
  case 90:
    return host_errno_result(
        _chmod(path, (b & 0200) ? _S_IREAD | _S_IWRITE : _S_IREAD));
  default:
    return -LINUX_ENOSYS;
  }
}

/* Programs write "\n", and System.Posix bypasses the C library, so both paths
 * must leave the bytes alone. */
__attribute__((constructor)) static void host_use_exact_output(void) {
  _setmode(_fileno(stdout), _O_BINARY);
  _setmode(_fileno(stderr), _O_BINARY);
}

/* Moves the Linux system-call registers into a Windows call. The caller is
 * inline assembly, so the stack may not be aligned on entry. */
__asm__(".text\n"
        ".globl monad_host_syscall\n"
        "monad_host_syscall:\n"
        "  pushq %rbp\n"
        "  movq %rsp, %rbp\n"
        "  andq $-16, %rsp\n"
        "  subq $64, %rsp\n"
        "  movq %r10, 32(%rsp)\n"
        "  movq %r8, 40(%rsp)\n"
        "  movq %r9, 48(%rsp)\n"
        "  movq %rdx, %r9\n"
        "  movq %rsi, %r8\n"
        "  movq %rdi, %rdx\n"
        "  movq %rax, %rcx\n"
        "  call monad_serve_host_syscall\n"
        "  movq %rbp, %rsp\n"
        "  popq %rbp\n"
        "  ret\n");
#endif

typedef struct RuntimeProof {
  uint64_t seal;
  char *conclusion;
} RuntimeProof;

/// Allocation
//
// Compiled programs never reset g_eval_arena, and list builders use the heap
// so that a REPL can.  An embedded evaluator collects instead, which needs one
// rule: while RT_ALLOCATE_COLLECTED is set every value, cell, list and string
// comes from the arena, so whatever lies outside it is already safe to keep.

static _Thread_local RuntimeAllocation allocation;
static _Thread_local Arena permanent_arena;

RuntimeAllocation rt_set_allocation(RuntimeAllocation next) {
  RuntimeAllocation previous = allocation;
  allocation = next;
  return previous;
}

/* Storage reset by the evaluator between evaluations. */
static inline void *evaluation_alloc(size_t size) {
  return arena_alloc(allocation == RT_ALLOCATE_PERMANENT ? &permanent_arena
                                                         : &g_eval_arena,
                     size);
}

/* Storage that outlives an evaluation, unless values are collected. */
static inline void *lasting_alloc(size_t size) {
  return allocation == RT_ALLOCATE_COLLECTED ? arena_alloc(&g_eval_arena, size)
                                             : malloc(size);
}

static char *lasting_string(const char *text) {
  size_t size = strlen(text) + 1;
  char *copy = lasting_alloc(size);
  return copy ? memcpy(copy, text, size) : NULL;
}

static inline ConsCell *heap_cons_cell(void) {
  return lasting_alloc(sizeof(ConsCell));
}
static inline RuntimeList *heap_list_wrapper(void) {
  return lasting_alloc(sizeof(RuntimeList));
}
static inline RuntimeValue *heap_value(void) {
  return lasting_alloc(sizeof(RuntimeValue));
}

volatile int rt_interrupted = 0;

static int process_argc;
static char **process_argv;

void monad_process_init(int argc, char **argv) {
  process_argc = argc > 0 && argv ? argc : 0;
  process_argv = argv;
}

int64_t monad_process_argument_count(void) { return process_argc; }

const char *monad_process_argument(int64_t index) {
  return index >= 0 && index < process_argc ? process_argv[index] : NULL;
}

static int64_t process_io_error(void) { return -(errno ? errno : EIO); }

int64_t monad_text_read_file(const char *path, int64_t limit, char **text) {
  if (!text)
    return -EINVAL;
  *text = NULL;
  if (!path || limit < 0)
    return -EINVAL;
  FILE *file = fopen(path, "rb");
  if (!file)
    return process_io_error();
  int64_t status = 0;
  char *buffer = NULL;
  if (fseek(file, 0, SEEK_END) != 0) {
    status = process_io_error();
  } else {
    long size = ftell(file);
    if (size < 0)
      status = process_io_error();
    else if ((uint64_t)size > (uint64_t)limit || (uint64_t)size >= SIZE_MAX)
      status = -EFBIG;
    else if (fseek(file, 0, SEEK_SET) != 0)
      status = process_io_error();
    else {
      buffer = malloc((size_t)size + 1);
      if (!buffer)
        status = -ENOMEM;
      else if (fread(buffer, 1, (size_t)size, file) != (size_t)size)
        status = process_io_error();
      else if (memchr(buffer, '\0', (size_t)size))
        status = -EILSEQ;
      else
        buffer[size] = '\0';
    }
  }
  if (fclose(file) != 0 && status == 0)
    status = process_io_error();
  if (status != 0)
    free(buffer);
  else
    *text = buffer;
  return status;
}

int64_t monad_text_write_file(const char *path, const char *text) {
  if (!path || !text)
    return -EINVAL;
  FILE *file = fopen(path, "wb");
  if (!file)
    return process_io_error();
  size_t length = strlen(text);
  int64_t status =
      fwrite(text, 1, length, file) == length ? 0 : process_io_error();
  if (fclose(file) != 0 && status == 0)
    status = process_io_error();
  return status;
}

#ifndef _WIN32
static int process_hex_digit(unsigned char character) {
  if (character >= '0' && character <= '9') return character - '0';
  if (character >= 'a' && character <= 'f') return character - 'a' + 10;
  if (character >= 'A' && character <= 'F') return character - 'A' + 10;
  return -1;
}
#endif

static int64_t process_write_hex_file(const char *path, const char *hex, int mode) {
#ifdef _WIN32
  (void)mode;
  (void)path;
  (void)hex;
  return -ENOSYS;
#else
  if (!path || !*path || !hex)
    return -EINVAL;
  size_t length = strlen(hex);
  if (length % 2)
    return -EINVAL;
  for (size_t i = 0; i < length; i++)
    if (process_hex_digit((unsigned char)hex[i]) < 0)
      return -EINVAL;
  size_t path_length = strlen(path);
  if (path_length > SIZE_MAX - 12)
    return -ENAMETOOLONG;
  char *temporary = malloc(path_length + 12);
  if (!temporary)
    return -ENOMEM;
  snprintf(temporary, path_length + 12, "%s.tmp.XXXXXX", path);
  int descriptor = mkstemp(temporary);
  if (descriptor < 0) {
    int64_t error = process_io_error();
    free(temporary);
    return error;
  }
  FILE *file = fdopen(descriptor, "wb");
  int64_t status = 0;
  if (!file) {
    status = process_io_error();
    close(descriptor);
  } else {
    for (size_t i = 0; i < length; i += 2) {
      unsigned char byte = (unsigned char)(process_hex_digit((unsigned char)hex[i]) * 16 +
                                           process_hex_digit((unsigned char)hex[i + 1]));
      if (fputc(byte, file) == EOF) {
        status = process_io_error();
        break;
      }
    }
    if (status == 0 && fflush(file) != 0) status = process_io_error();
    if (status == 0 && fchmod(descriptor, mode) != 0) status = process_io_error();
    if (fclose(file) != 0 && status == 0) status = process_io_error();
    if (status == 0 && monad_replace_file(temporary, path) != 0) status = process_io_error();
  }
  if (status != 0) unlink(temporary);
  free(temporary);
  return status;
#endif
}

int64_t monad_binary_write_hex_file(const char *path, const char *hex) {
  return process_write_hex_file(path, hex, 0755);
}

int64_t monad_object_write_hex_file(const char *path, const char *hex) {
  return process_write_hex_file(path, hex, 0644);
}

int64_t monad_process_shell(const char *command) {
  if (!command)
    return -EINVAL;
  int status = system(command);
  if (status < 0)
    return process_io_error();
#ifndef _WIN32
  if (WIFEXITED(status))
    return WEXITSTATUS(status);
  if (WIFSIGNALED(status))
    return 128 + WTERMSIG(status);
#endif
  return status;
}

void monad_process_exit(int64_t status) { exit((int)status); }

char *__rt_join_path(const char *parent, const char *child) {
  if (!parent)
    parent = "";
  if (!child)
    child = "";
  size_t parent_length = strlen(parent);
  size_t child_offset = 0;
  while (child[child_offset] == '/' || child[child_offset] == '\\')
    child_offset++;
  size_t child_length = strlen(child + child_offset);
  if (parent_length == 0)
    return strdup(child + child_offset);
  if (child_length == 0)
    return strdup(parent);
  bool has_separator =
      parent[parent_length - 1] == '/' || parent[parent_length - 1] == '\\';
#ifdef _WIN32
  const char separator = '\\';
#else
  const char separator = '/';
#endif
  char *joined =
      malloc(parent_length + (has_separator ? 0 : 1) + child_length + 1);
  if (!joined)
    return NULL;
  memcpy(joined, parent, parent_length);
  size_t offset = parent_length;
  if (!has_separator)
    joined[offset++] = separator;
  memcpy(joined + offset, child + child_offset, child_length + 1);
  return joined;
}

RuntimeValue *__rt_directory_names(const char *path, int64_t *status) {
  RuntimeList *names = rt_list_new();
  if (status)
    *status = 0;
#ifdef _WIN32
  size_t n = strlen(path);
  char *pattern = malloc(n + 3);
  if (!pattern) {
    if (status)
      *status = -8;
    return rt_value_list(names);
  }
  memcpy(pattern, path, n);
  if (n > 0 && path[n - 1] != '/' && path[n - 1] != '\\')
    pattern[n++] = '\\';
  pattern[n++] = '*';
  pattern[n] = '\0';
  WIN32_FIND_DATAA entry;
  HANDLE handle = FindFirstFileA(pattern, &entry);
  free(pattern);
  if (handle == INVALID_HANDLE_VALUE) {
    if (status)
      *status = -(int64_t)GetLastError();
    return rt_value_list(names);
  }
  do {
    const char *name = entry.cFileName;
    if (strcmp(name, ".") != 0 && strcmp(name, "..") != 0)
      rt_list_append(names, rt_value_string(name));
  } while (FindNextFileA(handle, &entry));
  DWORD error = GetLastError();
  FindClose(handle);
  if (error != ERROR_NO_MORE_FILES && status)
    *status = -(int64_t)error;
#else
  DIR *directory = opendir(path);
  if (!directory) {
    if (status)
      *status = -(int64_t)errno;
    return rt_value_list(names);
  }
  errno = 0;
  struct dirent *entry;
  while ((entry = readdir(directory)) != NULL) {
    const char *name = entry->d_name;
    if (strcmp(name, ".") != 0 && strcmp(name, "..") != 0)
      rt_list_append(names, rt_value_string(name));
  }
  int read_error = errno;
  if (closedir(directory) != 0 && read_error == 0)
    read_error = errno;
  if (read_error != 0 && status)
    *status = -(int64_t)read_error;
#endif
  return rt_value_list(names);
}

// Layout pointer registry — used by FFI color/struct constants at runtime
static void *g_layout_ptrs[256];
static char g_layout_names[256][256];
static int g_layout_count = 0;

void __layout_ptr_set(const char *name, void *ptr) {
  for (int i = 0; i < g_layout_count; i++) {
    if (strcmp(g_layout_names[i], name) == 0) {
      g_layout_ptrs[i] = ptr;
      return;
    }
  }
  if (g_layout_count < 256) {
    strncpy(g_layout_names[g_layout_count], name, 255);
    g_layout_ptrs[g_layout_count++] = ptr;
  }
}

void *__layout_ptr_get(const char *name) {
  for (int i = 0; i < g_layout_count; i++)
    if (strcmp(g_layout_names[i], name) == 0)
      return g_layout_ptrs[i];
  return NULL;
}

///  Global evaluation arena
//
//  All hot-path allocations (thunks, list cells, env structs, int/float/char
//  RuntimeValues) come from here.  The REPL resets this after every expression
//  so memory is reclaimed in bulk — zero per-object free overhead.
//
//  Initialised by:
//    repl_init()          -> arena_init(&g_eval_arena, 4 * 1024 * 1024)
//    compile_one()        -> arena_init(&g_eval_arena, 4 * 1024 * 1024)
//
//  Reset by:
//    repl_eval_line()     -> arena_reset(&g_eval_arena)  (all 4 call sites)
//    repl_sigint_handler  -> arena_reset(&g_eval_arena)
//
Arena g_eval_arena;

///  Step 2 — Integer interning cache
//
//  For the extremely common case of small integers (0..INT_CACHE_MAX inclusive)
//  we return a pointer into a static array that is initialised once.
//  rt_value_int() for these values does zero allocations.
//
#define INT_CACHE_MIN 0
#define INT_CACHE_MAX 65536
#define INT_CACHE_SIZE (INT_CACHE_MAX - INT_CACHE_MIN + 1)

static RuntimeValue g_int_cache_storage[INT_CACHE_SIZE];
static int g_int_cache_ready = 0;

static void int_cache_init(void) {
  if (g_int_cache_ready)
    return;
  for (int i = 0; i < INT_CACHE_SIZE; i++) {
    g_int_cache_storage[i].type = RT_INT;
    g_int_cache_storage[i].data.int_val = (int64_t)(i + INT_CACHE_MIN);
  }
  g_int_cache_ready = 1;
}

///  Step 3 — Fused ConsCell
//
//  Instead of:
//    RuntimeList  (2 pointers)  ->  malloc
//    RuntimeThunk (head)        ->  malloc
//    RuntimeThunk (tail)        ->  malloc
//    FromEnv / RangeEnv         ->  malloc
//    RuntimeValue (int result)  ->  malloc
//
//  We allocate ONE ConsCell per cons node (two inlined thunks) from the arena.
//  RuntimeList becomes a thin wrapper: just a ConsCell pointer.
//
//  NULL cell  =>  empty list.
//
// Forward declarations needed by ConsCell forcing helpers
//
static RuntimeValue *_force_head(ConsCell *c);
static RuntimeValue *_force_tail(ConsCell *c);

//  Empty list singleton — stack allocated, never freed, never in arena.
static RuntimeList _empty_list_val = {NULL};
static RuntimeList *_empty_list = &_empty_list_val;

///  Internal allocation helpers

static inline ConsCell *alloc_cons_cell(void) {
  return evaluation_alloc(sizeof(ConsCell));
}

static inline RuntimeList *alloc_list_wrapper(void) {
  return evaluation_alloc(sizeof(RuntimeList));
}

static inline RuntimeValue *alloc_value(void) {
  return evaluation_alloc(sizeof(RuntimeValue));
}

/// Young objects

typedef struct ValueList {
  RuntimeValue **items;
  size_t count, capacity;
} ValueList;

static bool value_list_add(ValueList *list, RuntimeValue *value) {
  if (list->count == list->capacity) {
    size_t capacity = list->capacity ? list->capacity * 2 : 256;
    RuntimeValue **items = realloc(list->items, capacity * sizeof(*items));
    if (!items)
      return false;
    list->items = items;
    list->capacity = capacity;
  }
  list->items[list->count++] = value;
  return true;
}

static _Thread_local ValueList young;       /* closures and cells */
static _Thread_local ValueList reached;     /* to scan, in this collection */
static _Thread_local ValueList dirty_cells; /* OLD cells to rescan */

static bool young_add(RuntimeValue *value) {
  return allocation == RT_ALLOCATE_COLLECTED && value_list_add(&young, value);
}

/// Closure

RuntimeValue *rt_value_closure(void *fn_ptr, void **env, int env_size,
                               int arity) {
  RuntimeClosure *c = malloc(sizeof(RuntimeClosure));
  c->fn_ptr = fn_ptr;
  c->env_size = env_size;
  c->arity = arity;
  c->name = NULL;
  c->opaque_env = NULL;
  if (env_size > 0 && env) {
    c->env = malloc(sizeof(void *) * env_size);
    memcpy(c->env, env, sizeof(void *) * env_size);
  } else {
    c->env = NULL;
  }
  RuntimeValue *v = malloc(sizeof(*v));
  v->type = RT_CLOSURE;
  v->data.closure_val = c;
  c->age = young_add(v) ? RT_AGE_YOUNG : RT_AGE_OLD;
  return v;
}

RuntimeValue *rt_value_closure_named(void *fn_ptr, void **env, int env_size,
                                     int arity, const char *name) {
  RuntimeValue *v = rt_value_closure(fn_ptr, env, env_size, arity);
  if (name)
    v->data.closure_val->name = strdup(name);
  return v;
}

RuntimeValue *rt_value_closure_with_context(void *fn_ptr, void *context,
                                            int arity) {
  /* The host refers to these in ways a collection cannot see. */
  RuntimeAllocation previous = rt_set_allocation(RT_ALLOCATE_PERMANENT);
  RuntimeValue *v = rt_value_closure(fn_ptr, NULL, 0, arity);
  rt_set_allocation(previous);
  if (v)
    v->data.closure_val->opaque_env = context;
  return v;
}

RuntimeValue *rt_value_closure_with_context_named(void *fn_ptr, void *context,
                                                  int arity, const char *name) {
  RuntimeValue *v = rt_value_closure_with_context(fn_ptr, context, arity);
  if (v && name)
    v->data.closure_val->name = strdup(name);
  return v;
}

static _Thread_local RuntimeValue *g_current_call_closure;
enum { RT_PROFILE_CALL_STACK_CAPACITY = 256 };
static _Thread_local const char
    *g_profile_call_stack[RT_PROFILE_CALL_STACK_CAPACITY];
static _Thread_local volatile sig_atomic_t g_profile_call_stack_depth;
static _Thread_local volatile sig_atomic_t g_profile_call_stack_sequence;
volatile sig_atomic_t rt_profile_call_stack_enabled;

RuntimeValue *rt_current_call_closure(void) { return g_current_call_closure; }

void rt_profile_call_stack_enable(bool enabled) {
  rt_profile_call_stack_enabled = enabled ? 1 : 0;
  if (!enabled) {
    g_profile_call_stack_sequence++;
    g_profile_call_stack_depth = 0;
    g_profile_call_stack_sequence++;
  }
}

void rt_profile_call_enter(const char *name) {
  if (!rt_profile_call_stack_enabled)
    return;
  sig_atomic_t depth = g_profile_call_stack_depth;
  g_profile_call_stack_sequence++;
  if (depth < RT_PROFILE_CALL_STACK_CAPACITY) /* Deeper ones only count */
    g_profile_call_stack[(size_t)depth] =
        name && name[0] ? name : "<anonymous>";
  g_profile_call_stack_depth = depth + 1;
  g_profile_call_stack_sequence++;
}

void rt_profile_call_exit(void) {
  if (!rt_profile_call_stack_enabled)
    return;
  sig_atomic_t depth = g_profile_call_stack_depth;
  if (depth <= 0)
    return;
  g_profile_call_stack_sequence++;
  g_profile_call_stack_depth = depth - 1;
  g_profile_call_stack_sequence++;
}

int rt_profile_call_depth(void) { return (int)g_profile_call_stack_depth; }

void rt_profile_call_restore(int depth) {
  if (!rt_profile_call_stack_enabled || depth < 0 ||
      depth >= g_profile_call_stack_depth)
    return;
  g_profile_call_stack_sequence++;
  g_profile_call_stack_depth = depth;
  g_profile_call_stack_sequence++;
}

size_t rt_profile_call_stack_snapshot(char (*frames)[64], size_t capacity) {
  if (!frames || capacity == 0 || !rt_profile_call_stack_enabled)
    return 0;
  sig_atomic_t sequence = g_profile_call_stack_sequence;
  if (sequence & 1)
    return 0;
  sig_atomic_t depth = g_profile_call_stack_depth;
  if (depth < 0)
    return 0;
  if (depth > RT_PROFILE_CALL_STACK_CAPACITY)
    depth = RT_PROFILE_CALL_STACK_CAPACITY;
  size_t count = (size_t)depth;
  if (count > capacity)
    count = capacity;
  for (size_t i = 0; i < count; i++) {
    const char *name = g_profile_call_stack[(size_t)depth - i - 1];
    if (!name || !name[0])
      name = "<anonymous>";
    /* Definitions made while running carry their generation in front. */
    static const char raw[] = "__monad_raw_", generation[] = "__repl_";
    if (strncmp(name, raw, sizeof(raw) - 1) == 0)
      name += sizeof(raw) - 1;
    if (strncmp(name, generation, sizeof(generation) - 1) == 0) {
      const char *dot = strchr(name, '.');
      if (dot && dot[1])
        name = dot + 1;
    }
    size_t j = 0;
    while (j < 63 && name[j]) {
      frames[i][j] = name[j];
      j++;
    }
    frames[i][j] = '\0';
  }
  return sequence == g_profile_call_stack_sequence ? count : 0;
}

/* The calls that were running when the last error was signaled. */
static _Thread_local char g_error_calls[RT_ERROR_CALLS][64];
static _Thread_local size_t g_error_call_count;

void rt_profile_note_error(void) {
  g_error_call_count =
      rt_profile_call_stack_snapshot(g_error_calls, RT_ERROR_CALLS);
}

size_t rt_profile_error_calls(const char (**calls)[64]) {
  if (calls)
    *calls = (const char (*)[64])g_error_calls;
  return g_error_call_count;
}

void rt_profile_forget_error(void) { g_error_call_count = 0; }

RuntimeValue *rt_closure_calln(RuntimeValue *closure, int n,
                               RuntimeValue **args) {
  if (!closure || closure->type != RT_CLOSURE)
    return rt_value_nil();
  RuntimeClosure *c = closure->data.closure_val;
  typedef RuntimeValue *(*Fn)(void *, int, RuntimeValue **);
  RuntimeValue *previous = g_current_call_closure;
  g_current_call_closure = closure;
  void *environment = c->opaque_env ? c->opaque_env : (void *)c->env;
  RuntimeValue *result = ((Fn)c->fn_ptr)(environment, n, args);
  g_current_call_closure = previous;
  return result;
}

void *rt_closure_get_env(RuntimeValue *closure) {
  if (!closure || closure->type != RT_CLOSURE)
    return NULL;
  return closure->data.closure_val->env;
}

/* A tail call replaces the running closure without returning through
 * rt_closure_calln, so it has to publish the callee itself: host adapters find
 * their primitive through the current closure.  The enclosing rt_closure_calln
 * restores the caller. */
void *rt_closure_tail_env(RuntimeValue *closure) {
  if (!closure || closure->type != RT_CLOSURE)
    return NULL;
  RuntimeClosure *c = closure->data.closure_val;
  g_current_call_closure = closure;
  return c->opaque_env ? c->opaque_env : (void *)c->env;
}

void *rt_closure_get_fn_ptr(RuntimeValue *closure) {
  if (!closure || closure->type != RT_CLOSURE)
    return NULL;
  return closure->data.closure_val->fn_ptr;
}

void rt_closure_destroy_unique(RuntimeValue *closure, uint64_t moved_fields) {
  if (!closure || closure->type != RT_CLOSURE || !closure->data.closure_val)
    return;
  RuntimeClosure *runtime_closure = closure->data.closure_val;
  for (int i = 0; i < runtime_closure->env_size; i++) {
    RuntimeValue *field = runtime_closure->env[i];
    if (!field)
      continue;
    bool moved = i < 64 && (moved_fields & (UINT64_C(1) << i));
    if (!moved)
      rt_value_free(field);
    /* This certified entry point currently accepts only heap-boxed owned
     * fields.  A moved field evacuates its payload but not its box. */
    free(field);
  }
  free(runtime_closure->env);
  free(runtime_closure->name);
  free(runtime_closure);
  free(closure);
}

///  Thunk forcing
// two specialised versions for head and tail (Step 3)

static RuntimeValue *_force_head(ConsCell *c) {
  if (c->head_forced)
    return c->head_val;
  RuntimeValue *result = c->head_fn(c->head_env);
  // Unwrap nested RT_THUNK wrappers
  while (result && result->type == RT_THUNK) {
    RuntimeThunk *inner = result->data.thunk_val;
    if (inner->forced) {
      result = inner->value;
      break;
    }
    result = inner->fn(inner->env);
    inner->value = result;
    inner->forced = 1;
  }
  c->head_val = result;
  c->head_forced = 1;
  return result;
}

static RuntimeValue *_force_tail(ConsCell *c) {
  if (c->tail_forced)
    return c->tail_val;
  RuntimeValue *result = c->tail_fn(c->tail_env);
  while (result && result->type == RT_THUNK) {
    RuntimeThunk *inner = result->data.thunk_val;
    if (inner->forced) {
      result = inner->value;
      break;
    }
    result = inner->fn(inner->env);
    inner->value = result;
    inner->forced = 1;
  }
  c->tail_val = result;
  c->tail_forced = 1;
  return result;
}

//  Legacy RuntimeThunk API  (used by rt_force, rt_thunk_of_value, etc.)
//  These are kept for compatibility with generated code that calls rt_force().
RuntimeThunk *rt_thunk_of_value(RuntimeValue *val) {
  RuntimeThunk *t = evaluation_alloc(sizeof(RuntimeThunk));
  t->fn = NULL;
  t->env = NULL;
  t->value = val;
  t->forced = 1;
  return t;
}

RuntimeThunk *rt_thunk_create(ThunkFn fn, void *env) {
  RuntimeThunk *t = evaluation_alloc(sizeof(RuntimeThunk));
  t->fn = fn;
  t->env = env;
  t->value = NULL;
  t->forced = 0;
  return t;
}

RuntimeValue *rt_force(RuntimeThunk *thunk) {
  if (!thunk)
    return rt_value_nil();
  if (thunk->forced)
    return thunk->value;

  RuntimeValue *result = thunk->fn(thunk->env);

  while (result && result->type == RT_THUNK) {
    RuntimeThunk *inner = result->data.thunk_val;
    if (inner->forced) {
      result = inner->value;
      break;
    }
    result = inner->fn(inner->env);
    inner->value = result;
    inner->forced = 1;
  }

  thunk->value = result;
  thunk->forced = 1;
  return result;
}

///  Lazy list public API

RuntimeList *rt_list_empty(void) { return _empty_list; }

RuntimeList *rt_list_new(void) {
  RuntimeList *lst = heap_list_wrapper();
  lst->cell = NULL;
  return lst;
}

int rt_list_is_empty_list(RuntimeList *list) {
  return (!list || list->cell == NULL) ? 1 : 0;
}

int rt_is_pair(RuntimeValue *v) {
  if ((uintptr_t)v < 0x10000)
    return 0;
  if (!v)
    return 0;
  if (v->type == RT_THUNK)
    v = rt_force(v->data.thunk_val);
  if (!v || v->type != RT_LIST)
    return 0;
  RuntimeList *l = v->data.list_val;
  return !rt_list_is_empty_list(l);
}

// Public: takes pre-built legacy RuntimeThunk* for compatibility with codegen
// that still calls rt_list_lazy_cons directly.
RuntimeList *rt_list_lazy_cons(RuntimeThunk *head_thunk,
                               RuntimeThunk *tail_thunk) {
  ConsCell *c = alloc_cons_cell();

  // Head — if already forced, short-circuit
  if (head_thunk && head_thunk->forced) {
    c->head_fn = NULL;
    c->head_env = NULL;
    c->head_val = head_thunk->value;
    c->head_forced = 1;
  } else if (head_thunk) {
    c->head_fn = head_thunk->fn;
    c->head_env = head_thunk->env;
    c->head_val = NULL;
    c->head_forced = 0;
  } else {
    c->head_fn = NULL;
    c->head_env = NULL;
    c->head_val = NULL;
    c->head_forced = 0;
  }

  // Tail
  if (tail_thunk && tail_thunk->forced) {
    c->tail_fn = NULL;
    c->tail_env = NULL;
    c->tail_val = tail_thunk->value;
    c->tail_forced = 1;
  } else if (tail_thunk) {
    c->tail_fn = tail_thunk->fn;
    c->tail_env = tail_thunk->env;
    c->tail_val = NULL;
    c->tail_forced = 0;
  } else {
    c->tail_fn = NULL;
    c->tail_env = NULL;
    c->tail_val = NULL;
    c->tail_forced = 1; // NULL tail = end of list
  }

  RuntimeList *lst = alloc_list_wrapper();
  lst->cell = c;
  return lst;
}

// Strict cons: head is already evaluated, tail is already a RuntimeList*.
RuntimeList *rt_list_cons(RuntimeValue *head_val, RuntimeList *tail_list) {
  ConsCell *c = heap_cons_cell();
  c->head_fn = NULL;
  c->head_env = NULL;
  c->head_val = head_val;
  c->head_forced = 1;
  c->tail_fn = NULL;
  c->tail_env = NULL;

  RuntimeValue *tv = heap_value();
  tv->type = RT_LIST;
  tv->data.list_val = tail_list;
  c->tail_val = tv;
  c->tail_forced = 1;

  RuntimeList *lst = heap_list_wrapper();
  lst->cell = c;
  return lst;
}

RuntimeValue *rt_list_car(RuntimeList *list) {
  if (rt_list_is_empty_list(list))
    return rt_value_nil();
  return _force_head(list->cell);
}

RuntimeList *rt_list_cdr(RuntimeList *list) {
  if (rt_list_is_empty_list(list))
    return rt_list_empty();

  RuntimeValue *tv = _force_tail(list->cell);
  if (!tv || tv->type == RT_NIL)
    return rt_list_empty();
  if (tv->type == RT_LIST)
    return tv->data.list_val;
  return rt_list_empty();
}

RuntimeValue *rt_list_cdr_value(RuntimeList *list) {
  if (rt_list_is_empty_list(list))
    return rt_value_nil();
  RuntimeValue *tail = _force_tail(list->cell);
  return tail ? tail : rt_value_nil();
}

RuntimeValue *rt_value_cons(RuntimeValue *head, RuntimeValue *tail) {
  ConsCell *cell = alloc_cons_cell();
  cell->head_fn = NULL;
  cell->head_env = NULL;
  cell->head_val = head ? head : rt_value_nil();
  cell->head_forced = 1;
  cell->tail_fn = NULL;
  cell->tail_env = NULL;
  cell->tail_val = tail ? tail : rt_value_nil();
  cell->tail_forced = 1;
  RuntimeList *list = alloc_list_wrapper();
  list->cell = cell;
  return rt_value_list(list);
}

RuntimeValue *rt_list_nth(RuntimeList *list, int64_t index) {
  if (!list)
    return rt_value_nil();
  if (index < 0)
    return rt_value_nil();
  /* Auto-unbox RuntimeValue* → RuntimeList* */
  {
    int tag = (int)((RuntimeValue *)list)->type;
    if (tag == RT_LIST)
      list = ((RuntimeValue *)list)->data.list_val;
    else if (tag == RT_NIL ||
             (tag >= 0 && tag < RT_VALUE_TYPE_COUNT && tag != RT_LIST))
      return rt_value_nil();
  }
  RuntimeList *cur = list;
  for (int64_t i = 0; i < index; i++) {
    if (rt_list_is_empty_list(cur))
      return rt_value_nil();
    cur = rt_list_cdr(cur);
  }
  return rt_list_car(cur);
}

int64_t rt_list_length(RuntimeList *list) {
  /* Guard: if the pointer looks like a RuntimeValue* (has a valid RT_LIST
   * tag at offset 0), unbox it first so callers that pass a RuntimeValue*
   * directly don't crash.                                                 */
  if (list) {
    int tag = (int)((RuntimeValue *)list)->type;
    if (tag == RT_LIST)
      list = ((RuntimeValue *)list)->data.list_val;
    else if (tag == RT_NIL ||
             (tag >= 0 && tag < RT_VALUE_TYPE_COUNT && tag != RT_LIST))
      return 0;
  }
  int64_t len = 0;
  RuntimeList *cur = list;
  while (!rt_list_is_empty_list(cur)) {
    len++;
    cur = rt_list_cdr(cur);
  }
  return len;
}

// Destructive append of an already-evaluated value.
// Walks the spine and attaches a new strict cons cell at the end.
// Used by printing helpers and rt_list_take.
static RuntimeValue *rt_list_owned_copy_depth(RuntimeValue *value,
                                              unsigned depth);

static RuntimeValue *rt_list_owned_copy(RuntimeValue *value) {
  return rt_list_owned_copy_depth(value, 0);
}

static RuntimeValue *rt_list_owned_copy_depth(RuntimeValue *value,
                                              unsigned depth) {
  if (!value)
    return rt_value_nil();
  switch (value->type) {
  case RT_STRING:
    return rt_value_string(value->data.string_val);
  case RT_SYMBOL:
    return rt_value_symbol(value->data.symbol_val);
  case RT_KEYWORD:
    return rt_value_keyword(value->data.keyword_val);
  case RT_INT:
    return rt_value_int(value->data.int_val);
  case RT_BOOL:
    return rt_value_bool(value->data.int_val != 0);
  case RT_FLOAT:
    return rt_value_float(value->data.float_val);
  case RT_CHAR:
    return rt_value_char(value->data.char_val);
  case RT_NIL:
    return rt_value_nil();
  case RT_LIST: {
    if (depth >= 256)
      return rt_value_nil();
    RuntimeValue **heads = NULL;
    size_t count = 0, capacity = 0;
    RuntimeValue *cursor = value;
    while (cursor && cursor->type == RT_LIST &&
           !rt_list_is_empty_list(cursor->data.list_val)) {
      if (count == capacity) {
        size_t next_capacity = capacity ? capacity * 2 : 16;
        RuntimeValue **next = realloc(heads, next_capacity * sizeof(*heads));
        if (!next) {
          free(heads);
          return rt_value_nil();
        }
        heads = next;
        capacity = next_capacity;
      }
      RuntimeList *list = cursor->data.list_val;
      heads[count++] = rt_list_owned_copy_depth(rt_list_car(list), depth + 1);
      cursor = rt_list_cdr_value(list);
    }
    RuntimeValue *copy = rt_list_owned_copy_depth(cursor, depth + 1);
    while (count)
      copy = rt_value_cons(heads[--count], copy);
    free(heads);
    return copy;
  }
  default:
    return value;
  }
}

void rt_list_append(RuntimeList *list, RuntimeValue *value) {
  if (!list)
    return;

  /* List construction takes ownership of its element.  Generated code may
   * release the temporary box immediately after append, so copy the scalar
   * payloads here instead of retaining a pointer whose string buffer is
   * about to be reclaimed. */
  value = rt_list_owned_copy(value);

  ConsCell *new_c = heap_cons_cell();
  new_c->head_fn = NULL;
  new_c->head_env = NULL;
  new_c->head_val = value;
  new_c->head_forced = 1;
  new_c->tail_fn = NULL;
  new_c->tail_env = NULL;
  new_c->tail_val = NULL;
  new_c->tail_forced = 1;

  RuntimeList *new_cell = heap_list_wrapper();
  new_cell->cell = new_c;

  // If list is empty (cell == NULL), seed it in-place.
  // IMPORTANT: callers must NEVER pass the global _empty_list singleton here —
  // they must pass their own heap_list_wrapper() with cell=NULL.
  if (list->cell == NULL) {
    list->cell = new_c;
    return;
  }

  RuntimeList *cur = list;
  while (1) {
    ConsCell *cc = cur->cell;
    if (!cc)
      break;

    if (!cc->tail_forced) {
      RuntimeValue *tv = _force_tail(cc);
      if (!tv || tv->type == RT_NIL ||
          (tv->type == RT_LIST && rt_list_is_empty_list(tv->data.list_val))) {
        RuntimeValue *link = heap_value();
        link->type = RT_LIST;
        link->data.list_val = new_cell;
        cc->tail_val = link;
        cc->tail_forced = 1;
        return;
      }
      if (tv->type == RT_LIST) {
        cur = tv->data.list_val;
        continue;
      }
      RuntimeValue *link = heap_value();
      link->type = RT_LIST;
      link->data.list_val = new_cell;
      cc->tail_val = link;
      cc->tail_forced = 1;
      return;
    }

    RuntimeValue *tv = cc->tail_val;
    if (!tv || tv->type == RT_NIL ||
        (tv->type == RT_LIST && rt_list_is_empty_list(tv->data.list_val))) {
      RuntimeValue *link = heap_value();
      link->type = RT_LIST;
      link->data.list_val = new_cell;
      cc->tail_val = link;
      cc->tail_forced = 1;
      return;
    }
    if (tv->type == RT_LIST) {
      cur = tv->data.list_val;
      continue;
    }
    RuntimeValue *link = heap_value();
    link->type = RT_LIST;
    link->data.list_val = new_cell;
    cc->tail_val = link;
    cc->tail_forced = 1;
    return;
  }
}

/* Append after `end`, the wrapper of a list's last cell or the still empty
 * list itself, and return the new last wrapper. Loops that build a list keep
 * it, so their length does not make each step slower. */
static RuntimeList *rt_list_append_end(RuntimeList *end, RuntimeValue *value) {
  rt_list_append(end, value);
  RuntimeValue *tail = end && end->cell ? end->cell->tail_val : NULL;
  return tail && tail->type == RT_LIST ? tail->data.list_val : end;
}

///  Pure lazy append

typedef struct {
  RuntimeList *rest;
  RuntimeList *b;
} AppendEnv;
static RuntimeValue *_rt_append_tail_fn(void *e);

// Internal: both a and b are guaranteed raw RuntimeList* — no unboxing needed.
static RuntimeList *_rt_list_append_lists_raw(RuntimeList *a, RuntimeList *b) {
  if (rt_list_is_empty_list(a))
    return b;

  ConsCell *c = alloc_cons_cell();
  c->head_fn = NULL;
  c->head_env = NULL;
  c->head_val = _force_head(a->cell);
  c->head_forced = 1;

  AppendEnv *env = evaluation_alloc(sizeof(AppendEnv));
  env->rest = rt_list_cdr(a);
  env->b = b;
  c->tail_fn = _rt_append_tail_fn;
  c->tail_env = env;
  c->tail_val = NULL;
  c->tail_forced = 0;

  RuntimeList *lst = alloc_list_wrapper();
  lst->cell = c;
  return lst;
}

// Public: accepts either RuntimeValue*(RT_LIST) or raw RuntimeList*.
RuntimeList *rt_list_append_lists(RuntimeList *a, RuntimeList *b) {
  a = rt_unbox_list((RuntimeValue *)a);
  b = rt_unbox_list((RuntimeValue *)b);
  return _rt_list_append_lists_raw(a, b);
}

static RuntimeValue *_rt_append_tail_fn(void *e) {
  AppendEnv *env = (AppendEnv *)e;
  // env->rest and env->b are raw RuntimeList* from rt_list_cdr — use raw
  // version.
  RuntimeList *result = _rt_list_append_lists_raw(env->rest, env->b);
  RuntimeValue *rv = alloc_value();
  rv->type = RT_LIST;
  rv->data.list_val = result;
  return rv;
}

RuntimeList *rt_list_copy(RuntimeList *src) {
  RuntimeList *out = heap_list_wrapper();
  out->cell = NULL;
  RuntimeList *cur = src;
  RuntimeList *end = out;
  while (!rt_list_is_empty_list(cur)) {
    end = rt_list_append_end(end, rt_list_car(cur));
    cur = rt_list_cdr(cur);
  }
  return out;
}

RuntimeList *rt_make_list(int64_t n, RuntimeValue *fill_val) {
  RuntimeList *out = heap_list_wrapper();
  out->cell = NULL;
  RuntimeList *end = out;
  for (int64_t i = 0; i < n; i++)
    end = rt_list_append_end(end, fill_val);
  return out;
}

// --- [lo .. hi] range ---
typedef struct {
  int64_t lo;
  int64_t hi;
} RangeEnv;

static RuntimeValue *_rt_range_tail_fn(void *e) {
  RangeEnv *env = (RangeEnv *)e;
  RuntimeValue *rv = heap_value();
  rv->type = RT_LIST;
  rv->data.list_val = rt_list_range(env->lo, env->hi);
  return rv;
}

RuntimeList *rt_list_range(int64_t lo, int64_t hi) {
  if (lo > hi)
    return rt_list_empty();
  RuntimeValue *head_val = rt_value_int(lo);

  ConsCell *c = heap_cons_cell();
  c->head_fn = NULL;
  c->head_env = NULL;
  c->head_val = head_val;
  c->head_forced = 1;

  RangeEnv *env = lasting_alloc(sizeof(RangeEnv));
  env->lo = lo + 1;
  env->hi = hi;
  c->tail_fn = _rt_range_tail_fn;
  c->tail_env = env;
  c->tail_val = NULL;
  c->tail_forced = 0;

  RuntimeList *lst = heap_list_wrapper();
  lst->cell = c;
  return lst;
}

// --- [lo ..] infinite ---
typedef struct {
  int64_t n;
} FromEnv;

static RuntimeValue *_rt_from_tail_fn(void *e) {
  FromEnv *env = (FromEnv *)e;
  RuntimeList *result = rt_list_from(env->n); // now heap-allocates recursively
  RuntimeValue *rv = heap_value();
  rv->type = RT_LIST;
  rv->data.list_val = result;
  return rv;
}

// --- [lo ..] infinite ---
RuntimeList *rt_list_from(int64_t lo) {
  RuntimeValue *head_val = rt_value_int(lo);

  ConsCell *c = heap_cons_cell();
  c->head_fn = NULL;
  c->head_env = NULL;
  c->head_val = head_val;
  c->head_forced = 1;

  FromEnv *env = lasting_alloc(sizeof(FromEnv));
  env->n = lo + 1;
  c->tail_fn = _rt_from_tail_fn;
  c->tail_env = env;
  c->tail_val = NULL;
  c->tail_forced = 0;

  RuntimeList *lst = heap_list_wrapper();
  lst->cell = c;
  return lst;
}

// --- [lo, next ..] arithmetic sequence ---
typedef struct {
  int64_t n;
  int64_t step;
} FromStepEnv;

static RuntimeValue *_rt_from_step_tail_fn(void *e) {
  FromStepEnv *env = (FromStepEnv *)e;
  RuntimeValue *rv = heap_value();
  rv->type = RT_LIST;
  rv->data.list_val = rt_list_from_step(env->n, env->step);
  return rv;
}

RuntimeList *rt_list_from_step(int64_t lo, int64_t step) {
  RuntimeValue *head_val = rt_value_int(lo);

  ConsCell *c = heap_cons_cell();
  c->head_fn = NULL;
  c->head_env = NULL;
  c->head_val = head_val;
  c->head_forced = 1;

  FromStepEnv *env = lasting_alloc(sizeof(FromStepEnv));
  env->n = lo + step;
  env->step = step;
  c->tail_fn = _rt_from_step_tail_fn;
  c->tail_env = env;
  c->tail_val = NULL;
  c->tail_forced = 0;

  RuntimeList *lst = heap_list_wrapper();
  lst->cell = c;
  return lst;
}

// --- take / drop ---

RuntimeList *rt_list_take(RuntimeList *list, int64_t n) {
  if (n <= 0 || rt_list_is_empty_list(list))
    return rt_list_empty();
  RuntimeList *out = heap_list_wrapper();
  out->cell = NULL;
  RuntimeList *cur = list;
  RuntimeList *end = out;
  for (int64_t i = 0; i < n && !rt_list_is_empty_list(cur); i++) {
    end = rt_list_append_end(end, rt_list_car(cur));
    cur = rt_list_cdr(cur);
  }
  return out;
}

char *rt_string_take(const char *s, int64_t n) {
  if (!s)
    return strdup("");
  int64_t len = (int64_t)strlen(s);
  if (n < 0)
    n = 0;
  if (n > len)
    n = len;
  char *result = malloc(n + 1);
  memcpy(result, s, n);
  result[n] = '\0';
  return result;
}

char *rt_string_drop(const char *s, int64_t n) {
  if (!s)
    return strdup("");
  int64_t len = (int64_t)strlen(s);
  if (n < 0)
    n = 0;
  if (n > len)
    n = len;
  return strdup(s + n);
}

int64_t rt_string_byte(const char *s, int64_t index) {
  if (!s || index < 0 || index >= (int64_t)strlen(s))
    return -1;
  return (unsigned char)s[index];
}

char *rt_char_string(int64_t codepoint) {
  char *result = malloc(2);
  result[0] = (char)(unsigned char)codepoint;
  result[1] = '\0';
  return result;
}

char *rt_int_to_string(int64_t value) {
  int needed = snprintf(NULL, 0, "%lld", (long long)value);
  if (needed < 0)
    return strdup("");
  char *result = malloc((size_t)needed + 1);
  if (!result)
    return NULL;
  snprintf(result, (size_t)needed + 1, "%lld", (long long)value);
  return result;
}

char *rt_string_concat(const char *a, const char *b) {
  if (!a)
    a = "";
  if (!b)
    b = "";
  size_t la = strlen(a);
  size_t lb = strlen(b);
  char *result = malloc(la + lb + 1);
  memcpy(result, a, la);
  memcpy(result + la, b, lb + 1);
  return result;
}

RuntimeList *rt_string_to_list(const char *s) {
  RuntimeList *result = rt_list_new();
  if (!s)
    return result;
  RuntimeList *end = result;
  for (const unsigned char *p = (const unsigned char *)s; *p; p++)
    end = rt_list_append_end(end, rt_value_char((char)*p));
  return result;
}

typedef struct {
  uint32_t tag;
  uint32_t padding;
  uintptr_t fields[2];
} CorePrimitiveAdt;

static CorePrimitiveAdt *core_primitive_adt(uint32_t tag) {
  CorePrimitiveAdt *value = calloc(1, sizeof(*value));
  if (value)
    value->tag = tag;
  return value;
}

/* A compact implementation of the canonical Data.Nat algebra. The first
 * word retains the ordinary Z/S tag. Only the canonical S accessor may
 * observe a predecessor; it materializes one compact value on demand.
 * Ordinary user-created Peano chains remain accepted at every boundary. */
#define CORE_NAT_COMPACT UINT32_C(0x4e415431)
typedef struct {
  CorePrimitiveAdt view;
  mpz_t magnitude;
} CoreNatural;

static CoreNatural *core_nat_new(void) {
  CoreNatural *natural = calloc(1, sizeof(*natural));
  if (!natural)
    abort();
  natural->view.padding = CORE_NAT_COMPACT;
  mpz_init(natural->magnitude);
  return natural;
}

static void core_nat_read(mpz_t result, const void *value) {
  const CorePrimitiveAdt *node = value;
  mpz_set_ui(result, 0);
  while (node) {
    if (node->tag == RT_OPAQUE) {
      node = rt_unbox_opaque((RuntimeValue *)node);
      continue;
    }
    if (node->tag == 0)
      return;
    if (node->padding == CORE_NAT_COMPACT) {
      mpz_add(result, result, ((const CoreNatural *)node)->magnitude);
      return;
    }
    if (node->tag != 1)
      abort();
    mpz_add_ui(result, result, 1);
    node = (const CorePrimitiveAdt *)node->fields[0];
  }
  abort();
}

static void *core_nat_finish(CoreNatural *natural) {
  natural->view.tag = mpz_sgn(natural->magnitude) != 0;
  return natural;
}

/* Byte offsets and loop counters repeatedly visit the same small naturals.
 * Publish immutable values lazily. Their lifetime must outlast the thread
 * that constructed them, just like ordinary compact naturals. */
enum { CORE_NAT_LIMIT = 8192 };

static void *core_nat_small(unsigned long n) {
#if defined(__GNUC__) || defined(__clang__)
  static CoreNatural *cache[CORE_NAT_LIMIT];
  CoreNatural *known = __atomic_load_n(&cache[n], __ATOMIC_ACQUIRE);
  if (known) return known;
#endif
  CoreNatural *fresh = core_nat_new();
  mpz_set_ui(fresh->magnitude, n);
  core_nat_finish(fresh);
#if defined(__GNUC__) || defined(__clang__)
  if (!__atomic_compare_exchange_n(&cache[n], &known, fresh, false,
                                   __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
    mpz_clear(fresh->magnitude);
    free(fresh);
    return known;
  }
#endif
  return fresh;
}

/* Return a sentinel for chains or large values. Never truncate a GMP limb. */
static unsigned long core_nat_index(const CorePrimitiveAdt *node) {
  if (!node) return CORE_NAT_LIMIT;
  if (node->tag == 0) return 0;
  if (node->tag != 1 || node->padding != CORE_NAT_COMPACT)
    return CORE_NAT_LIMIT;
  const CoreNatural *natural = (const CoreNatural *)node;
  return mpz_cmp_ui(natural->magnitude, CORE_NAT_LIMIT) < 0
      ? mpz_get_ui(natural->magnitude) : CORE_NAT_LIMIT;
}

void *rt_nat_from_literal(const char *text) {
  if (!text || !*text || *text == '-')
    abort();
  /* Decimal source constants dominate byte encoders. Stop accumulating
   * at the cache boundary and leave other spellings to the exact parser. */
  unsigned long n = 0;
  const char *digit = text;
  while (n < CORE_NAT_LIMIT && *digit >= '0' && *digit <= '9') {
    n = 10 * n + (unsigned long)(*digit - '0');
    ++digit;
  }
  if (!*digit && n < CORE_NAT_LIMIT) return core_nat_small(n);
  int radix = 10;
  if (text[0] == '0' && text[1]) {
    if (text[1] == 'x' || text[1] == 'X') radix = 16;
    if (text[1] == 'o' || text[1] == 'O') radix = 8;
    if (text[1] == 'b' || text[1] == 'B') radix = 2;
    if (radix != 10) text += 2;
  }
  CoreNatural *natural = core_nat_new();
  if (mpz_set_str(natural->magnitude, text, radix) != 0)
    abort();
  return core_nat_finish(natural);
}

void *rt_nat_from_int(int64_t value) {
  if (value < 0)
    return NULL;
  if (value < CORE_NAT_LIMIT) return core_nat_small((unsigned long)value);
  CoreNatural *natural = core_nat_new();
  uint64_t bits = (uint64_t)value;
  mpz_import(natural->magnitude, 1, 1, sizeof(bits), 0, 0, &bits);
  return core_nat_finish(natural);
}

void *rt_nat_successor(void *value) {
  unsigned long n = core_nat_index(value);
  if (n + 1 < CORE_NAT_LIMIT) return core_nat_small(n + 1);
  CoreNatural *natural = core_nat_new();
  core_nat_read(natural->magnitude, value);
  mpz_add_ui(natural->magnitude, natural->magnitude, 1);
  return core_nat_finish(natural);
}

void *rt_nat_predecessor(void *value) {
  CorePrimitiveAdt *node = value;
  if (!node || node->tag != 1)
    abort();
  if (node->padding != CORE_NAT_COMPACT)
    return (void *)node->fields[0];
  unsigned long n = core_nat_index(node);
  if (n > 0 && n < CORE_NAT_LIMIT) return core_nat_small(n - 1);
  CoreNatural *natural = core_nat_new();
  mpz_sub_ui(natural->magnitude, ((CoreNatural *)node)->magnitude, 1);
  return core_nat_finish(natural);
}

static void *core_nat_arithmetic(void *left, void *right, int operation) {
  unsigned long x = core_nat_index(left), y = core_nat_index(right);
  if (x < CORE_NAT_LIMIT && y < CORE_NAT_LIMIT) {
    unsigned long result = operation == 0 ? x + y :
                           operation == 1 ? (x > y ? x - y : 0) : x * y;
    if (result < CORE_NAT_LIMIT) return core_nat_small(result);
  }
  CoreNatural *natural = core_nat_new();
  mpz_t other;
  mpz_init(other);
  core_nat_read(natural->magnitude, left);
  core_nat_read(other, right);
  if (operation == 0) mpz_add(natural->magnitude, natural->magnitude, other);
  else if (operation == 1) {
    if (mpz_cmp(natural->magnitude, other) < 0)
      mpz_set_ui(natural->magnitude, 0);
    else mpz_sub(natural->magnitude, natural->magnitude, other);
  } else mpz_mul(natural->magnitude, natural->magnitude, other);
  mpz_clear(other);
  return core_nat_finish(natural);
}

void *rt_nat_add(void *a, void *b) { return core_nat_arithmetic(a, b, 0); }
void *rt_nat_sub(void *a, void *b) { return core_nat_arithmetic(a, b, 1); }
void *rt_nat_mul(void *a, void *b) { return core_nat_arithmetic(a, b, 2); }

static int core_nat_compare(void *a, void *b) {
  unsigned long x = core_nat_index(a), y = core_nat_index(b);
  if (x < CORE_NAT_LIMIT && y < CORE_NAT_LIMIT) return (x > y) - (x < y);
  mpz_t left, right;
  mpz_inits(left, right, NULL);
  core_nat_read(left, a);
  core_nat_read(right, b);
  int compared = mpz_cmp(left, right);
  mpz_clears(left, right, NULL);
  return compared;
}

int64_t rt_nat_equal(void *a, void *b) { return core_nat_compare(a, b) == 0; }
int64_t rt_nat_less(void *a, void *b) { return core_nat_compare(a, b) < 0; }
int64_t rt_nat_leq(void *a, void *b) { return core_nat_compare(a, b) <= 0; }

int64_t rt_nat_zero(void *value) {
  return value && ((CorePrimitiveAdt *)value)->tag == 0;
}

int64_t rt_nat_even(void *value) {
  mpz_t magnitude;
  mpz_init(magnitude);
  core_nat_read(magnitude, value);
  int64_t result = mpz_even_p(magnitude);
  mpz_clear(magnitude);
  return result;
}

int64_t rt_nat_to_int(void *value) {
  mpz_t magnitude;
  mpz_init(magnitude);
  core_nat_read(magnitude, value);
  mpz_fdiv_r_2exp(magnitude, magnitude, 64);
  uint64_t bits = 0;
  mpz_export(&bits, NULL, 1, sizeof(bits), 0, 0, magnitude);
  mpz_clear(magnitude);
  int64_t result;
  memcpy(&result, &bits, sizeof(result));
  return result;
}

static bool core_utf8_decode(const unsigned char *text, uint32_t *scalar,
                             size_t *width) {
  unsigned char first = text[0];
  if (first <= 0x7f) {
    *scalar = first;
    *width = 1;
    return true;
  }
  if (first >= 0xc2 && first <= 0xdf && (text[1] & 0xc0) == 0x80) {
    *scalar = ((uint32_t)(first & 0x1f) << 6) | (text[1] & 0x3f);
    *width = 2;
    return true;
  }
  if (first >= 0xe0 && first <= 0xef && text[1] && text[2] &&
      (text[1] & 0xc0) == 0x80 && (text[2] & 0xc0) == 0x80 &&
      !(first == 0xe0 && text[1] < 0xa0) &&
      !(first == 0xed && text[1] >= 0xa0)) {
    *scalar = ((uint32_t)(first & 0x0f) << 12) |
              ((uint32_t)(text[1] & 0x3f) << 6) | (text[2] & 0x3f);
    *width = 3;
    return true;
  }
  if (first >= 0xf0 && first <= 0xf4 && text[1] && text[2] && text[3] &&
      (text[1] & 0xc0) == 0x80 && (text[2] & 0xc0) == 0x80 &&
      (text[3] & 0xc0) == 0x80 && !(first == 0xf0 && text[1] < 0x90) &&
      !(first == 0xf4 && text[1] >= 0x90)) {
    *scalar = ((uint32_t)(first & 0x07) << 18) |
              ((uint32_t)(text[1] & 0x3f) << 12) |
              ((uint32_t)(text[2] & 0x3f) << 6) | (text[3] & 0x3f);
    *width = 4;
    return true;
  }
  return false;
}

static bool core_utf8_encode(uint32_t scalar, char bytes[4], size_t *width) {
  if (scalar <= 0x7f) {
    bytes[0] = (char)scalar;
    *width = 1;
  } else if (scalar <= 0x7ff) {
    bytes[0] = (char)(0xc0 | (scalar >> 6));
    bytes[1] = (char)(0x80 | (scalar & 0x3f));
    *width = 2;
  } else if (scalar <= 0xffff && !(scalar >= 0xd800 && scalar <= 0xdfff)) {
    bytes[0] = (char)(0xe0 | (scalar >> 12));
    bytes[1] = (char)(0x80 | ((scalar >> 6) & 0x3f));
    bytes[2] = (char)(0x80 | (scalar & 0x3f));
    *width = 3;
  } else if (scalar <= 0x10ffff) {
    bytes[0] = (char)(0xf0 | (scalar >> 18));
    bytes[1] = (char)(0x80 | ((scalar >> 12) & 0x3f));
    bytes[2] = (char)(0x80 | ((scalar >> 6) & 0x3f));
    bytes[3] = (char)(0x80 | (scalar & 0x3f));
    *width = 4;
  } else {
    return false;
  }
  return true;
}

static void *core_unicode_scalar(uint32_t scalar) {
  CorePrimitiveAdt *value = core_primitive_adt(0);
  if (value)
    value->fields[0] = scalar;
  return value;
}

static bool core_scalar_from_value(RuntimeValue *value, uint32_t *scalar) {
  if (!value)
    return false;
  if (value->type == RT_OPAQUE) {
    CorePrimitiveAdt *character = value->data.opaque_val;
    if (!character || character->tag != 0)
      return false;
    *scalar = (uint32_t)character->fields[0];
    return *scalar <= 0x10ffff && !(*scalar >= 0xd800 && *scalar <= 0xdfff);
  }
  if (value->type == RT_CHAR) {
    *scalar = (unsigned char)value->data.char_val;
    return true;
  }
  return false;
}

void *primStringUncons(const char *text) {
  if (!text)
    text = "";
  uint32_t scalar = 0;
  size_t width = 0;
  CorePrimitiveAdt *maybe = NULL;
  if (!text[0] ||
      !core_utf8_decode((const unsigned char *)text, &scalar, &width)) {
    return core_primitive_adt(0); /* Nothing */
  }

  CorePrimitiveAdt *pair = core_primitive_adt(0); /* SigmaPair */
  char *rest = strdup(text + width);
  void *character = core_unicode_scalar(scalar);
  maybe = core_primitive_adt(1); /* Just */
  if (!pair || !rest || !character || !maybe) {
    free(pair);
    free(rest);
    free(character);
    free(maybe);
    return NULL;
  }
  pair->fields[0] = (uintptr_t)character;
  pair->fields[1] = (uintptr_t)rest;
  maybe->fields[0] = (uintptr_t)pair;
  return maybe;
}

RuntimeList *primStringToList(const char *text) {
  RuntimeList *characters = rt_list_new();
  if (!characters || !text)
    return characters;
  const unsigned char *cursor = (const unsigned char *)text;
  RuntimeList *end = characters;
  while (*cursor) {
    uint32_t scalar = 0;
    size_t width = 0;
    if (!core_utf8_decode(cursor, &scalar, &width))
      break;
    void *character = core_unicode_scalar(scalar);
    if (!character)
      return characters;
    end = rt_list_append_end(end, rt_value_opaque(character));
    cursor += width;
  }
  return characters;
}

char *primStringFromList(RuntimeList *characters) {
  size_t capacity = 32;
  size_t length = 0;
  char *text = malloc(capacity);
  if (!text)
    return NULL;
  /* Core's generic collection ABI boxes list values, while direct runtime
   * callers pass RuntimeList*. Normalize both at this primitive boundary. */
  RuntimeList *list = rt_unbox_list((RuntimeValue *)characters);
  for (RuntimeList *cursor = list; cursor && !rt_list_is_empty_list(cursor);
       cursor = rt_list_cdr(cursor)) {
    uint32_t scalar = 0;
    size_t width = 0;
    char bytes[4];
    if (!core_scalar_from_value(rt_list_car(cursor), &scalar) ||
        !core_utf8_encode(scalar, bytes, &width)) {
      free(text);
      return NULL;
    }
    if (length + width + 1 > capacity) {
      size_t next_capacity = capacity;
      while (next_capacity < length + width + 1)
        next_capacity *= 2;
      char *next = realloc(text, next_capacity);
      if (!next) {
        free(text);
        return NULL;
      }
      text = next;
      capacity = next_capacity;
    }
    memcpy(text + length, bytes, width);
    length += width;
  }
  text[length] = '\0';
  return text;
}

char *primStringAppend(const char *left, const char *right) {
  return rt_string_concat(left, right);
}

int primStringEquality(const char *left, const char *right) {
  return strcmp(left ? left : "", right ? right : "") == 0;
}

int primFloatInequality(double left, double right) { return left != right; }

int primFloatEquality(double left, double right) { return left == right; }

int primFloatLess(double left, double right) { return left < right; }

int primFloatIsInfinite(double value) { return isinf(value); }

int primFloatIsNaN(double value) { return isnan(value); }

int primFloatIsNegativeZero(double value) {
  return value == 0.0 && signbit(value);
}

int primFloatIsSafeInteger(double value) {
  return isfinite(value) && trunc(value) == value &&
         fabs(value) <= 9007199254740991.0;
}

double primFloatPlus(double left, double right) { return left + right; }

double primFloatMinus(double left, double right) { return left - right; }

double primFloatTimes(double left, double right) { return left * right; }

double primFloatDiv(double left, double right) { return left / right; }

double primFloatPow(double left, double right) { return pow(left, right); }

double primFloatNegate(double value) { return -value; }

double primFloatSqrt(double value) { return sqrt(value); }

double primFloatExp(double value) { return exp(value); }

double primFloatLog(double value) { return log(value); }

double primFloatSin(double value) { return sin(value); }

double primFloatCos(double value) { return cos(value); }

double primFloatTan(double value) { return tan(value); }

double primFloatASin(double value) { return asin(value); }

double primFloatACos(double value) { return acos(value); }

double primFloatATan(double value) { return atan(value); }

double primFloatATan2(double y, double x) { return atan2(y, x); }

double primFloatSinh(double value) { return sinh(value); }

double primFloatCosh(double value) { return cosh(value); }

double primFloatTanh(double value) { return tanh(value); }

double primFloatASinh(double value) { return asinh(value); }

double primFloatACosh(double value) { return acosh(value); }

double primFloatATanh(double value) { return atanh(value); }

static uint32_t core_scalar_payload(void *character) {
  CorePrimitiveAdt *value = character;
  return value && value->tag == 0 ? (uint32_t)value->fields[0] : 0xfffd;
}

void *Builtin_Char__primByteCharToNat(uint8_t character) {
  return rt_nat_from_int((int64_t)character);
}

void *primByteCharToNat(uint8_t character) {
  return Builtin_Char__primByteCharToNat(character);
}

void *primNonnegativeIntToNat(int64_t value) { return rt_nat_from_int(value); }

/* Builtin.Char.Char is represented by the one-field UnicodeScalar ADT.
 * Codegen stores the tag in the first word and its Int payload at byte 8. */
int primCharEquality(const void *left, const void *right) {
  if (!left || !right)
    return left == right;
  int64_t left_scalar;
  int64_t right_scalar;
  const size_t payload_offset = sizeof(uint64_t);
  memcpy(&left_scalar, (const unsigned char *)left + payload_offset,
         sizeof(left_scalar));
  memcpy(&right_scalar, (const unsigned char *)right + payload_offset,
         sizeof(right_scalar));
  return left_scalar == right_scalar;
}

RuntimeValue *primWord64ToNat(RuntimeValue *word_value) {
  uint64_t word = (uint64_t)rt_unbox_int(word_value);
  CoreNatural *natural = core_nat_new();
  mpz_import(natural->magnitude, 1, 1, sizeof(word), 0, 0, &word);
  return rt_value_opaque(core_nat_finish(natural));
}

RuntimeValue *primWord64FromNat(void *natural) {
  CorePrimitiveAdt *current = natural;
  if (current && current->tag == RT_OPAQUE)
    current = rt_unbox_opaque((RuntimeValue *)current);
  return rt_value_int(current ? rt_nat_to_int(current) : 0);
}

static char *core_quote_text(const char *text, char quote) {
  size_t length = text ? strlen(text) : 0;
  char *result = malloc(length * 2 + 3);
  if (!result)
    return NULL;
  size_t out = 0;
  result[out++] = quote;
  for (size_t i = 0; i < length; i++) {
    unsigned char byte = (unsigned char)text[i];
    if (byte == (unsigned char)quote || byte == '\\') {
      result[out++] = '\\';
      result[out++] = (char)byte;
    } else if (byte == '\n' || byte == '\r' || byte == '\t') {
      result[out++] = '\\';
      result[out++] = byte == '\n' ? 'n' : byte == '\r' ? 'r' : 't';
    } else {
      result[out++] = (char)byte;
    }
  }
  result[out++] = quote;
  result[out] = '\0';
  return result;
}

char *primShowChar(void *character) {
  uint32_t scalar = core_scalar_payload(character);
  char bytes[4];
  size_t width = 0;
  if (scalar == '\n')
    return strdup("'\\n'");
  if (scalar == '\r')
    return strdup("'\\r'");
  if (scalar == '\t')
    return strdup("'\\t'");
  if (scalar == '\\')
    return strdup("'\\\\'");
  if (scalar == '\'')
    return strdup("'\\''");
  if (!core_utf8_encode(scalar, bytes, &width))
    return strdup("'�'");
  char *result = malloc(width + 3);
  if (!result)
    return NULL;
  result[0] = '\'';
  memcpy(result + 1, bytes, width);
  result[width + 1] = '\'';
  result[width + 2] = '\0';
  return result;
}

char *primShowString(const char *text) {
  return core_quote_text(text ? text : "", '"');
}

char *primShowNat(void *natural) {
  if (!natural)
    return NULL;
  mpz_t magnitude;
  mpz_init(magnitude);
  core_nat_read(magnitude, natural);
  char *text = mpz_get_str(NULL, 10, magnitude);
  mpz_clear(magnitude);
  return text;
}

char *primShowInteger(void *integer) {
  CorePrimitiveAdt *value = integer;
  if (!value || value->tag > 1)
    return NULL;

  if (!value->fields[0])
    return NULL;
  mpz_t magnitude;
  mpz_init(magnitude);
  core_nat_read(magnitude, (void *)value->fields[0]);
  if (value->tag == 1) {
    mpz_add_ui(magnitude, magnitude, 1);
    mpz_neg(magnitude, magnitude);
  }
  char *result = mpz_get_str(NULL, 10, magnitude);
  mpz_clear(magnitude);
  return result;
}

void *rt_arr_concat(void *d1, int64_t l1, void *d2, int64_t l2,
                    int64_t elem_size) {
  if (l1 <= 0 && l2 <= 0)
    return NULL;
  void *result = calloc(l1 + l2, elem_size);
  if (l1 > 0 && d1)
    memcpy(result, d1, l1 * elem_size);
  if (l2 > 0 && d2)
    memcpy((char *)result + (l1 * elem_size), d2, l2 * elem_size);
  return result;
}

RuntimeValue *rt_coll_wrap(RuntimeValue *coll, RuntimeValue *item) {
  if (!coll)
    return rt_value_list(rt_list_cons(item, rt_list_empty()));
  if (coll->type == RT_STRING) {
    char buf[2] = {(char)rt_unbox_char(item), '\0'};
    return rt_value_string(buf);
  }
  if (coll->type == RT_ARRAY) {
    RuntimeValue *arr = rt_value_array(1);
    rt_array_set(arr, 0, item);
    return arr;
  }
  return rt_value_list(rt_list_cons(item, rt_list_empty()));
}

RuntimeValue *rt_coll_empty(RuntimeValue *coll) {
  if (!coll)
    return rt_value_list(rt_list_empty());
  if ((uintptr_t)coll >= 0x10000) {
    int _tag = (int)coll->type;
    if (_tag < 0 || _tag >= RT_VALUE_TYPE_COUNT)
      return rt_value_list(rt_list_empty());
  }
  if (coll->type == RT_STRING)
    return rt_value_string("");
  if (coll->type == RT_ARRAY)
    return rt_value_array(0);
  return rt_value_list(rt_list_empty());
}

int rt_coll_is_empty(RuntimeValue *coll) {
  if (!coll)
    return 1;
  if ((uintptr_t)coll >= 0x10000) {
    int tag = (int)coll->type;
    if (tag < 0 || tag >= RT_VALUE_TYPE_COUNT)
      return rt_list_is_empty_list((RuntimeList *)coll);
  }
  if (coll->type == RT_STRING)
    return coll->data.string_val[0] == '\0';
  if (coll->type == RT_ARRAY)
    return coll->data.array_val.length == 0;
  if (coll->type == RT_LIST)
    return rt_list_is_empty_list(coll->data.list_val);
  return 1;
}

RuntimeValue *rt_coll_lazy_cons(RuntimeValue *head, RuntimeThunk *tail_thunk) {
  /* Force the tail immediately so we can inspect its type and dispatch
   * to the correct collection concat, preserving String and Array types. */
  RuntimeValue *tail = rt_force(tail_thunk);
  return rt_coll_concat(head, tail);
}

/* Values that reach a collection primitive without a tag. Foreign functions
 * such as primStringToList return a bare RuntimeList, whose first word is the
 * address of a cell. A String instance's `mempty` is a bare "". */
static bool rt_is_untagged(const RuntimeValue *value) {
  int tag = (int)value->type;
  return tag < 0 || tag >= RT_VALUE_TYPE_COUNT;
}

static bool rt_is_bare_list(const RuntimeValue *value) {
  if (!rt_is_untagged(value) || (uintptr_t)value % sizeof(void *) != 0)
    return false;
  uintptr_t cell = (uintptr_t)((const RuntimeList *)value)->cell;
  return cell >= 0x10000 && cell >> 47 == 0 && cell % sizeof(void *) == 0;
}

static bool rt_is_bare_empty_text(const RuntimeValue *value) {
  return rt_is_untagged(value) && !rt_is_bare_list(value) &&
         *(const char *)value == '\0';
}

/* The elements of LIST followed by TAIL, which is shared: `append' of the
 * editor dialect. */
RuntimeValue *rt_lisp_append(RuntimeValue *list, RuntimeValue *tail) {
  if (list && rt_is_bare_list(list))
    list = rt_value_list((RuntimeList *)list);
  if (tail && rt_is_bare_list(tail))
    tail = rt_value_list((RuntimeList *)tail);
  if (!tail)
    tail = rt_value_nil();
  if (!list || list->type == RT_NIL)
    return tail;
  if (list->type != RT_LIST)
    return rt_coll_concat(list, tail);

  RuntimeValue *local[64];
  RuntimeValue **heads = local;
  size_t count = 0, capacity = sizeof(local) / sizeof(local[0]);
  for (RuntimeList *at = list->data.list_val; !rt_list_is_empty_list(at);
       at = rt_list_cdr(at)) {
    if (count == capacity) {
      RuntimeValue **grown = malloc(capacity * 2 * sizeof(*grown));
      if (!grown)
        break;
      memcpy(grown, heads, count * sizeof(*grown));
      if (heads != local)
        free(heads);
      heads = grown;
      capacity *= 2;
    }
    heads[count++] = rt_list_car(at);
  }
  RuntimeValue *result = tail;
  while (count)
    result = rt_value_cons(heads[--count], result);
  if (heads != local)
    free(heads);
  return result;
}

RuntimeValue *rt_coll_concat(RuntimeValue *a, RuntimeValue *b) {
  if (!a)
    return b;
  if (!b)
    return a;
  if (rt_is_bare_empty_text(a))
    return b;
  if (rt_is_bare_empty_text(b))
    return a;
  if (rt_is_bare_list(a))
    a = rt_value_list((RuntimeList *)a);
  if (rt_is_bare_list(b))
    b = rt_value_list((RuntimeList *)b);

  /* Coerce RT_CHAR to single-char RT_STRING */
  if (a->type == RT_CHAR) {
    char buf[2] = {a->data.char_val, '\0'};
    a = rt_value_string(buf);
  }
  if (b->type == RT_CHAR) {
    char buf[2] = {b->data.char_val, '\0'};
    b = rt_value_string(buf);
  }

  /* String + String */
  if (a->type == RT_STRING && b->type == RT_STRING) {
    char *s = rt_string_concat(a->data.string_val, b->data.string_val);
    RuntimeValue *v = rt_value_string(s);
    free(s);
    return v;
  }

  /* Mixed List/Array operands are both collections: join their elements.
   * Coercing either one to a single element would nest it, and a nested
   * RT_LIST box is indistinguishable from a native ADT with that tag. The
   * result stays a List so a lazy operand is never forced here.
   * Consing a collection-valued element belongs to rt_coll_prepend. */
  if ((a->type == RT_LIST && b->type == RT_ARRAY) ||
      (a->type == RT_ARRAY && b->type == RT_LIST))
    return rt_value_list(
        _rt_list_append_lists_raw(rt_unbox_list(a), rt_unbox_list(b)));

  /* Array context: join arrays, or push a scalar onto an array */
  if (a->type == RT_ARRAY || b->type == RT_ARRAY) {
    /* Coerce non-array side to single-element array */
    RuntimeValue *av = a, *bv = b;
    if (a->type != RT_ARRAY) {
      av = rt_value_array(1);
      av->data.array_val.elements[0] = a;
    }
    if (b->type != RT_ARRAY) {
      bv = rt_value_array(1);
      bv->data.array_val.elements[0] = b;
    }
    size_t la = av->data.array_val.length;
    size_t lb = bv->data.array_val.length;
    RuntimeValue *v = rt_value_array(la + lb);
    for (size_t i = 0; i < la; i++)
      v->data.array_val.elements[i] = av->data.array_val.elements[i];
    for (size_t i = 0; i < lb; i++)
      v->data.array_val.elements[la + i] = bv->data.array_val.elements[i];
    return v;
  }

  /* List fallback: coerce scalars to single-element lists.
   * BUT: if the right side is an Array or String, preserve that type
   * so prepending a single element doesn't silently downcast to List. */

  /* Scalar ++ Array → Array */
  if (b->type == RT_ARRAY) {
    size_t lb = b->data.array_val.length;
    RuntimeValue *v = rt_value_array(1 + lb);
    v->data.array_val.elements[0] = a;
    for (size_t i = 0; i < lb; i++)
      v->data.array_val.elements[1 + i] = b->data.array_val.elements[i];
    return v;
  }

  /* Scalar ++ String → String: a must be RT_CHAR */
  if (b->type == RT_STRING) {
    char prefix[2] = {
        (a->type == RT_CHAR) ? a->data.char_val : (char)rt_unbox_int(a), '\0'};
    char *s = rt_string_concat(prefix, b->data.string_val);
    RuntimeValue *v = rt_value_string(s);
    free(s);
    return v;
  }

  /* Scalar ++ List → lazy cons */
  if (a->type != RT_LIST && b->type == RT_LIST)
    return rt_value_list(rt_list_cons(a, b->data.list_val));

  /* List ++ List → lazy append */
  if (a->type == RT_LIST && b->type == RT_LIST)
    return rt_value_list(
        _rt_list_append_lists_raw(a->data.list_val, b->data.list_val));

  /* List fallback: coerce scalars to single-element lists */
  RuntimeList *la_list, *lb_list;

  if (a->type == RT_LIST) {
    la_list = a->data.list_val;
  } else {
    la_list = heap_list_wrapper();
    la_list->cell = NULL;
    rt_list_append(la_list, a);
  }

  if (b->type == RT_LIST) {
    lb_list = b->data.list_val;
  } else {
    lb_list = heap_list_wrapper();
    lb_list->cell = NULL;
    rt_list_append(lb_list, b);
  }

  return rt_value_list(_rt_list_append_lists_raw(la_list, lb_list));
}

RuntimeValue *rt_coll_prepend(RuntimeValue *item, RuntimeValue *coll) {
  if (!coll)
    return rt_value_list(rt_list_cons(item, rt_list_empty()));

  /* An empty bare list reads as RT_INT, which is no collection either. */
  if (rt_is_bare_list(coll) || coll->type == RT_INT)
    return rt_value_list(rt_list_cons(item, (RuntimeList *)coll));

  if (coll->type == RT_LIST)
    return rt_value_list(rt_list_cons(item, coll->data.list_val));

  if (coll->type == RT_ARRAY) {
    size_t length = coll->data.array_val.length;
    RuntimeValue *result = rt_value_array(length + 1);
    rt_array_set(result, 0, item);
    for (size_t i = 0; i < length; i++)
      rt_array_set(result, i + 1, coll->data.array_val.elements[i]);
    return result;
  }

  if (coll->type == RT_STRING && item && item->type == RT_CHAR)
    return rt_coll_concat(item, coll);

  return rt_coll_concat(item, coll);
}

RuntimeValue *rt_coll_drop(RuntimeValue *coll, int64_t n) {
  if (!coll)
    return rt_value_list(rt_list_empty());
  if (n < 0)
    n = 0;
  if ((uintptr_t)coll >= 0x10000) {
    int _tag = (int)coll->type;
    if (_tag < 0 || _tag >= RT_VALUE_TYPE_COUNT)
      return rt_value_list(rt_list_drop((RuntimeList *)coll, n));
  }
  if (coll->type == RT_STRING) {
    int64_t len = strlen(coll->data.string_val);
    if (n >= len)
      return rt_value_string("");
    return rt_value_string(coll->data.string_val + n);
  }
  if (coll->type == RT_ARRAY) {
    int64_t len = coll->data.array_val.length;
    if (n >= len)
      return rt_value_array(0);
    size_t new_len = len - n;
    RuntimeValue *v = rt_value_array(new_len);
    for (size_t i = 0; i < new_len; i++)
      v->data.array_val.elements[i] = coll->data.array_val.elements[n + i];
    return v;
  }
  return rt_value_list(rt_list_drop(rt_unbox_list(coll), n));
}

int64_t rt_coll_count(RuntimeValue *coll) {
  if (!coll)
    return 0;
  if ((uintptr_t)coll >= 0x10000) {
    int tag = (int)coll->type;
    if (tag < 0 || tag >= RT_VALUE_TYPE_COUNT)
      return rt_list_length((RuntimeList *)coll);
  }
  if (coll->type == RT_STRING)
    return strlen(coll->data.string_val);
  if (coll->type == RT_ARRAY)
    return coll->data.array_val.length;
  if (coll->type == RT_MAP)
    return rt_map_count(coll->data.map_val);
  if (coll->type == RT_SET)
    return rt_set_count(coll->data.set_val);
  if (coll->type == RT_LIST)
    return rt_list_length(coll->data.list_val);
  return 0;
}

/* Sequence methods are compiled against the raw list representation, while
 * the collection primitives normally receive a boxed RuntimeValue.  Normalize
 * those raw pointers at the ABI boundary before inspecting their type tag. */
static RuntimeValue *rt_coll_box_raw_list(RuntimeValue *value,
                                          RuntimeValue *storage) {
  if (!value)
    return value;
  if ((uintptr_t)value >= 0x10000) {
    int tag = (int)value->type;
    /* An empty raw RuntimeList has a NULL first field, which reads as
     * RT_NIL.  Sequence's raw-list ABI still needs that pointer boxed. */
    /* Empty raw lists (and the empty C-string representation passed by
     * generic String collection methods) begin with a NULL word.  A NULL
     * first field is not a valid boxed RuntimeValue payload, so normalize
     * it before treating the pointer as a value. */
    if (*(void **)value == NULL || tag == RT_NIL || tag < 0 ||
        tag >= RT_VALUE_TYPE_COUNT) {
      storage->type = RT_LIST;
      storage->data.list_val = (RuntimeList *)value;
      return storage;
    }
  }
  return value;
}

/* Linkable form of Sequence's private cardinality primitive. Codegen may
 * specialize literal calls, while separately compiled core modules use this
 * stable representation-level ABI. */
int64_t __rt_count(RuntimeValue *coll) { return rt_coll_count(coll); }

bool __rt_set_singleton(RuntimeValue *set) {
  return set && set->type == RT_SET && rt_set_count(set->data.set_val) == 1;
}

int rt_coll_contains(RuntimeValue *coll, RuntimeValue *value) {
  RuntimeValue coll_storage;
  coll = rt_coll_box_raw_list(coll, &coll_storage);
  if (!coll)
    return 0;
  if (coll->type == RT_SET)
    return rt_set_contains(coll->data.set_val, value);
  if (coll->type == RT_MAP)
    return rt_map_contains(coll->data.map_val, value);
  if (coll->type == RT_ARRAY) {
    for (size_t i = 0; i < coll->data.array_val.length; i++)
      if (rt_equal_p(coll->data.array_val.elements[i], value))
        return 1;
    return 0;
  }
  if (coll->type == RT_LIST) {
    RuntimeList *xs = coll->data.list_val;
    RuntimeValue *first = rt_list_is_empty_list(xs) ? NULL : rt_list_car(xs);
    /* Erased strings can cross the collection ABI as character lists.
     * Keep substring semantics only for that representation; a list of
     * strings must compare each complete string as an element. An empty
     * erased string has no first-character tag, so an empty string needle
     * still identifies it through the substring identity law. */
    if (value && value->type == RT_STRING &&
        (!first || first->type == RT_CHAR)) {
      size_t needle_len = strlen(value->data.string_val);
      size_t hay_len = (size_t)rt_list_length(xs);
      if (needle_len == 0)
        return 1;
      if (needle_len > hay_len)
        return 0;
      for (size_t i = 0; i + needle_len <= hay_len; i++) {
        bool match = true;
        for (size_t j = 0; j < needle_len; j++) {
          RuntimeValue *item = rt_list_nth(xs, (int64_t)(i + j));
          if (!item || item->type != RT_CHAR ||
              item->data.char_val != value->data.string_val[j]) {
            match = false;
            break;
          }
        }
        if (match)
          return 1;
      }
      return 0;
    }
    while (!rt_list_is_empty_list(xs)) {
      if (rt_equal_p(rt_list_car(xs), value))
        return 1;
      xs = rt_list_cdr(xs);
    }
    return 0;
  }
  if (coll->type == RT_STRING && value && value->type == RT_STRING)
    return strstr(coll->data.string_val, value->data.string_val) != NULL;
  if (coll->type == RT_STRING && value && value->type == RT_CHAR)
    return strchr(coll->data.string_val, value->data.char_val) != NULL;
  return 0;
}

static RuntimeValue *rt_coll_nth_value(RuntimeValue *coll, size_t index) {
  if (!coll)
    return NULL;
  if (coll->type == RT_ARRAY)
    return index < coll->data.array_val.length
               ? coll->data.array_val.elements[index]
               : NULL;
  if (coll->type == RT_LIST)
    return rt_list_nth(coll->data.list_val, (int64_t)index);
  if (coll->type == RT_STRING) {
    size_t length = strlen(coll->data.string_val);
    return index < length ? rt_value_char(coll->data.string_val[index]) : NULL;
  }
  if (index == 0)
    return coll;
  return NULL;
}

static int rt_coll_affix(RuntimeValue *coll, RuntimeValue *affix, int at_end) {
  RuntimeValue coll_storage, affix_storage;
  coll = rt_coll_box_raw_list(coll, &coll_storage);
  affix = rt_coll_box_raw_list(affix, &affix_storage);
  int64_t coll_count = rt_coll_count(coll);
  int64_t affix_count = rt_coll_count(affix);
  if (affix && affix_count == 0 && affix->type != RT_LIST &&
      affix->type != RT_ARRAY && affix->type != RT_STRING)
    affix_count = 1;
  if (coll_count < affix_count)
    return 0;
  size_t offset = at_end ? (size_t)(coll_count - affix_count) : 0;
  for (size_t i = 0; i < (size_t)affix_count; i++) {
    RuntimeValue *left = rt_coll_nth_value(coll, offset + i);
    RuntimeValue *right = rt_coll_nth_value(affix, i);
    if (!left || !right || !rt_equal_p(left, right))
      return 0;
  }
  return 1;
}

int rt_coll_starts_with(RuntimeValue *coll, RuntimeValue *prefix) {
  return rt_coll_affix(coll, prefix, 0);
}

int rt_coll_ends_with(RuntimeValue *coll, RuntimeValue *suffix) {
  return rt_coll_affix(coll, suffix, 1);
}

RuntimeList *rt_list_drop(RuntimeList *list, int64_t n) {
  RuntimeList *cur = list;
  for (int64_t i = 0; i < n && !rt_list_is_empty_list(cur); i++)
    cur = rt_list_cdr(cur);
  return cur;
}

/// Map

#define MAP_INITIAL_CAP 8
#define MAP_LOAD_NUM 7
#define MAP_LOAD_DEN 10

static RuntimeMapEntry MAP_TOMBSTONE_ENTRY = {NULL, NULL};
#define MAP_TOMBSTONE (&MAP_TOMBSTONE_ENTRY)

static RuntimeMap *map_alloc(size_t cap) {
  RuntimeMap *m = malloc(sizeof(RuntimeMap));
  m->buckets = calloc(cap, sizeof(RuntimeMapEntry));
  m->capacity = cap;
  m->count = 0;
  m->tombstones = 0;
  m->kept = false;
  return m;
}

static size_t map_probe(RuntimeMap *m, RuntimeValue *key) {
  uint64_t h = rt_hash_value(key);
  size_t mask = m->capacity - 1;
  return (size_t)(h & mask);
}

static void map_insert_noresize(RuntimeMap *m, RuntimeValue *key,
                                RuntimeValue *val) {
  size_t mask = m->capacity - 1;
  size_t idx = map_probe(m, key);
  size_t first_tomb = SIZE_MAX;

  for (size_t i = 0; i < m->capacity; i++) {
    size_t slot = (idx + i) & mask;
    RuntimeMapEntry *e = &m->buckets[slot];

    if (!e->key) {
      size_t write = (first_tomb != SIZE_MAX) ? first_tomb : slot;
      m->buckets[write].key = key;
      m->buckets[write].val = val;
      m->count++;
      if (first_tomb != SIZE_MAX)
        m->tombstones--;
      return;
    }
    if (e == MAP_TOMBSTONE) {
      if (first_tomb == SIZE_MAX)
        first_tomb = slot;
      continue;
    }
    if (rt_equal_p(e->key, key)) {
      e->val = val; /* update existing */
      return;
    }
  }
  if (first_tomb != SIZE_MAX) {
    m->buckets[first_tomb].key = key;
    m->buckets[first_tomb].val = val;
    m->count++;
    m->tombstones--;
  }
}

static void map_resize(RuntimeMap *m) {
  size_t new_cap = m->capacity * 2;
  RuntimeMapEntry *old = m->buckets;
  size_t old_cap = m->capacity;

  m->buckets = calloc(new_cap, sizeof(RuntimeMapEntry));
  m->capacity = new_cap;
  m->count = 0;
  m->tombstones = 0;

  for (size_t i = 0; i < old_cap; i++) {
    RuntimeMapEntry *e = &old[i];
    if (e->key && e != MAP_TOMBSTONE)
      map_insert_noresize(m, e->key, e->val);
  }
  free(old);
}

static RuntimeMap *map_insert(RuntimeMap *m, RuntimeValue *key,
                              RuntimeValue *val) {
  if (!key || key->type == RT_NIL)
    return m;
  if ((m->count + m->tombstones + 1) * MAP_LOAD_DEN >=
      m->capacity * MAP_LOAD_NUM)
    map_resize(m);
  map_insert_noresize(m, key, val);
  return m;
}

static RuntimeMap *map_remove(RuntimeMap *m, RuntimeValue *key) {
  if (!m || !key)
    return m;
  size_t mask = m->capacity - 1;
  size_t idx = map_probe(m, key);

  for (size_t i = 0; i < m->capacity; i++) {
    size_t slot = (idx + i) & mask;
    RuntimeMapEntry *e = &m->buckets[slot];
    if (!e->key)
      return m;
    if (e == MAP_TOMBSTONE)
      continue;
    if (rt_equal_p(e->key, key)) {
      e->key = MAP_TOMBSTONE->key;
      e->val = MAP_TOMBSTONE->val;
      m->buckets[slot] = *MAP_TOMBSTONE;
      m->count--;
      m->tombstones++;
      return m;
    }
  }
  return m;
}

static RuntimeMap *map_copy(RuntimeMap *m) {
  RuntimeMap *copy = map_alloc(m->capacity);
  for (size_t i = 0; i < m->capacity; i++) {
    RuntimeMapEntry *e = &m->buckets[i];
    if (e->key && e != MAP_TOMBSTONE)
      map_insert_noresize(copy, e->key, e->val);
  }
  return copy;
}

RuntimeMap *rt_map_new(void) { return map_alloc(MAP_INITIAL_CAP); }

RuntimeMap *rt_map_assoc(RuntimeMap *m, RuntimeValue *key, RuntimeValue *val) {
  RuntimeMap *copy = map_copy(m);
  return map_insert(copy, key, val);
}

RuntimeMap *rt_map_assoc_mut(RuntimeMap *m, RuntimeValue *key,
                             RuntimeValue *val) {
  if (m && m->kept) {
    key = rt_survive(key);
    val = rt_survive(val);
  }
  return map_insert(m, key, val);
}

RuntimeMap *rt_map_dissoc(RuntimeMap *m, RuntimeValue *key) {
  if (!rt_map_contains(m, key))
    return m;
  return map_remove(map_copy(m), key);
}

RuntimeMap *rt_map_dissoc_mut(RuntimeMap *m, RuntimeValue *key) {
  return map_remove(m, key);
}

RuntimeValue *rt_map_get(RuntimeMap *m, RuntimeValue *key,
                         RuntimeValue *default_val) {
  if (!m || !key)
    return default_val ? default_val : rt_value_nil();
  size_t mask = m->capacity - 1;
  size_t idx = map_probe(m, key);

  for (size_t i = 0; i < m->capacity; i++) {
    size_t slot = (idx + i) & mask;
    RuntimeMapEntry *e = &m->buckets[slot];
    if (!e->key)
      return default_val ? default_val : rt_value_nil();
    if (e == MAP_TOMBSTONE)
      continue;
    if (rt_equal_p(e->key, key))
      return e->val;
  }
  return default_val ? default_val : rt_value_nil();
}

int rt_map_contains(RuntimeMap *m, RuntimeValue *key) {
  if (!m || !key)
    return 0;
  size_t mask = m->capacity - 1;
  size_t idx = map_probe(m, key);

  for (size_t i = 0; i < m->capacity; i++) {
    size_t slot = (idx + i) & mask;
    RuntimeMapEntry *e = &m->buckets[slot];
    if (!e->key)
      return 0;
    if (e == MAP_TOMBSTONE)
      continue;
    if (rt_equal_p(e->key, key))
      return 1;
  }
  return 0;
}

RuntimeValue *rt_map_find(RuntimeMap *m, RuntimeValue *key) {
  if (!m || !key)
    return rt_value_nil();
  size_t mask = m->capacity - 1;
  size_t idx = map_probe(m, key);
  for (size_t i = 0; i < m->capacity; i++) {
    size_t slot = (idx + i) & mask;
    RuntimeMapEntry *e = &m->buckets[slot];
    if (!e->key)
      return rt_value_nil();
    if (e == MAP_TOMBSTONE)
      continue;
    if (rt_equal_p(e->key, key)) {
      RuntimeList *pair = heap_list_wrapper();
      pair->cell = NULL;
      rt_list_append(pair, e->key);
      rt_list_append(pair, e->val);
      RuntimeValue *v = heap_value();
      v->type = RT_LIST;
      v->data.list_val = pair;
      return v;
    }
  }
  return rt_value_nil();
}

int64_t rt_map_count(RuntimeMap *m) { return m ? (int64_t)m->count : 0; }

RuntimeList *rt_map_keys(RuntimeMap *m) {
  RuntimeList *out = heap_list_wrapper();
  out->cell = NULL;
  if (!m)
    return out;
  RuntimeList *end = out;
  for (size_t i = 0; i < m->capacity; i++) {
    RuntimeMapEntry *e = &m->buckets[i];
    if (e->key && e != MAP_TOMBSTONE)
      end = rt_list_append_end(end, e->key);
  }
  return out;
}

RuntimeList *rt_map_vals(RuntimeMap *m) {
  RuntimeList *out = heap_list_wrapper();
  out->cell = NULL;
  if (!m)
    return out;
  RuntimeList *end = out;
  for (size_t i = 0; i < m->capacity; i++) {
    RuntimeMapEntry *e = &m->buckets[i];
    if (e->key && e != MAP_TOMBSTONE)
      end = rt_list_append_end(end, e->val);
  }
  return out;
}

RuntimeMap *rt_map_merge(RuntimeMap *a, RuntimeMap *b) {
  RuntimeMap *out = map_copy(a);
  for (size_t i = 0; i < b->capacity; i++) {
    RuntimeMapEntry *e = &b->buckets[i];
    if (e->key && e != MAP_TOMBSTONE)
      map_insert(out, e->key, e->val);
  }
  return out;
}

RuntimeMap *rt_map_merge_with(RuntimeMap *a, RuntimeMap *b,
                              RuntimeValue *(*fn)(RuntimeValue *,
                                                  RuntimeValue *)) {
  RuntimeMap *out = map_copy(a);
  for (size_t i = 0; i < b->capacity; i++) {
    RuntimeMapEntry *e = &b->buckets[i];
    if (!e->key || e == MAP_TOMBSTONE)
      continue;
    RuntimeValue *existing = rt_map_get(out, e->key, NULL);
    if (existing && existing->type != RT_NIL)
      map_insert(out, e->key, fn(existing, e->val));
    else
      map_insert(out, e->key, e->val);
  }
  return out;
}

int rt_map_equal(RuntimeMap *a, RuntimeMap *b) {
  if (!a && !b)
    return 1;
  if (!a || !b)
    return 0;
  if (a->count != b->count)
    return 0;
  for (size_t i = 0; i < a->capacity; i++) {
    RuntimeMapEntry *e = &a->buckets[i];
    if (!e->key || e == MAP_TOMBSTONE)
      continue;
    RuntimeValue *bval = rt_map_get(b, e->key, NULL);
    if (!bval || bval->type == RT_NIL)
      return 0;
    if (!rt_equal_p(e->val, bval))
      return 0;
  }
  return 1;
}

void rt_map_free(RuntimeMap *m) {
  if (!m)
    return;
  free(m->buckets);
  free(m);
}

RuntimeValue *rt_value_map(RuntimeMap *m) {
  RuntimeValue *v = heap_value();
  v->type = RT_MAP;
  v->data.map_val = m;
  return v;
}

RuntimeMap *rt_unbox_map(RuntimeValue *v) {
  if (!v || v->type != RT_MAP)
    return rt_map_new();
  return v->data.map_val;
}

/// Set — heap-allocated open-addressing hash set

// Sentinel: a static TOMBSTONE pointer marks deleted slots.
// Load factor threshold: 0.7 (count + tombstones).
// Capacity is always a power of two so slot = hash & (cap-1).

#define SET_INITIAL_CAP 8
#define SET_LOAD_NUM 7
#define SET_LOAD_DEN 10

static RuntimeValue _tombstone_val = {.type = RT_NIL};
static RuntimeValue *TOMBSTONE = &_tombstone_val;

static uint64_t fnv1a(const char *s) {
  uint64_t h = 14695981039346656037ULL;
  for (; *s; s++) {
    h ^= (uint8_t)*s;
    h *= 1099511628211ULL;
  }
  return h;
}

static uint64_t rt_hash_value(RuntimeValue *v) {
  if (!v || v->type == RT_NIL)
    return 0;

  switch (v->type) {

  case RT_INT:
  case RT_BOOL:
    return (uint64_t)v->data.int_val * 2654435761ULL;

  case RT_FLOAT: {
    uint64_t bits;
    memcpy(&bits, &v->data.float_val, sizeof(bits));
    return bits * 2654435761ULL;
  }

  case RT_CHAR:
    return (uint64_t)(unsigned char)v->data.char_val * 2654435761ULL;

  case RT_STRING:
    return fnv1a(v->data.string_val);

  case RT_SYMBOL:
    return fnv1a(v->data.symbol_val);

  case RT_KEYWORD:
    return fnv1a(v->data.keyword_val);

  case RT_BINDING:
    return fnv1a(v->data.binding.name) ^ (fnv1a(v->data.binding.type) * 31) ^
           rt_hash_value(v->data.binding.value);

  case RT_RATIO:
    return (uint64_t)v->data.ratio_val.numerator * 2654435761ULL ^
           (uint64_t)v->data.ratio_val.denominator * 40503ULL;

  case RT_LIST: {
    uint64_t h = 0;
    RuntimeList *cur = v->data.list_val;
    int limit = 8;
    while (!rt_list_is_empty_list(cur) && limit-- > 0) {
      h = h * 31 + rt_hash_value(rt_list_car(cur));
      cur = rt_list_cdr(cur);
    }
    return h;
  }

  case RT_SET: {
    uint64_t h = 0;
    RuntimeSet *s = v->data.set_val;
    if (!s)
      return 0;
    for (size_t i = 0; i < s->capacity; i++) {
      RuntimeValue *elem = s->buckets[i];
      if (elem && elem != TOMBSTONE)
        h ^= rt_hash_value(elem);
    }
    return h;
  }

  case RT_MAP: {
    uint64_t h = 0;
    RuntimeMap *m = v->data.map_val;
    if (!m)
      return 0;
    for (size_t i = 0; i < m->capacity; i++) {
      RuntimeMapEntry *e = &m->buckets[i];
      if (e->key && e != MAP_TOMBSTONE)
        h ^= rt_hash_value(e->key) * 31 + rt_hash_value(e->val);
    }
    return h;
  }

  default:
    return (uint64_t)(uintptr_t)v;
  }
}

static RuntimeSet *set_alloc(size_t cap) {
  RuntimeSet *s = malloc(sizeof(RuntimeSet));
  s->buckets = calloc(cap, sizeof(RuntimeValue *));
  s->capacity = cap;
  s->count = 0;
  s->tombstones = 0;
  s->is_integer_range = false;
  s->range_has_end = false;
  s->range_start = 0;
  s->range_step = 1;
  s->range_end = 0;
  s->membership_predicate = NULL;
  s->kept = false;
  return s;
}

RuntimeSet *rt_set_range(int64_t start, int64_t step, int64_t end,
                         int has_end) {
  RuntimeSet *set = rt_set_new();
  set->is_integer_range = true;
  set->range_has_end = has_end != 0;
  set->range_start = start;
  set->range_step = step == 0 ? 1 : step;
  set->range_end = end;
  return set;
}

static void set_insert_noresize(RuntimeSet *s, RuntimeValue *val) {
  uint64_t h = rt_hash_value(val);
  size_t mask = s->capacity - 1;
  size_t idx = (size_t)(h & mask);
  size_t first_tomb = SIZE_MAX;

  for (size_t i = 0; i < s->capacity; i++) {
    size_t slot = (idx + i) & mask;
    RuntimeValue *cur = s->buckets[slot];

    if (!cur) {
      /* empty slot */
      size_t write = (first_tomb != SIZE_MAX) ? first_tomb : slot;
      s->buckets[write] = val;
      s->count++;
      if (first_tomb != SIZE_MAX)
        s->tombstones--;
      return;
    }
    if (cur == TOMBSTONE) {
      if (first_tomb == SIZE_MAX)
        first_tomb = slot;
      continue;
    }
    int equal = rt_equal_p(cur, val);
    if (equal)
      return; /* already present */
  }
  /* table full (shouldn't happen if resize works) */
  if (first_tomb != SIZE_MAX) {
    s->buckets[first_tomb] = val;
    s->count++;
    s->tombstones--;
  }
}

static void set_resize(RuntimeSet *s) {
  size_t new_cap = s->capacity * 2;
  RuntimeValue **old = s->buckets;
  size_t old_cap = s->capacity;

  s->buckets = calloc(new_cap, sizeof(RuntimeValue *));
  s->capacity = new_cap;
  s->count = 0;
  s->tombstones = 0;

  for (size_t i = 0; i < old_cap; i++) {
    RuntimeValue *v = old[i];
    if (v && v != TOMBSTONE)
      set_insert_noresize(s, v);
  }
  free(old);
}

RuntimeSet *rt_set_new(void) { return set_alloc(SET_INITIAL_CAP); }

RuntimeSet *rt_set_from_predicate(RuntimeValue *predicate) {
  RuntimeSet *set = rt_set_new();
  if (predicate && predicate->type == RT_CLOSURE)
    set->membership_predicate = predicate;
  return set;
}

int rt_set_contains(RuntimeSet *s, RuntimeValue *val) {
  if (!s || !val)
    return 0;
  if (s->is_integer_range) {
    if (val->type != RT_INT)
      return 0;
    int64_t n = val->data.int_val;
    if ((s->range_step > 0 && n < s->range_start) ||
        (s->range_step < 0 && n > s->range_start))
      return 0;
    if (s->range_has_end && ((s->range_step > 0 && n > s->range_end) ||
                             (s->range_step < 0 && n < s->range_end)))
      return 0;
    return (n - s->range_start) % s->range_step == 0;
  }
  if (s->membership_predicate) {
    RuntimeValue *args[] = {val};
    RuntimeValue *result = rt_closure_calln(s->membership_predicate, 1, args);
    if (rt_unbox_int(result) != 0)
      return 1;
  }
  uint64_t h = rt_hash_value(val);
  size_t mask = s->capacity - 1;
  size_t idx = (size_t)(h & mask);

  for (size_t i = 0; i < s->capacity; i++) {
    size_t slot = (idx + i) & mask;
    RuntimeValue *cur = s->buckets[slot];
    if (!cur)
      return 0;
    if (cur == TOMBSTONE)
      continue;
    if (rt_equal_p(cur, val))
      return 1;
  }
  return 0;
}

RuntimeValue *rt_set_get(RuntimeSet *s, RuntimeValue *key) {
  if (!s || !key)
    return rt_value_nil();
  uint64_t h = rt_hash_value(key);
  size_t mask = s->capacity - 1;
  size_t idx = (size_t)(h & mask);

  for (size_t i = 0; i < s->capacity; i++) {
    size_t slot = (idx + i) & mask;
    RuntimeValue *cur = s->buckets[slot];
    if (!cur)
      return rt_value_nil();
    if (cur == TOMBSTONE)
      continue;
    if (rt_equal_p(cur, key))
      return cur;
  }
  return rt_value_nil();
}

/* Internal: insert val into s without copying. Resizes in place if needed.
 * Returns s. Caller owns s.                                               */
static RuntimeSet *set_insert(RuntimeSet *s, RuntimeValue *val) {
  if (!val || val->type == RT_NIL)
    return s;
  if ((s->count + s->tombstones + 1) * SET_LOAD_DEN >=
      s->capacity * SET_LOAD_NUM)
    set_resize(s);
  set_insert_noresize(s, val);
  return s;
}

/* Internal: remove val from s without copying.
 * Returns s. Caller owns s.                                               */
static RuntimeSet *set_remove(RuntimeSet *s, RuntimeValue *val) {
  if (!s || !val)
    return s;
  uint64_t h = rt_hash_value(val);
  size_t mask = s->capacity - 1;
  size_t idx = (size_t)(h & mask);
  for (size_t i = 0; i < s->capacity; i++) {
    size_t slot = (idx + i) & mask;
    RuntimeValue *cur = s->buckets[slot];
    if (!cur)
      return s;
    if (cur == TOMBSTONE)
      continue;
    if (rt_equal_p(cur, val)) {
      s->buckets[slot] = TOMBSTONE;
      s->count--;
      s->tombstones++;
      return s;
    }
  }
  return s;
}

/* Internal: shallow copy of s into a new set of the same capacity. */
static RuntimeSet *set_copy(RuntimeSet *s) {
  RuntimeSet *copy = set_alloc(s->capacity);
  copy->membership_predicate = s->membership_predicate;
  copy->is_integer_range = s->is_integer_range;
  copy->range_has_end = s->range_has_end;
  copy->range_start = s->range_start;
  copy->range_step = s->range_step;
  copy->range_end = s->range_end;
  for (size_t i = 0; i < s->capacity; i++) {
    RuntimeValue *v = s->buckets[i];
    if (v && v != TOMBSTONE)
      set_insert_noresize(copy, v);
  }
  return copy;
}

/* Immutable — return a new set */
RuntimeSet *rt_set_conj(RuntimeSet *s, RuntimeValue *val) {
  return set_insert(set_copy(s), val);
}

RuntimeSet *rt_set_disj(RuntimeSet *s, RuntimeValue *val) {
  if (!rt_set_contains(s, val))
    return s;
  return set_remove(set_copy(s), val);
}

/* Mutable — modify in place, return s */
RuntimeSet *rt_set_conj_mut(RuntimeSet *s, RuntimeValue *val) {
  if (s && s->kept)
    val = rt_survive(val);
  return set_insert(s, val);
}

RuntimeSet *rt_set_disj_mut(RuntimeSet *s, RuntimeValue *val) {
  return set_remove(s, val);
}

int64_t rt_set_count(RuntimeSet *s) {
  if (!s)
    return 0;
  if (s->is_integer_range) {
    if (!s->range_has_end)
      return -1;
    if ((s->range_step > 0 && s->range_start > s->range_end) ||
        (s->range_step < 0 && s->range_start < s->range_end))
      return 0;
    return (s->range_end - s->range_start) / s->range_step + 1;
  }
  if (s->membership_predicate)
    return -1;
  return (int64_t)s->count;
}

RuntimeList *rt_set_seq(RuntimeSet *s) {
  RuntimeList *out = heap_list_wrapper();
  out->cell = NULL;
  if (!s)
    return out;
  if (s->is_integer_range) {
    if (!s->range_has_end)
      return s->range_step == 1
                 ? rt_list_from(s->range_start)
                 : rt_list_from_step(s->range_start, s->range_step);
    RuntimeList *range =
        s->range_step == 1
            ? rt_list_range(s->range_start, s->range_end)
            : rt_list_take(rt_list_from_step(s->range_start, s->range_step),
                           rt_set_count(s));
    return range;
  }
  RuntimeList *end = out;
  for (size_t i = 0; i < s->capacity; i++) {
    RuntimeValue *v = s->buckets[i];
    if (v && v != TOMBSTONE) {
      end = rt_list_append_end(end, v);
    }
  }
  return out;
}

RuntimeValue *__rt_set_intersection(RuntimeValue *left, RuntimeValue *right) {
  if (!left || !right || left->type != RT_SET || right->type != RT_SET)
    return rt_value_set(rt_set_new());

  RuntimeSet *result = rt_set_new();
  RuntimeSet *source = left->data.set_val;
  RuntimeSet *membership = right->data.set_val;
  if (!source || !membership)
    return rt_value_set(result);

  for (size_t i = 0; i < source->capacity; i++) {
    RuntimeValue *value = source->buckets[i];
    if (value && value != TOMBSTONE && rt_set_contains(membership, value))
      rt_set_conj_mut(result, value);
  }
  return rt_value_set(result);
}

int rt_set_equal(RuntimeSet *a, RuntimeSet *b) {
  if (!a && !b)
    return 1;
  if (!a || !b)
    return 0;
  if (a->membership_predicate || b->membership_predicate)
    return a == b;
  if (a->count != b->count)
    return 0;
  for (size_t i = 0; i < a->capacity; i++) {
    RuntimeValue *v = a->buckets[i];
    if (v && v != TOMBSTONE)
      if (!rt_set_contains(b, v))
        return 0;
  }
  return 1;
}

RuntimeSet *rt_set_of(RuntimeValue **vals, size_t n) {
  RuntimeSet *s = rt_set_new();
  for (size_t i = 0; i < n; i++)
    rt_set_conj(s, vals[i]);
  return s;
}

RuntimeSet *rt_set_from_list(RuntimeList *list) {
  RuntimeSet *s = rt_set_new();
  RuntimeList *cur = list;
  while (!rt_list_is_empty_list(cur)) {
    RuntimeValue *value = rt_list_car(cur);
    set_insert(s, value);
    cur = rt_list_cdr(cur);
  }
  return s;
}

RuntimeSet *rt_set_from_array(RuntimeValue *array_rv) {
  RuntimeSet *s = rt_set_new();
  if (!array_rv || array_rv->type != RT_ARRAY)
    return s;
  for (size_t i = 0; i < array_rv->data.array_val.length; i++) {
    RuntimeValue *v = array_rv->data.array_val.elements[i];
    if (v)
      set_insert(s, v);
  }
  return s;
}

/// Set — higher-order operations

RuntimeValue *rt_set_foldl(RuntimeSet *s, RuntimeValue *init, void *env,
                           RT_BinaryFn fn) {
  RuntimeValue *acc = init;
  if (!s)
    return acc;
  for (size_t i = 0; i < s->capacity; i++) {
    RuntimeValue *v = s->buckets[i];
    if (v && v != TOMBSTONE) {
      RuntimeValue *_a[] = {acc, v};
      acc = fn(env, 2, _a);
    }
  }
  return acc;
}

RuntimeList *rt_set_map(RuntimeSet *s, void *env, RT_UnaryFn fn) {
  RuntimeList *out = heap_list_wrapper();
  out->cell = NULL;
  if (!s)
    return out;
  RuntimeList *end = out;
  for (size_t i = 0; i < s->capacity; i++) {
    RuntimeValue *v = s->buckets[i];
    if (v && v != TOMBSTONE) {
      RuntimeValue *_a[] = {v};
      end = rt_list_append_end(end, fn(env, 1, _a));
    }
  }
  return out;
}

RuntimeSet *rt_set_filter(RuntimeSet *s, void *env, RT_UnaryFn pred) {
  RuntimeSet *out = rt_set_new();
  if (!s)
    return out;
  for (size_t i = 0; i < s->capacity; i++) {
    RuntimeValue *v = s->buckets[i];
    if (v && v != TOMBSTONE) {
      RuntimeValue *_pa[] = {v};
      RuntimeValue *result = pred(env, 1, _pa);
      if (rt_unbox_int(result) != 0)
        set_insert(out, v);
    }
  }
  return out;
}

void rt_set_free(RuntimeSet *s) {
  if (!s)
    return;
  free(s->buckets);
  free(s);
}

RuntimeValue *rt_value_set(RuntimeSet *s) {
  RuntimeValue *v = heap_value();
  v->type = RT_SET;
  v->data.set_val = s;
  return v;
}

RuntimeSet *rt_unbox_set(RuntimeValue *v) {
  if (!v || v->type != RT_SET)
    return rt_set_new();
  return v->data.set_val;
}

///  Equality

/* Lisp has one false value and one true value, however they are spelled:
 * 'n' for nil, False, the empty list and the symbol `nil'; 't' for True and
 * the symbol `t'; 0 for everything else. */
static char lisp_constant(const RuntimeValue *value) {
  if (!value)
    return 'n';
  switch (value->type) {
  case RT_NIL:
    return 'n';
  case RT_BOOL:
    return value->data.int_val ? 't' : 'n';
  case RT_LIST:
    return rt_list_is_empty_list(value->data.list_val) ? 'n' : 0;
  case RT_SYMBOL: {
    const char *name = value->data.symbol_val;
    return strcmp(name, "nil") == 0 ? 'n' : strcmp(name, "t") == 0 ? 't' : 0;
  }
  default:
    return 0;
  }
}

static int values_equal(RuntimeValue *a, RuntimeValue *b, bool lisp) {
  if (!a && !b)
    return 1;
  if (lisp && (lisp_constant(a) || lisp_constant(b)))
    return lisp_constant(a) == lisp_constant(b);
  if (!a || !b)
    return 0;
  // Normalize: if a pointer has an out-of-range type tag, treat as raw
  // RuntimeList*
  {
    int ta = (int)a->type;
    if (ta < 0 || ta >= RT_VALUE_TYPE_COUNT) {
      RuntimeValue tmp_a = {.type = RT_LIST,
                            .data = {.list_val = (RuntimeList *)a}};
      return values_equal(&tmp_a, b, lisp);
    }
    int tb = (int)b->type;
    if (tb < 0 || tb >= RT_VALUE_TYPE_COUNT) {
      RuntimeValue tmp_b = {.type = RT_LIST,
                            .data = {.list_val = (RuntimeList *)b}};
      return values_equal(a, &tmp_b, lisp);
    }
  }
  if (a->type == RT_THUNK)
    a = rt_force(a->data.thunk_val);
  if (b->type == RT_THUNK)
    b = rt_force(b->data.thunk_val);
  if (a->type == RT_NIL && b->type == RT_NIL)
    return 1;
  if (a->type == RT_ARRAY && b->type == RT_LIST) {
    RuntimeList *lb = b->data.list_val;
    for (size_t i = 0; i < a->data.array_val.length; i++) {
      if (rt_list_is_empty_list(lb))
        return 0;
      if (!values_equal(a->data.array_val.elements[i], rt_list_car(lb), lisp))
        return 0;
      lb = rt_list_cdr(lb);
    }
    return rt_list_is_empty_list(lb);
  }
  if (a->type == RT_LIST && b->type == RT_ARRAY) {
    return values_equal(b, a, lisp);
  }
  if (lisp && a->type == RT_CHAR && b->type == RT_INT)
    return (unsigned char)a->data.char_val == b->data.int_val;
  if (lisp && a->type == RT_INT && b->type == RT_CHAR)
    return values_equal(b, a, true);
  if (a->type != b->type)
    return 0;
  switch (a->type) {
  case RT_INT:
    return a->data.int_val == b->data.int_val;
  case RT_BOOL:
    return a->data.int_val == b->data.int_val;
  case RT_FLOAT:
    return a->data.float_val == b->data.float_val ||
           (isnan(a->data.float_val) && isnan(b->data.float_val));
  case RT_CHAR:
    return a->data.char_val == b->data.char_val;
  case RT_STRING:
    return strcmp(a->data.string_val, b->data.string_val) == 0;
  case RT_SYMBOL:
    return strcmp(a->data.symbol_val, b->data.symbol_val) == 0;
  case RT_KEYWORD:
    return strcmp(a->data.keyword_val, b->data.keyword_val) == 0;
  case RT_NIL:
    return 1;
  case RT_SET:
    return rt_set_equal(a->data.set_val, b->data.set_val);
  case RT_MAP:
    if (b->type != RT_MAP)
      return 0;
    return rt_map_equal(a->data.map_val, b->data.map_val);
  case RT_OPAQUE:
    return a->data.opaque_val == b->data.opaque_val;
  case RT_PROOF:
    return a->data.proof_val && b->data.proof_val &&
           strcmp(a->data.proof_val->conclusion,
                  b->data.proof_val->conclusion) == 0;
  case RT_BINDING:
    return strcmp(a->data.binding.name, b->data.binding.name) == 0 &&
           strcmp(a->data.binding.type, b->data.binding.type) == 0 &&
           values_equal(a->data.binding.value, b->data.binding.value, lisp);
  case RT_ARRAY: {
    if (b->type != RT_ARRAY)
      return 0;
    if (a->data.array_val.length != b->data.array_val.length)
      return 0;
    for (size_t i = 0; i < a->data.array_val.length; i++) {
      if (!values_equal(a->data.array_val.elements[i],
                      b->data.array_val.elements[i], lisp))
        return 0;
    }
    return 1;
  }
  case RT_CLOSURE: {
    if (!lisp)
      return 0;
    /* Every mention of a function makes a value for it, and that of a typed
     * function its own adapter too, so the name tells those apart. */
    const RuntimeClosure *left = a->data.closure_val;
    const RuntimeClosure *right = b->data.closure_val;
    if (left && right && left != right && !left->env_size &&
        !right->env_size && !left->opaque_env && !right->opaque_env &&
        left->name && isalpha((unsigned char)left->name[0]) && right->name)
      return strcmp(left->name, right->name) == 0;
    return left == right ||
           (left && right && left->fn_ptr == right->fn_ptr &&
            left->opaque_env == right->opaque_env &&
            left->env_size == right->env_size &&
            (left->env_size == 0 ||
             memcmp(left->env, right->env,
                    (size_t)left->env_size * sizeof(*left->env)) == 0));
  }
  case RT_LIST: {
    RuntimeList *la = a->data.list_val;
    RuntimeList *lb = b->data.list_val;
    while (!rt_list_is_empty_list(la) && !rt_list_is_empty_list(lb)) {
      if (!values_equal(rt_list_car(la), rt_list_car(lb), lisp))
        return 0;
      if (lisp) { // The last pair may hold any value
        RuntimeValue *ta = rt_list_cdr_value(la), *tb = rt_list_cdr_value(lb);
        if (ta->type != RT_LIST || tb->type != RT_LIST)
          return values_equal(ta, tb, true);
        la = ta->data.list_val;
        lb = tb->data.list_val;
        continue;
      }
      la = rt_list_cdr(la);
      lb = rt_list_cdr(lb);
    }
    return rt_list_is_empty_list(la) && rt_list_is_empty_list(lb);
  }
  default:
    return 0;
  }
}

int rt_equal_p(RuntimeValue *a, RuntimeValue *b) {
  return values_equal(a, b, false);
}

/* `equal' as Emacs Lisp defines it. */
int rt_lisp_equal_p(RuntimeValue *a, RuntimeValue *b) {
  return values_equal(a, b, true);
}

RuntimePrimitiveCall rt_lisp_call_primitive;

static const char *lisp_string_text(RuntimeValue *boxed, const char *text) {
  return !boxed ? text : boxed->type == RT_STRING ? boxed->data.string_val : NULL;
}

/* Lisp strings are sequences of characters, here encoded as UTF-8. */
static bool starts_character(char byte) { return ((unsigned char)byte & 0xC0) != 0x80; }

static int64_t character_at(const char *text) {
  const unsigned char *byte = (const unsigned char *)text;
  int more = *byte >= 0xF0 ? 3 : *byte >= 0xE0 ? 2 : *byte >= 0xC0 ? 1 : 0;
  int64_t code = more ? *byte & (0x3F >> more) : *byte;
  for (int i = 1; i <= more; i++) {
    if (starts_character(text[i]) || !text[i])
      return *byte; // Not UTF-8
    code = code << 6 | (byte[i] & 0x3F);
  }
  return code;
}

static size_t encode_character(int64_t code, char out[5]) {
  size_t length = 0;
  if (code < 0x80) {
    out[length++] = (char)code;
  } else {
    int more = code < 0x800 ? 1 : code < 0x10000 ? 2 : 3;
    out[length++] = (char)((0xFF00 >> (more + 1) & 0xFF) | code >> 6 * more);
    while (more--)
      out[length++] = (char)(0x80 | (code >> 6 * more & 0x3F));
  }
  out[length] = '\0';
  return length;
}

/* Compiled code has 8 bits for a character: others become SUB. */
RuntimeValue *rt_lisp_string_ref(RuntimeValue *boxed, const char *text,
                                 RuntimeValue *index) {
  const char *string = lisp_string_text(boxed, text);
  if (string && index && index->type == RT_INT && index->data.int_val >= 0) {
    int64_t left = index->data.int_val;
    for (; *string; string++)
      if (starts_character(*string) && left-- == 0) {
        int64_t code = character_at(string);
        return rt_value_int(code > 0xFF ? 0x1A : code);
      }
  }
  RuntimeValue *arguments[] = {boxed ? boxed : rt_value_string(text), index};
  return rt_lisp_call_primitive
             ? rt_lisp_call_primitive("string-ref", 2, arguments)
             : rt_value_nil();
}

RuntimeValue *rt_lisp_string_length(RuntimeValue *boxed, const char *text) {
  const char *string = lisp_string_text(boxed, text);
  if (string) {
    int64_t length = 0;
    for (; *string; string++)
      length += starts_character(*string);
    return rt_value_int(length);
  }
  return rt_lisp_call_primitive
             ? rt_lisp_call_primitive("string-length", 1, &boxed)
             : rt_value_nil();
}

char *rt_lisp_character_string(int64_t code) {
  char text[5];
  encode_character(code, text);
  return strdup(text);
}

/* What `String' makes of a value of unknown type. */
char *rt_lisp_to_string(RuntimeValue *value) {
  return value && value->type == RT_CHAR
             ? rt_lisp_character_string((unsigned char)value->data.char_val)
             : rt_unbox_string(value);
}

char *rt_lisp_make_string(int64_t count, int64_t code) {
  char character[5];
  size_t width = encode_character(code, character);
  size_t length = count > 0 ? (size_t)count : 0;
  char *result = malloc(length * width + 1);
  if (!result)
    return NULL;
  for (size_t i = 0; i < length; i++)
    memcpy(result + i * width, character, width);
  result[length * width] = '\0';
  return result;
}

typedef struct LispNumber {
  bool number, real;
  int64_t integer;
  double value;
} LispNumber;

static LispNumber lisp_number(RuntimeValue **boxed, int64_t integer) {
  RuntimeValue *value = *boxed;
  if (value && value->type == RT_THUNK)
    *boxed = value = rt_force(value->data.thunk_val);
  if (!value || value->type == RT_INT)
    integer = value ? value->data.int_val : integer;
  else if (value->type == RT_CHAR)
    integer = (unsigned char)value->data.char_val;
  else if (value->type == RT_FLOAT)
    return (LispNumber){true, true, 0, value->data.float_val};
  else
    return (LispNumber){0};
  return (LispNumber){true, false, integer, (double)integer};
}

int rt_lisp_compare(int operation, RuntimeValue *left, int64_t left_integer,
                    RuntimeValue *right, int64_t right_integer) {
  LispNumber a = lisp_number(&left, left_integer);
  LispNumber b = lisp_number(&right, right_integer);
  if (!a.number || !b.number) {
    RuntimeValue *arguments[] = {left ? left : rt_value_int(left_integer),
                                 right ? right : rt_value_int(right_integer)};
    /* Modules compare strings and symbols with `=' too. */
    if ((operation == RT_LISP_EQUAL || operation == RT_LISP_UNEQUAL) &&
        (a.number || arguments[0]->type != RT_OPAQUE) &&
        (b.number || arguments[1]->type != RT_OPAQUE))
      return rt_lisp_equal_p(arguments[0], arguments[1]) ==
             (operation == RT_LISP_EQUAL);
    /* The host knows objects that stand for numbers, and reports others. */
    static const char *const names[] = {
        [RT_LISP_EQUAL] = "builtin-=",
        [RT_LISP_UNEQUAL] = "builtin-/=",
        [RT_LISP_LESS] = "builtin-<",
        [RT_LISP_AT_MOST] = "builtin-<=",
        [RT_LISP_GREATER] = "builtin->",
        [RT_LISP_AT_LEAST] = "builtin->="};
    RuntimeValue *holds =
        rt_lisp_call_primitive
            ? rt_lisp_call_primitive(names[operation], 2, arguments)
            : NULL;
    return holds && holds->type != RT_NIL &&
           !(holds->type == RT_BOOL && !holds->data.int_val);
  }
  bool real = a.real || b.real;
  bool less = real ? a.value < b.value : a.integer < b.integer;
  bool equal = real ? a.value == b.value : a.integer == b.integer;
  bool greater = real ? a.value > b.value : a.integer > b.integer;
  switch (operation) {
  case RT_LISP_EQUAL:
    return equal;
  case RT_LISP_UNEQUAL:
    return !equal;
  case RT_LISP_LESS:
    return less;
  case RT_LISP_AT_MOST:
    return less || equal;
  case RT_LISP_GREATER:
    return greater;
  default:
    return greater || equal;
  }
}

static const char *rt_symbol_text_or_raw(const void *value) {
  if (!value || (uintptr_t)value < 0x10000)
    return NULL;

  const unsigned char *bytes = value;
  if (bytes[0] >= RT_VALUE_TYPE_COUNT)
    return value;

  RuntimeValue *boxed = (RuntimeValue *)value;
  if (boxed->type == RT_THUNK)
    boxed = rt_force(boxed->data.thunk_val);
  if (!boxed || boxed->type != RT_SYMBOL)
    return NULL;
  return boxed->data.symbol_val;
}

int rt_symbol_equal_p(const void *a, const void *b) {
  const char *left = rt_symbol_text_or_raw(a);
  const char *right = rt_symbol_text_or_raw(b);
  if (!left || !right)
    return left == right;
  return strcmp(left, right) == 0;
}

///  Unboxing

// TODO UNBOX BIGNUM
/* What number an object of the host stands for, if it knows. */
int64_t (*rt_lisp_object_number)(RuntimeValue *object);

int64_t rt_unbox_int(RuntimeValue *v) {
  /* Raw integer values (e.g. I4, U15) are passed directly as iN —
   * any pointer below the minimum heap address is the value itself. */
  if ((uintptr_t)v < 0x10000)
    return (int64_t)(uintptr_t)v;
  if (!v || v->type == RT_NIL)
    return 0;
  if (v->type == RT_THUNK)
    v = rt_force(v->data.thunk_val);
  if (v->type == RT_INT || v->type == RT_BOOL)
    return v->data.int_val;
  if (v->type == RT_FLOAT)
    return (int64_t)v->data.float_val;
  if (v->type == RT_CHAR)
    return (int64_t)v->data.char_val;
  if (v->type == RT_OPAQUE && rt_lisp_object_number)
    return rt_lisp_object_number(v);
  return 0;
}

double rt_unbox_float(RuntimeValue *v) {
  if (!v || v->type == RT_NIL)
    return 0.0;
  if (v->type == RT_THUNK)
    v = rt_force(v->data.thunk_val);
  if (v->type == RT_FLOAT)
    return v->data.float_val;
  if (v->type == RT_INT || v->type == RT_BOOL)
    return (double)v->data.int_val;
  if (v->type == RT_CHAR)
    return (double)v->data.char_val;
  if (v->type == RT_OPAQUE && rt_lisp_object_number)
    return (double)rt_lisp_object_number(v);
  return 0.0;
}

char rt_unbox_char(RuntimeValue *v) {
  if (!v || v->type == RT_NIL)
    return 0;
  if (v->type == RT_THUNK)
    v = rt_force(v->data.thunk_val);
  if (v->type == RT_CHAR)
    return v->data.char_val;
  if (v->type == RT_OPAQUE) {
    CorePrimitiveAdt *character = v->data.opaque_val;
    if (character && character->tag == 0 && character->fields[0] <= UINT8_MAX)
      return (char)character->fields[0];
    return 0;
  }
  if (v->type == RT_INT || v->type == RT_BOOL)
    return (char)v->data.int_val;
  return 0;
}

char *rt_unbox_string(RuntimeValue *v) {
  if (!v || (uintptr_t)v < 0x10000)
    return "";
  if (v->type == RT_THUNK)
    v = rt_force(v->data.thunk_val);
  if (v->type == RT_STRING)
    return v->data.string_val;
  /* Dynamic Lisp casts may carry a scalar through the RuntimeValue lane.
   * Return a thread-local rendering for those values rather than treating
   * the value object's address as a C string.  Native String values still
   * take the zero-copy branch above. */
  static _Thread_local char scalar_text[128];
  switch (v->type) {
  case RT_CHAR:
    scalar_text[0] = v->data.char_val;
    scalar_text[1] = '\0';
    return scalar_text;
  case RT_INT:
    snprintf(scalar_text, sizeof(scalar_text), "%lld",
             (long long)v->data.int_val);
    return scalar_text;
  case RT_BOOL:
    return v->data.int_val ? "true" : "false";
  case RT_FLOAT:
    snprintf(scalar_text, sizeof(scalar_text), "%g", v->data.float_val);
    return scalar_text;
  case RT_NIL:
    scalar_text[0] = '\0';
    return scalar_text;
  default:
    break;
  }
  /* Concrete String functions use a native byte pointer, while erased
   * generic paths use RT_STRING.  At a declared String boundary accept the
   * already-native representation instead of silently replacing it with
   * empty text. */
  return (char *)v;
}

RuntimeList *rt_unbox_list(RuntimeValue *v) {
  if (!v)
    return rt_list_empty();
  if ((uintptr_t)v < 0x10000)
    return rt_list_empty(); /* Protect against unboxed integers */
  int tag = (int)v->type;
  if (tag < 0 || tag > RT_CLOSURE) {
    /* Treat as raw RuntimeList* */
    return (RuntimeList *)v;
  }
  if (v->type == RT_NIL)
    return rt_list_empty();
  if (v->type == RT_THUNK)
    v = rt_force(v->data.thunk_val);
  if (v->type == RT_LIST)
    return v->data.list_val;

  if (v->type == RT_SET)
    return rt_set_seq(v->data.set_val);
  if (v->type == RT_ARRAY) {
    /* Array slots can contain native layout pointers as well as tagged
     * RuntimeValues. rt_list_append copies by inspecting the first word as a
     * RuntimeValue tag, which misreads an ADT constructor tag as RT_LIST.
     * Preserve each slot pointer while adapting the collection shape. */
    RuntimeList *lst = rt_list_empty();
    for (size_t i = v->data.array_val.length; i > 0; i--) {
      RuntimeValue *element = v->data.array_val.elements[i - 1];
      lst = rt_list_cons(element ? element : rt_value_nil(), lst);
    }
    return lst;
  }
  return rt_list_empty();
}

int rt_value_is_nil(RuntimeValue *v) {
  return (!v || v->type == RT_NIL) ? 1 : 0;
}

int rt_value_is_nil_or_empty_list(RuntimeValue *v) {
  if (!v)
    return 1;
  if ((uintptr_t)v < 0x10000)
    return 0;

  int tag = (int)v->type;
  if (tag == RT_NIL)
    return 1;
  if (tag == RT_LIST)
    return rt_list_is_empty_list(v->data.list_val);

  /* This entry point accepts tagged values only. Native RuntimeList*
   * calls use rt_list_is_empty_list after compiler-selected normalization. */
  return 0;
}

int rt_value_truthy(RuntimeValue *v) {
  /* Monad's boxed values cross the live embedding boundary as pointers, but
   * Scheme truth is about the value, not the address.  In particular, a
   * non-empty list/symbol/string is true even though rt_unbox_int would
   * return zero for it. */
  if ((uintptr_t)v < 0x10000)
    return (uintptr_t)v != 0;
  if (!v || v->type == RT_NIL)
    return 0;
  if (v->type == RT_THUNK)
    v = rt_force(v->data.thunk_val);
  switch (v->type) {
  case RT_INT:
    return v->data.int_val != 0;
  case RT_BOOL:
    return v->data.int_val != 0;
  case RT_FLOAT:
    return v->data.float_val != 0.0;
  case RT_CHAR:
    return v->data.char_val != 0;
  default:
    return 1;
  }
}

int rt_value_lisp_truthy(RuntimeValue *v) {
  if ((uintptr_t)v < 0x10000)
    return (uintptr_t)v != 0;
  if (v->type == RT_THUNK)
    v = rt_force(v->data.thunk_val);
  return !rt_value_is_nil_or_empty_list(v) &&
         (v->type != RT_BOOL || v->data.int_val != 0);
}

void rt_print_value_newline(RuntimeValue *v) {
  rt_print_value(v);
  printf("\n");
}

///  Value construction
//
//  HOT PATH (arena):  int, float, char, list, nil, thunk
//  LONG-LIVED (heap): string, symbol, keyword, ratio, array
//
RuntimeValue *rt_value_int(int64_t val) {
  // Step 2: integer interning — zero allocations for 0..65536
  int_cache_init();
  if (val >= INT_CACHE_MIN && val <= INT_CACHE_MAX)
    return &g_int_cache_storage[val - INT_CACHE_MIN];
  RuntimeValue *v = alloc_value();
  v->type = RT_INT;
  v->data.int_val = val;
  return v;
}

RuntimeValue *rt_value_bool(int val) {
  RuntimeValue *v = alloc_value();
  v->type = RT_BOOL;
  v->data.int_val = val ? 1 : 0;
  return v;
}

RuntimeValue *rt_value_float(double val) {
  RuntimeValue *v = alloc_value();
  v->type = RT_FLOAT;
  v->data.float_val = val;
  return v;
}

RuntimeValue *rt_value_char(char val) {
  RuntimeValue *v = alloc_value();
  v->type = RT_CHAR;
  v->data.char_val = val;
  return v;
}

RuntimeValue *rt_value_opaque(void *p) {
  /* Opaque host handles are persisted in REPL globals and may outlive the
   * arena generation that produced the call result.  Keep the wrapper on
   * the heap instead of the transient value arena; the host owns the handle
   * payload and the wrapper is intentionally retained for the image life. */
  RuntimeValue *v = calloc(1, sizeof(*v));
  if (!v)
    return NULL;
  v->type = RT_OPAQUE;
  v->data.opaque_val = p;
  return v;
}

RuntimeValue *rt_value_proof(const char *conclusion) {
  RuntimeProof *proof = malloc(sizeof(*proof));
  proof->seal = UINT64_C(0x4d4f4e4144505246);
  proof->conclusion = strdup(conclusion ? conclusion : "?");
  RuntimeValue *value = alloc_value();
  value->type = RT_PROOF;
  value->data.proof_val = proof;
  return value;
}

RuntimeValue *rt_value_binding(const char *name, const char *type,
                               RuntimeValue *value) {
  RuntimeValue *binding = alloc_value();
  binding->type = RT_BINDING;
  binding->data.binding.name = strdup(name);
  binding->data.binding.type = strdup(type);
  binding->data.binding.value = value;
  if (!binding->data.binding.name || !binding->data.binding.type) {
    (void)mon_diag_emit(stderr, NULL, MON_DIAG_COMPILER_OUT_OF_MEMORY, NULL, 0,
                        0, 0, 0, "out of memory creating runtime binding");
    exit(1);
  }
  return binding;
}

RuntimeValue *rt_binding_get(RuntimeValue *context, const char *name,
                             const char *type) {
  if (context && context->type == RT_SET && context->data.set_val) {
    RuntimeSet *set = context->data.set_val;
    for (size_t i = 0; i < set->capacity; i++) {
      RuntimeValue *entry = set->buckets[i];
      if (entry && entry != TOMBSTONE && entry->type == RT_BINDING &&
          strcmp(entry->data.binding.name, name) == 0 &&
          entry->data.binding.value) {
        bool same_type = strcmp(entry->data.binding.type, type) == 0;
        bool floating =
            (strcmp(type, "F32") == 0 || strcmp(type, "Float") == 0) &&
            (strcmp(entry->data.binding.type, "F32") == 0 ||
             strcmp(entry->data.binding.type, "Float") == 0);
        if (same_type || floating || strcmp(type, "?") == 0)
          return entry->data.binding.value;
        char message[256];
        snprintf(message, sizeof(message),
                 "binding '%s' has type %s, expected %s", name,
                 entry->data.binding.type, type);
        (void)mon_diag_emit(stderr, NULL,
                            MON_DIAG_RUNTIME_BINDING_TYPE_MISMATCH, NULL, 0, 0,
                            0, 0, message);
        exit(1);
      }
    }
  }
  char message[192];
  snprintf(message, sizeof(message), "binding context has no value for '%s'",
           name);
  (void)mon_diag_emit(stderr, NULL, MON_DIAG_RUNTIME_BINDING_NOT_FOUND, NULL, 0,
                      0, 0, 0, message);
  exit(1);
}

/// Survival

/* Heap copies made since the last collection, by arena address. */
static _Thread_local struct {
  RuntimeValue **from, **to;
  size_t count, capacity;
} moved;

static size_t moved_slot(const RuntimeValue *from) {
  size_t slot = ((uintptr_t)from >> 4) * UINT64_C(0x9e3779b97f4a7c15) >> 20;
  for (slot &= moved.capacity - 1; moved.from[slot] && moved.from[slot] != from;)
    slot = (slot + 1) & (moved.capacity - 1);
  return slot;
}

static RuntimeValue *moved_find(const RuntimeValue *from) {
  if (!moved.count)
    return NULL;
  size_t slot = moved_slot(from);
  return moved.from[slot] ? moved.to[slot] : NULL;
}

static void moved_add(RuntimeValue *from, RuntimeValue *to) {
  if (moved.count * 2 >= moved.capacity) {
    size_t old_capacity = moved.capacity;
    RuntimeValue **old_from = moved.from, **old_to = moved.to;
    size_t capacity = old_capacity ? old_capacity * 2 : 1024;
    RuntimeValue **grown_from = calloc(capacity, sizeof(*grown_from));
    RuntimeValue **grown_to = calloc(capacity, sizeof(*grown_to));
    if (!grown_from || !grown_to) {
      free(grown_from);
      free(grown_to);
      if (moved.count + 1 >= moved.capacity)
        return; /* sharing is lost, values are not */
    } else {
      moved.from = grown_from;
      moved.to = grown_to;
      moved.capacity = capacity;
      for (size_t i = 0; i < old_capacity; i++)
        if (old_from[i]) {
          size_t slot = moved_slot(old_from[i]);
          moved.from[slot] = old_from[i];
          moved.to[slot] = old_to[i];
        }
      free(old_from);
      free(old_to);
    }
  }
  size_t slot = moved_slot(from);
  moved.from[slot] = from;
  moved.to[slot] = to;
  moved.count++;
}

static void moved_clear(void) {
  if (moved.capacity > 65536) {
    free(moved.from);
    free(moved.to);
    moved.from = moved.to = NULL;
    moved.capacity = 0;
  } else if (moved.count) {
    memset(moved.from, 0, moved.capacity * sizeof(*moved.from));
  }
  moved.count = 0;
}

static uint8_t *collectable_age(RuntimeValue *value) {
  return value->type == RT_CLOSURE ? &value->data.closure_val->age
         : value->type == RT_CELL  ? &value->data.cell.age
                                   : NULL;
}

static void reach(RuntimeValue *value) {
  uint8_t *age = collectable_age(value);
  if (age && *age == RT_AGE_YOUNG) {
    *age = RT_AGE_REACHED;
    value_list_add(&reached, value);
  }
}

/* A range computes its tail from two integers of its own.  Any other delayed
 * element refers to values that are about to disappear, so it is computed now;
 * an infinite list built that way cannot be kept. */
static bool cell_can_stay_delayed(const ConsCell *cell) {
  return cell->tail_fn == _rt_range_tail_fn ||
         cell->tail_fn == _rt_from_tail_fn ||
         cell->tail_fn == _rt_from_step_tail_fn;
}

/* Move a list cell by cell: its length must not cost stack. */
static void survive_list(RuntimeValue *copy, RuntimeValue *value) {
  for (;;) {
    RuntimeList *source = value->data.list_val;
    if (source && !arena_contains(&g_eval_arena, source)) {
      copy->data.list_val = source;
      return;
    }
    RuntimeList *list = calloc(1, sizeof(*list));
    copy->data.list_val = list;
    if (!list || !source || !source->cell)
      return;
    ConsCell *cell = source->cell;
    ConsCell *next = calloc(1, sizeof(*next));
    if (!next)
      return;
    if (!cell->head_forced && cell->head_fn)
      _force_head(cell);
    if (!cell->tail_forced && cell->tail_fn && !cell_can_stay_delayed(cell))
      _force_tail(cell);
    *next = *cell;
    list->cell = next;
    next->head_val = cell->head_forced ? rt_survive(cell->head_val) : NULL;
    next->tail_val = NULL;
    if (!cell->tail_forced)
      return;
    RuntimeValue *tail = cell->tail_val;
    if (!tail || tail->type != RT_LIST ||
        !arena_contains(&g_eval_arena, tail) || moved_find(tail)) {
      next->tail_val = rt_survive(tail);
      return;
    }
    RuntimeValue *tail_copy = calloc(1, sizeof(*tail_copy));
    if (!tail_copy)
      return;
    tail_copy->type = RT_LIST;
    moved_add(tail, tail_copy);
    next->tail_val = tail_copy;
    copy = tail_copy;
    value = tail;
  }
}

RuntimeValue *rt_survive(RuntimeValue *value) {
  if ((uintptr_t)value < 0x10000)
    return value;
  if (!arena_contains(&g_eval_arena, value)) {
    if (value->type == RT_CLOSURE || value->type == RT_CELL)
      reach(value);
    return value;
  }
  if (value->type == RT_THUNK)
    return rt_survive(rt_force(value->data.thunk_val));
  RuntimeValue *copy = moved_find(value);
  if (copy)
    return copy;
  copy = calloc(1, sizeof(*copy));
  if (!copy)
    return NULL;
  copy->type = value->type;
  moved_add(value, copy);
  switch (value->type) {
  case RT_STRING:
    copy->data.string_val =
        strdup(value->data.string_val ? value->data.string_val : "");
    break;
  case RT_SYMBOL:
    copy->data.symbol_val =
        strdup(value->data.symbol_val ? value->data.symbol_val : "");
    break;
  case RT_KEYWORD:
    copy->data.keyword_val =
        strdup(value->data.keyword_val ? value->data.keyword_val : "");
    break;
  case RT_BINDING:
    copy->data.binding.name = strdup(value->data.binding.name);
    copy->data.binding.type = strdup(value->data.binding.type);
    copy->data.binding.value = rt_survive(value->data.binding.value);
    break;
  case RT_SET: {
    RuntimeSet *source = value->data.set_val;
    RuntimeSet *set = rt_set_new();
    if (source) {
      set->membership_predicate = rt_survive(source->membership_predicate);
      set->is_integer_range = source->is_integer_range;
      set->range_has_end = source->range_has_end;
      set->range_start = source->range_start;
      set->range_step = source->range_step;
      set->range_end = source->range_end;
      for (size_t i = 0; i < source->capacity; i++)
        if (source->buckets[i] && source->buckets[i] != TOMBSTONE)
          set = rt_set_conj_mut(set, rt_survive(source->buckets[i]));
    }
    set->kept = true;
    copy->data.set_val = set;
    break;
  }
  case RT_MAP: {
    RuntimeMap *source = value->data.map_val;
    RuntimeMap *map = rt_map_new();
    for (size_t i = 0; source && i < source->capacity; i++)
      if (source->buckets[i].key)
        map = rt_map_assoc_mut(map, rt_survive(source->buckets[i].key),
                               rt_survive(source->buckets[i].val));
    map->kept = true;
    copy->data.map_val = map;
    break;
  }
  case RT_LIST:
    survive_list(copy, value);
    break;
  case RT_ARRAY:
    copy->data.array_val.length = value->data.array_val.length;
    if (copy->data.array_val.length) {
      copy->data.array_val.elements = calloc(
          copy->data.array_val.length, sizeof(*copy->data.array_val.elements));
      if (!copy->data.array_val.elements)
        return NULL;
      for (size_t i = 0; i < copy->data.array_val.length; ++i)
        copy->data.array_val.elements[i] =
            rt_survive(value->data.array_val.elements[i]);
    }
    break;
  case RT_BIGNUM:
    mpz_init_set(copy->data.bignum_val, value->data.bignum_val);
    break;
  default:
    /* The other kinds hold no arena-owned payload. */
    copy->data = value->data;
    break;
  }
  return copy;
}

RuntimeValue *rt_value_persist(RuntimeValue *value) {
  return rt_survive(value);
}

void rt_closure_retain(RuntimeValue *closure) {
  if (closure && closure->type == RT_CLOSURE)
    reach(closure);
}

static void free_young(RuntimeValue *value) {
  if (value->type == RT_CLOSURE) {
    free(value->data.closure_val->env);
    free(value->data.closure_val->name);
    free(value->data.closure_val);
  }
  free(value);
}

void rt_collect(void) {
  for (size_t i = 0; i < dirty_cells.count; i++) {
    RuntimeValue *cell = dirty_cells.items[i];
    cell->data.cell.dirty = false;
    cell->data.cell.value = rt_survive(cell->data.cell.value);
  }
  dirty_cells.count = 0;
  /* Scanning one object may reach more. */
  for (size_t i = 0; i < reached.count; i++) {
    RuntimeValue *value = reached.items[i];
    if (value->type == RT_CELL) {
      value->data.cell.value = rt_survive(value->data.cell.value);
    } else {
      RuntimeClosure *closure = value->data.closure_val;
      for (int k = 0; k < closure->env_size; k++)
        closure->env[k] = rt_survive(closure->env[k]);
    }
    *collectable_age(value) = RT_AGE_OLD;
  }
  reached.count = 0;
  for (size_t i = 0; i < young.count; i++)
    if (*collectable_age(young.items[i]) == RT_AGE_YOUNG)
      free_young(young.items[i]);
  young.count = 0;
  moved_clear();
  arena_reset(&g_eval_arena);
}

/// Cells

RuntimeValue *rt_lisp_cell(RuntimeValue *value) {
  RuntimeValue *cell = malloc(sizeof(*cell));
  if (!cell)
    return NULL;
  cell->type = RT_CELL;
  cell->data.cell.value = value;
  cell->data.cell.dirty = false;
  cell->data.cell.age = RT_AGE_YOUNG;
  if (!young_add(cell))
    cell->data.cell.age = RT_AGE_OLD;
  return cell;
}

RuntimeValue *rt_lisp_cell_get(RuntimeValue *cell) {
  return cell && cell->type == RT_CELL ? cell->data.cell.value : cell;
}

RuntimeValue *rt_lisp_cell_set(RuntimeValue *cell, RuntimeValue *value) {
  if (cell && cell->type == RT_CELL) {
    cell->data.cell.value = value;
    if (cell->data.cell.age == RT_AGE_OLD && !cell->data.cell.dirty)
      cell->data.cell.dirty = value_list_add(&dirty_cells, cell);
  }
  return value;
}

void *rt_unbox_opaque(RuntimeValue *v) {
  if (!v || (uintptr_t)v < 0x10000)
    return NULL;
  if (v->type == RT_THUNK)
    v = rt_force(v->data.thunk_val);
  return v && v->type == RT_OPAQUE ? v->data.opaque_val : (void *)v;
}

RuntimeValue *rt_value_list(RuntimeList *val) {
  RuntimeValue *v = alloc_value();
  v->type = RT_LIST;
  v->data.list_val = val;
  return v;
}

RuntimeValue *rt_value_nil(void) {
  RuntimeValue *v = alloc_value();
  v->type = RT_NIL;
  return v;
}

RuntimeValue *rt_value_thunk(RuntimeThunk *thunk) {
  RuntimeValue *v = alloc_value();
  v->type = RT_THUNK;
  v->data.thunk_val = thunk;
  return v;
}

// Heap-allocated (long-lived)
void (*rt_string_copied)(const char *from, const char *to);

RuntimeValue *rt_value_string(const char *val) {
  RuntimeValue *v = heap_value();
  v->type = RT_STRING;
  v->data.string_val = lasting_string(val);
  if (rt_string_copied)
    rt_string_copied(val, v->data.string_val);
  return v;
}
RuntimeValue *rt_value_string_take(char *val) {
  RuntimeValue *v = heap_value();
  v->type = RT_STRING;
  v->data.string_val = val;
  return v;
}
RuntimeValue *rt_value_symbol(const char *val) {
  RuntimeValue *v = heap_value();
  v->type = RT_SYMBOL;
  v->data.symbol_val = lasting_string(val);
  return v;
}
RuntimeValue *rt_value_keyword(const char *val) {
  RuntimeValue *v = heap_value();
  v->type = RT_KEYWORD;
  v->data.keyword_val = lasting_string(val);
  return v;
}

///  Printing

// Forward declarations
static void rt_print_value_indent(RuntimeValue *val, int indent);
static void rt_print_list_indent(RuntimeList *list, int indent);

static void rt_print_i64_grouped(int64_t value) {
  char raw[64];
  snprintf(raw, sizeof(raw), "%" PRId64, value);
  const char *digits = raw;
  if (*digits == '-') {
    putchar('-');
    digits++;
  }
  size_t length = strlen(digits);
  if (length <= 7) {
    fputs(digits, stdout);
    return;
  }
  size_t first = length % 3;
  if (first == 0)
    first = 3;
  fwrite(digits, 1, first, stdout);
  for (size_t i = first; i < length; i += 3) {
    putchar('_');
    fwrite(digits + i, 1, 3, stdout);
  }
}

void rt_print_int_grouped(int64_t value, int newline) {
  rt_print_i64_grouped(value);
  if (newline)
    putchar('\n');
}

void rt_print_uint_grouped(uint64_t value, int newline) {
  char raw[64];
  snprintf(raw, sizeof(raw), "%" PRIu64, value);
  size_t length = strlen(raw);
  if (length <= 7)
    fputs(raw, stdout);
  else {
    size_t first = length % 3;
    if (first == 0)
      first = 3;
    fwrite(raw, 1, first, stdout);
    for (size_t i = first; i < length; i += 3) {
      putchar('_');
      fwrite(raw + i, 1, 3, stdout);
    }
  }
  if (newline)
    putchar('\n');
}

static void rt_print_list_indent(RuntimeList *list, int indent) {
  if (rt_list_is_empty_list(list)) {
    printf("()");
    return;
  }

  printf("(");
  RuntimeList *cur = list;
  int first = 1;
  int count = 0;

  while (cur && cur->cell) {
    if (rt_interrupted) {
      printf(" ...");
      break;
    }

    if (!first)
      printf(" ");
    first = 0;

    // Force and print the head
    RuntimeValue *h = _force_head(cur->cell);
    rt_print_value_indent(h, indent + 2);

    // Force and inspect the tail
    RuntimeValue *tail_v = _force_tail(cur->cell);

    if (!tail_v || tail_v->type == RT_NIL) {
      // Proper list end
      break;
    } else if (tail_v->type == RT_LIST) {
      // Continue traversal for proper lists
      cur = tail_v->data.list_val;
    } else {
      // Improper list (dotted pair) reached
      printf(" . ");
      rt_print_value_indent(tail_v, indent + 2);
      break;
    }

    count++;
    // Flush periodically so output appears while printing long lists
    if (count % 64 == 0)
      fflush(stdout);
  }

  printf(")");
}

static void rt_print_value_indent(RuntimeValue *val, int indent) {
  if (!val) {
    printf("nil");
    return;
  }
  if (val->type == RT_THUNK) {
    val = rt_force(val->data.thunk_val);
    if (!val) {
      printf("nil");
      return;
    }
  }
  switch (val->type) {
  case RT_INT:
    rt_print_i64_grouped(val->data.int_val);
    break;
  case RT_BOOL:
    printf(val->data.int_val ? "true" : "false");
    break;
  case RT_FLOAT:
    printf("%g", val->data.float_val);
    break;
  case RT_CHAR:
    printf("'%c'", val->data.char_val);
    break;
  case RT_STRING:
    printf("\"%s\"", val->data.string_val);
    break;
  case RT_SYMBOL:
    printf("%s", val->data.symbol_val);
    break;
  case RT_KEYWORD:
    printf(":%s", val->data.keyword_val);
    break;
  case RT_NIL:
    printf("nil");
    break;
  case RT_LIST:
    rt_print_list_indent(val->data.list_val, indent);
    break;
  case RT_CLOSURE:
    if (val->data.closure_val->name)
      printf("%s/%d", val->data.closure_val->name,
             val->data.closure_val->arity);
    else
      printf("#<function/%d>", val->data.closure_val->arity);
    break;
  case RT_OPAQUE:
    printf("#<opaque:%p>", val->data.opaque_val);
    break;
  case RT_PROOF:
    printf("proof : %s",
           val->data.proof_val ? val->data.proof_val->conclusion : "?");
    break;
  case RT_CELL:
    rt_print_value_indent(val->data.cell.value, indent);
    break;
  case RT_BINDING:
    printf("%s : %s", val->data.binding.name, val->data.binding.type);
    break;
  case RT_RATIO:
    if (val->data.ratio_val.denominator == 1)
      printf("%" PRId64, val->data.ratio_val.numerator);
    else
      printf("%" PRId64 "/%" PRId64, val->data.ratio_val.numerator,
             val->data.ratio_val.denominator);
    break;
  case RT_ARRAY:
    printf("[");
    for (size_t i = 0; i < val->data.array_val.length; i++) {
      if (i > 0)
        printf(" ");
      rt_print_value_indent(val->data.array_val.elements[i]
                                ? val->data.array_val.elements[i]
                                : rt_value_nil(),
                            indent);
    }
    printf("]");
    break;
  case RT_SET: {
    RuntimeSet *s = val->data.set_val;
    printf("{");
    if (s && s->is_integer_range) {
      int64_t count = rt_set_count(s);
      if (s->range_has_end && count > 255) {
        rt_print_i64_grouped(s->range_start);
        if (s->range_step != 1) {
          putchar(',');
          rt_print_i64_grouped(s->range_start + s->range_step);
        }
        printf("..");
        rt_print_i64_grouped(s->range_end);
      } else {
        int first = 1;
        int64_t current = s->range_start;
        while (!rt_interrupted &&
               (!s->range_has_end ||
                (s->range_step > 0 ? current <= s->range_end
                                   : current >= s->range_end))) {
          if (!first)
            putchar(' ');
          rt_print_i64_grouped(current);
          first = 0;
          if ((current - s->range_start) % (s->range_step * 64) == 0)
            fflush(stdout);
          if ((s->range_step > 0 && current > INT64_MAX - s->range_step) ||
              (s->range_step < 0 && current < INT64_MIN - s->range_step))
            break;
          current += s->range_step;
        }
      }
      printf("}");
      break;
    }
    int first = 1;
    for (size_t i = 0; i < s->capacity; i++) {
      RuntimeValue *elem = s->buckets[i];
      if (elem && elem != TOMBSTONE) {
        if (!first)
          printf(" ");
        rt_print_value_indent(elem, indent);
        first = 0;
      }
    }
    printf("}");
    break;
  }
  case RT_MAP: {
    RuntimeMap *m = val->data.map_val;
    if (!m || m->count == 0) {
      printf("#{}");
      break;
    }

    /* Collect live entries */
    RuntimeMapEntry *entries[4096];
    int count = 0;
    for (size_t i = 0; i < m->capacity && count < 4095; i++) {
      RuntimeMapEntry *e = &m->buckets[i];
      if (e->key && e != MAP_TOMBSTONE)
        entries[count++] = e;
    }

    /* Measure max key width using snprintf into a scratch buffer */
    int max_key_w = 0;
    for (int i = 0; i < count; i++) {
      char buf[256];
      int w = 0;
      RuntimeValue *k = entries[i]->key;
      switch (k->type) {
      case RT_STRING:
        w = snprintf(buf, sizeof(buf), "\"%s\"", k->data.string_val);
        break;
      case RT_KEYWORD:
        w = snprintf(buf, sizeof(buf), "%s", k->data.keyword_val);
        break;
      case RT_SYMBOL:
        w = snprintf(buf, sizeof(buf), "%s", k->data.symbol_val);
        break;
      case RT_INT:
        w = snprintf(buf, sizeof(buf), "%" PRId64, k->data.int_val);
        break;
      case RT_BOOL:
        w = snprintf(buf, sizeof(buf), "%s",
                     k->data.int_val ? "true" : "false");
        break;
      case RT_FLOAT:
        w = snprintf(buf, sizeof(buf), "%g", k->data.float_val);
        break;
      default:
        w = 4;
        break;
      }
      if (w > max_key_w)
        max_key_w = w;
    }

    /* Print: first entry on same line as #{, rest indented to align */
    printf("#{");
    for (int i = 0; i < count; i++) {
      if (i > 0) {
        printf("\n  ");
      }
      RuntimeValue *k = entries[i]->key;
      int w = 0;
      switch (k->type) {
      case RT_STRING:
        w = printf("\"%s\"", k->data.string_val);
        break;
      case RT_KEYWORD:
        w = printf("%s", k->data.keyword_val);
        break;
      case RT_SYMBOL:
        w = printf("%s", k->data.symbol_val);
        break;
      case RT_INT:
        w = printf("%" PRId64, k->data.int_val);
        break;
      case RT_BOOL:
        w = printf("%s", k->data.int_val ? "true" : "false");
        break;
      case RT_FLOAT:
        w = printf("%g", k->data.float_val);
        break;
      default:
        rt_print_value_indent(k, indent);
        w = 4;
        break;
      }
      /* Pad key to max_key_w for value alignment */
      for (int s = w; s < max_key_w; s++)
        printf(" ");
      printf(" ");
      rt_print_value_indent(entries[i]->val, indent + max_key_w + 3);
    }
    printf("}");
    break;
  }

  case RT_BIGNUM: {
    char *s = mpz_get_str(NULL, 10, val->data.bignum_val);
    printf("%s", s);
    free(s);
    break;
  }
  case RT_THUNK:
    printf("<thunk>");
    break;
  case RT_VALUE_TYPE_COUNT:
    printf("#<invalid-runtime-value>");
    break;
  }
}

void rt_print_value(RuntimeValue *val) { rt_print_value_indent(val, 0); }

void rt_print_list_unbounded(RuntimeList *list) {
  rt_print_list_indent(rt_unbox_list((RuntimeValue *)list), 0);
  printf("\n");
}

void rt_print_list(RuntimeList *list) {
  rt_print_list_unbounded(rt_unbox_list((RuntimeValue *)list));
}

void rt_print_expanded(RuntimeValue *val) {
  rt_print_value_indent(val, 0);
  printf("\n");
}

///  Memory management
//
//  With the arena, hot-path objects are reclaimed wholesale on arena_reset().
//  The free() functions below only need to handle heap-allocated data that
//  lives OUTSIDE the arena (string contents, array element arrays, etc.).
//  They are kept for API compatibility but are mostly no-ops on the hot path.
//
void rt_thunk_free(RuntimeThunk *thunk) {
  // Arena-allocated — no-op. Kept for API compatibility.
  (void)thunk;
}

void rt_value_free(RuntimeValue *val) {
  if (!val)
    return;
  // Only free the heap-allocated payload inside the value.
  // The RuntimeValue struct itself is arena memory — do NOT free(val).
  if (allocation == RT_ALLOCATE_COLLECTED)
    return; /* the collector owns it */
  switch (val->type) {
  case RT_STRING:
    free(val->data.string_val);
    break;
  case RT_SYMBOL:
    free(val->data.symbol_val);
    break;
  case RT_KEYWORD:
    free(val->data.keyword_val);
    break;
  case RT_ARRAY:
    if (val->data.array_val.elements) {
      for (size_t i = 0; i < val->data.array_val.length; i++)
        rt_value_free(val->data.array_val.elements[i]);
      free(val->data.array_val.elements);
    }
    break;
  case RT_MAP:
    rt_map_free(val->data.map_val);
    break;
  case RT_BIGNUM:
    mpz_clear(val->data.bignum_val);
    free(val); // bignum is always heap-allocated
    break;
  case RT_PROOF:
    if (val->data.proof_val) {
      free(val->data.proof_val->conclusion);
      free(val->data.proof_val);
      val->data.proof_val = NULL;
    }
    break;
  case RT_BINDING:
    free(val->data.binding.name);
    free(val->data.binding.type);
    break;
  default:
    break;
  }
  // Do NOT free(val) — arena owns the struct
}

void rt_list_free(RuntimeList *list) {
  // Arena-allocated — no-op. Kept for API compatibility.
  (void)list;
}

/// Bignum

RuntimeValue *rt_value_bignum_from_i64(int64_t n) {
  RuntimeValue *v = heap_value();
  v->type = RT_BIGNUM;
  mpz_init_set_si(v->data.bignum_val, n);
  return v;
}

RuntimeValue *rt_value_bignum_from_str(const char *s) {
  RuntimeValue *v = heap_value();
  v->type = RT_BIGNUM;
  mpz_init_set_str(v->data.bignum_val, s, 10);
  return v;
}

static inline RuntimeValue *rt_int_add_safe(RuntimeValue *a, RuntimeValue *b) {
  // both RT_INT: check overflow via __builtin_add_overflow
  int64_t result;
  if (!__builtin_add_overflow(a->data.int_val, b->data.int_val, &result))
    return rt_value_int(result);
  // overflow — promote both to bignum and add
  RuntimeValue *ba = rt_value_bignum_from_i64(a->data.int_val);
  RuntimeValue *bb = rt_value_bignum_from_i64(b->data.int_val);
  return rt_bignum_add(ba, bb);
}

RuntimeValue *rt_bignum_add(RuntimeValue *a, RuntimeValue *b) {
  RuntimeValue *v = heap_value();
  v->type = RT_BIGNUM;
  mpz_init(v->data.bignum_val);
  mpz_add(v->data.bignum_val, a->data.bignum_val, b->data.bignum_val);
  return v;
}

/// Higher-order list operations

typedef struct {
  RuntimeList *rest;
  RT_UnaryFn fn;
  void *env;
} LazyMapEnv;
static RuntimeValue *_rt_lazy_map_tail_fn(void *e);

RuntimeList *rt_list_map(RuntimeList *list, void *env, RT_UnaryFn fn) {
  /* Accept RuntimeValue*(RT_LIST) or raw RuntimeList* */
  {
    int _tag = (int)((RuntimeValue *)list)->type;
    if (_tag >= 0 && _tag <= RT_CLOSURE && _tag == RT_LIST)
      list = ((RuntimeValue *)list)->data.list_val;
  }
  if (rt_list_is_empty_list(list))
    return rt_list_empty();

  ConsCell *c = heap_cons_cell();
  c->head_fn = NULL;
  c->head_env = NULL;
  {
    RuntimeValue *_a[] = {rt_list_car(list)};
    c->head_val = fn(env, 1, _a);
  }
  c->head_forced = 1;

  LazyMapEnv *lenv = lasting_alloc(sizeof(LazyMapEnv));
  lenv->rest = rt_list_cdr(list);
  lenv->fn = fn;
  lenv->env = env;
  c->tail_fn = _rt_lazy_map_tail_fn;
  c->tail_env = lenv;
  c->tail_val = NULL;
  c->tail_forced = 0;

  RuntimeList *lst = heap_list_wrapper();
  lst->cell = c;
  return lst;
}

static RuntimeValue *rt_apply_unary_closure(void *closure, int n,
                                            RuntimeValue **args) {
  return rt_closure_calln((RuntimeValue *)closure, n, args);
}

RuntimeValue *__rt_coll_map_closure(RuntimeValue *closure,
                                    RuntimeValue *collection) {
  if (!collection)
    return rt_value_nil();
  if (collection->type == RT_ARRAY) {
    RuntimeValue *out = rt_value_array(collection->data.array_val.length);
    for (size_t i = 0; i < collection->data.array_val.length; i++) {
      RuntimeValue *args[] = {collection->data.array_val.elements[i]};
      rt_array_set(out, i, rt_closure_calln(closure, 1, args));
    }
    return out;
  }
  if (collection->type == RT_LIST)
    return rt_value_list(rt_list_map(collection->data.list_val, closure,
                                     rt_apply_unary_closure));
  return rt_value_nil();
}

static RuntimeValue *_rt_lazy_map_tail_fn(void *e) {
  LazyMapEnv *env = (LazyMapEnv *)e;
  RuntimeValue *rv = heap_value();
  rv->type = RT_LIST;
  rv->data.list_val = rt_list_map(env->rest, env->env, env->fn);
  return rv;
}

RuntimeValue *rt_list_foldl(RuntimeList *list, RuntimeValue *init, void *env,
                            RT_BinaryFn fn) {
  {
    int _tag = (int)((RuntimeValue *)list)->type;
    if (_tag >= 0 && _tag <= RT_CLOSURE && _tag == RT_LIST)
      list = ((RuntimeValue *)list)->data.list_val;
  }
  RuntimeValue *acc = init;
  RuntimeList *cur = list;
  while (!rt_list_is_empty_list(cur)) {
    {
      RuntimeValue *_a[] = {acc, rt_list_car(cur)};
      acc = fn(env, 2, _a);
    }
    cur = rt_list_cdr(cur);
  }
  return acc;
}

RuntimeValue *rt_list_foldr(RuntimeList *list, RuntimeValue *init, void *env,
                            RT_BinaryFn fn) {
  RuntimeValue **stack = NULL;
  size_t count = 0, cap = 0;
  RuntimeList *cur = list;
  while (!rt_list_is_empty_list(cur)) {
    if (count >= cap) {
      cap = cap ? cap * 2 : 16;
      stack = realloc(stack, cap * sizeof(RuntimeValue *));
    }
    stack[count++] = rt_list_car(cur);
    cur = rt_list_cdr(cur);
  }
  RuntimeValue *acc = init;
  for (size_t i = count; i-- > 0;) {
    RuntimeValue *_a[] = {stack[i], acc};
    acc = fn(env, 2, _a);
  }
  free(stack);
  return acc;
}

typedef struct {
  RuntimeList *rest;
  RT_UnaryFn fn;
  void *env;
} LazyFilterEnv;
static RuntimeValue *_rt_lazy_filter_tail_fn(void *e);

RuntimeList *rt_list_filter(RuntimeList *list, void *env, RT_UnaryFn pred) {
  {
    int _tag = (int)((RuntimeValue *)list)->type;
    if (_tag >= 0 && _tag <= RT_CLOSURE && _tag == RT_LIST)
      list = ((RuntimeValue *)list)->data.list_val;
  }
  RuntimeList *cur = list;
  while (!rt_list_is_empty_list(cur)) {
    RuntimeValue *val = rt_list_car(cur);
    RuntimeValue *_pa[] = {val};
    RuntimeValue *result = pred(env, 1, _pa);
    if (rt_unbox_int(result) != 0) {
      ConsCell *c = heap_cons_cell();
      c->head_fn = NULL;
      c->head_env = NULL;
      c->head_val = val;
      c->head_forced = 1;

      LazyFilterEnv *fenv = lasting_alloc(sizeof(LazyFilterEnv));
      fenv->rest = rt_list_cdr(cur);
      fenv->fn = pred;
      fenv->env = env;
      c->tail_fn = _rt_lazy_filter_tail_fn;
      c->tail_env = fenv;
      c->tail_val = NULL;
      c->tail_forced = 0;

      RuntimeList *lst = heap_list_wrapper();
      lst->cell = c;
      return lst;
    }
    cur = rt_list_cdr(cur);
  }
  return rt_list_empty();
}

static RuntimeValue *_rt_lazy_filter_tail_fn(void *e) {
  LazyFilterEnv *fenv = (LazyFilterEnv *)e;
  RuntimeValue *rv = heap_value();
  rv->type = RT_LIST;
  rv->data.list_val = rt_list_filter(fenv->rest, fenv->env, fenv->fn);
  return rv;
}

RuntimeList *rt_list_zip(RuntimeList *a, RuntimeList *b) {
  {
    int _tag = (int)((RuntimeValue *)a)->type;
    if (_tag >= 0 && _tag <= RT_CLOSURE && _tag == RT_LIST)
      a = ((RuntimeValue *)a)->data.list_val;
  }
  {
    int _tag = (int)((RuntimeValue *)b)->type;
    if (_tag >= 0 && _tag <= RT_CLOSURE && _tag == RT_LIST)
      b = ((RuntimeValue *)b)->data.list_val;
  }
  RuntimeList *out = heap_list_wrapper();
  out->cell = NULL;
  RuntimeList *ca = a, *cb = b;
  RuntimeList *end = out;
  while (!rt_list_is_empty_list(ca) && !rt_list_is_empty_list(cb)) {
    // each element is a 2-element list: (a_i b_i)
    RuntimeList *pair = heap_list_wrapper();
    pair->cell = NULL;
    rt_list_append(pair, rt_list_car(ca));
    rt_list_append(pair, rt_list_car(cb));
    end = rt_list_append_end(end, rt_value_list(pair));
    ca = rt_list_cdr(ca);
    cb = rt_list_cdr(cb);
  }
  return out;
}

RuntimeList *rt_list_zipwith(RuntimeList *a, RuntimeList *b, void *env,
                             RT_BinaryFn fn) {
  {
    int _tag = (int)((RuntimeValue *)a)->type;
    if (_tag >= 0 && _tag <= RT_CLOSURE && _tag == RT_LIST)
      a = ((RuntimeValue *)a)->data.list_val;
  }
  {
    int _tag = (int)((RuntimeValue *)b)->type;
    if (_tag >= 0 && _tag <= RT_CLOSURE && _tag == RT_LIST)
      b = ((RuntimeValue *)b)->data.list_val;
  }
  RuntimeList *out = heap_list_wrapper();
  out->cell = NULL;
  RuntimeList *ca = a, *cb = b;
  RuntimeList *end = out;
  while (!rt_list_is_empty_list(ca) && !rt_list_is_empty_list(cb)) {
    RuntimeValue *_a[] = {rt_list_car(ca), rt_list_car(cb)};
    RuntimeValue *val = fn(env, 2, _a);
    end = rt_list_append_end(end, val);
    ca = rt_list_cdr(ca);
    cb = rt_list_cdr(cb);
  }
  return out;
}

///  Ratio / Array
// (heap-allocated — long-lived, not on hot path)

static int64_t gcd(int64_t a, int64_t b) {
  if (a < 0)
    a = -a;
  if (b < 0)
    b = -b;
  while (b) {
    int64_t t = b;
    b = a % b;
    a = t;
  }
  return a;
}

RuntimeValue *rt_value_ratio(int64_t n, int64_t d) {
  if (d == 0) {
    (void)mon_diag_emit(stderr, NULL, MON_DIAG_RUNTIME_DIVISION_BY_ZERO, NULL,
                        0, 0, 0, 0, "division by zero");
    exit(1);
  }
  if (d < 0) {
    n = -n;
    d = -d;
  }
  int64_t g = gcd(n, d);
  if (g > 1) {
    n /= g;
    d /= g;
  }
  RuntimeValue *v = heap_value();
  v->type = RT_RATIO;
  v->data.ratio_val.numerator = n;
  v->data.ratio_val.denominator = d;
  return v;
}

RuntimeValue *rt_value_array(size_t length) {
  RuntimeValue *v = heap_value();
  v->type = RT_ARRAY;
  v->data.array_val.length = length;
  v->data.array_val.elements = calloc(length, sizeof(RuntimeValue *));
  return v;
}

void rt_array_set(RuntimeValue *array, size_t index, RuntimeValue *value) {
  if (!array || array->type != RT_ARRAY)
    return;
  if (index >= array->data.array_val.length) {
    (void)mon_diag_emit(stderr, NULL,
                        MON_DIAG_RUNTIME_ARRAY_INDEX_OUT_OF_BOUNDS, NULL, 0, 0,
                        0, 0, "array index out of bounds");
    exit(1);
  }
  /* An array that has left the arena must not refer back into it, and one
   * that has a heap copy is the same object as that copy. */
  if (arena_contains(&g_eval_arena, array)) {
    array->data.array_val.elements[index] = value;
    array = moved_find(array);
    if (!array)
      return;
  }
  array->data.array_val.elements[index] = rt_survive(value);
}

RuntimeValue *rt_array_get(RuntimeValue *array, size_t index) {
  if (!array || array->type != RT_ARRAY)
    return rt_value_nil();
  if (index >= array->data.array_val.length)
    return rt_value_nil();
  RuntimeValue *v = array->data.array_val.elements[index];
  return v ? v : rt_value_nil();
}

int64_t rt_array_length(RuntimeValue *array) {
  if (!array || array->type != RT_ARRAY)
    return 0;
  return (int64_t)array->data.array_val.length;
}

static RuntimeValue *rt_matrix_generate_level(const int64_t *dimensions,
                                              size_t rank, size_t axis,
                                              RuntimeValue *callback,
                                              RuntimeValue **indices) {
  if (axis == rank)
    return rt_closure_calln(callback, (int)rank, indices);

  RuntimeList *items = rt_list_new();
  if (!items)
    return rt_value_nil();
  RuntimeList *end = items;
  for (int64_t index = 0; index < dimensions[axis]; index++) {
    indices[axis] = rt_value_int(index);
    RuntimeValue *item =
        rt_matrix_generate_level(dimensions, rank, axis + 1, callback, indices);
    if (!item)
      return rt_value_nil();
    end = rt_list_append_end(end, item);
  }
  return rt_value_list(items);
}

RuntimeValue *rt_matrix_generate(RuntimeValue *dimensions,
                                 RuntimeValue *callback) {
  if (!dimensions || !callback || (callback->type != RT_CLOSURE) ||
      (dimensions->type != RT_ARRAY && dimensions->type != RT_LIST))
    return rt_value_nil();

  int64_t rank = dimensions->type == RT_ARRAY
                     ? rt_array_length(dimensions)
                     : rt_list_length(rt_unbox_list(dimensions));
  if (rank <= 0 || rank > 32)
    return rt_value_nil();

  int64_t *extents = malloc((size_t)rank * sizeof(*extents));
  RuntimeValue **indices = malloc((size_t)rank * sizeof(*indices));
  if (!extents || !indices) {
    free(extents);
    free(indices);
    return rt_value_nil();
  }
  RuntimeList *dimension_list =
      dimensions->type == RT_LIST ? rt_unbox_list(dimensions) : NULL;
  for (int64_t axis = 0; axis < rank; axis++) {
    RuntimeValue *extent = dimensions->type == RT_ARRAY
                               ? rt_array_get(dimensions, (size_t)axis)
                               : rt_list_nth(dimension_list, axis);
    if (!extent) {
      free(extents);
      free(indices);
      return rt_value_nil();
    }
    extents[axis] = rt_unbox_int(extent);
    if (extents[axis] < 0) {
      free(extents);
      free(indices);
      return rt_value_nil();
    }
  }

  RuntimeValue *result =
      rt_matrix_generate_level(extents, (size_t)rank, 0, callback, indices);
  free(extents);
  free(indices);
  return result;
}

RuntimeValue *rt_ratio_from_int(int64_t n) { return rt_value_ratio(n, 1); }

RuntimeValue *rt_ratio_add(RuntimeValue *a, RuntimeValue *b) {
  int64_t n = a->data.ratio_val.numerator * b->data.ratio_val.denominator +
              b->data.ratio_val.numerator * a->data.ratio_val.denominator;
  int64_t d = a->data.ratio_val.denominator * b->data.ratio_val.denominator;
  return rt_value_ratio(n, d);
}
RuntimeValue *rt_ratio_sub(RuntimeValue *a, RuntimeValue *b) {
  int64_t n = a->data.ratio_val.numerator * b->data.ratio_val.denominator -
              b->data.ratio_val.numerator * a->data.ratio_val.denominator;
  int64_t d = a->data.ratio_val.denominator * b->data.ratio_val.denominator;
  return rt_value_ratio(n, d);
}
RuntimeValue *rt_ratio_mul(RuntimeValue *a, RuntimeValue *b) {
  return rt_value_ratio(
      a->data.ratio_val.numerator * b->data.ratio_val.numerator,
      a->data.ratio_val.denominator * b->data.ratio_val.denominator);
}
RuntimeValue *rt_ratio_div(RuntimeValue *a, RuntimeValue *b) {
  return rt_value_ratio(
      a->data.ratio_val.numerator * b->data.ratio_val.denominator,
      a->data.ratio_val.denominator * b->data.ratio_val.numerator);
}
int64_t rt_ratio_to_int(RuntimeValue *r) {
  return r->data.ratio_val.numerator / r->data.ratio_val.denominator;
}
double rt_ratio_to_float(RuntimeValue *r) {
  return (double)r->data.ratio_val.numerator /
         (double)r->data.ratio_val.denominator;
}

static void _print_i128_digits(__int128 v) {
  if (v > 9)
    _print_i128_digits(v / 10);
  printf("%d", (int)(v % 10));
}

static void _print_u128_digits(unsigned __int128 v) {
  if (v > 9)
    _print_u128_digits(v / 10);
  printf("%d", (int)(v % 10));
}

void __print_i128(__int128 v) {
  if (v < 0) {
    printf("-");
    _print_i128_digits(-v);
  } else {
    _print_i128_digits(v);
  }
  printf("\n");
}

void __print_u128(unsigned __int128 v) {
  _print_u128_digits(v);
  printf("\n");
}

// Called directly from JIT code — builds a RuntimeValue* list from an AST*
// entirely in C so all allocations use heap (survive arena reset).

#define HEAP_VAL() ((RuntimeValue *)heap_value())
#define HEAP_LIST()                                                            \
  ({                                                                           \
    RuntimeList *_l = heap_list_wrapper();                             \
    _l->cell = NULL;                                                           \
    _l;                                                                        \
  })
#define WRAP_LIST(lst)                                                         \
  ({                                                                           \
    RuntimeValue *_v = HEAP_VAL();                                             \
    _v->type = RT_LIST;                                                        \
    _v->data.list_val = (lst);                                                 \
    _v;                                                                        \
  })
#define HEAP_SYM(s)                                                            \
  ({                                                                           \
    RuntimeValue *_v = HEAP_VAL();                                             \
    _v->type = RT_SYMBOL;                                                      \
    _v->data.symbol_val = lasting_string(s);                                           \
    _v;                                                                        \
  })

static void heap_list_append(RuntimeList *list, RuntimeValue *value) {
  ConsCell *new_c = heap_cons_cell();
  new_c->head_fn = NULL;
  new_c->head_env = NULL;
  new_c->head_val = value;
  new_c->head_forced = 1;
  new_c->tail_fn = NULL;
  new_c->tail_env = NULL;
  new_c->tail_val = NULL;
  new_c->tail_forced = 1;

  if (list->cell == NULL) {
    list->cell = new_c;
    return;
  }

  RuntimeList *cur = list;
  while (1) {
    ConsCell *cc = cur->cell;
    if (!cc)
      break;
    RuntimeValue *tv = cc->tail_val;
    if (!tv || tv->type == RT_NIL ||
        (tv->type == RT_LIST && rt_list_is_empty_list(tv->data.list_val))) {
      RuntimeValue *link = heap_value();
      link->type = RT_LIST;
      link->data.list_val = heap_list_wrapper();
      link->data.list_val->cell = new_c;
      cc->tail_val = link;
      cc->tail_forced = 1;
      return;
    }
    if (tv->type == RT_LIST) {
      cur = tv->data.list_val;
      continue;
    }
    break;
  }
}

RuntimeValue *rt_ast_to_runtime_value(AST *ast) {
  if (!ast) {
    RuntimeValue *v = HEAP_VAL();
    v->type = RT_NIL;
    return v;
  }

  switch (ast->type) {
  case AST_NUMBER: {
    bool is_float = false;
    if (ast->literal_str) {
      const char *s = ast->literal_str;
      while (*s) {
        if (*s == '.' || *s == 'e' || *s == 'E') {
          is_float = true;
          break;
        }
        s++;
      }
    } else {
      is_float = (ast->number != (double)(int64_t)ast->number);
    }
    RuntimeValue *v = HEAP_VAL();
    if (is_float) {
      v->type = RT_FLOAT;
      v->data.float_val = ast->number;
    } else {
      v->type = RT_INT;
      v->data.int_val = (int64_t)ast->number;
    }
    return v;
  }
  case AST_SYMBOL:
    return HEAP_SYM(ast->symbol);
  case AST_STRING: {
    RuntimeValue *v = HEAP_VAL();
    v->type = RT_STRING;
    v->data.string_val = strdup(ast->string);
    return v;
  }
  case AST_CHAR: {
    RuntimeValue *v = HEAP_VAL();
    v->type = RT_CHAR;
    v->data.char_val = ast->character;
    return v;
  }
  case AST_KEYWORD: {
    RuntimeValue *v = HEAP_VAL();
    v->type = RT_KEYWORD;
    v->data.keyword_val = strdup(ast->keyword);
    return v;
  }
  case AST_RATIO: {
    RuntimeValue *v = HEAP_VAL();
    v->type = RT_RATIO;
    v->data.ratio_val.numerator = ast->ratio.numerator;
    v->data.ratio_val.denominator = ast->ratio.denominator;
    return v;
  }
  case AST_LIST: {
    RuntimeList *lst = HEAP_LIST();
    for (size_t i = 0; i < ast->list.count; i++)
      heap_list_append(lst, rt_ast_to_runtime_value(ast->list.items[i]));
    return WRAP_LIST(lst);
  }
  case AST_ARRAY: {
    RuntimeValue *v = rt_value_array(ast->array.element_count);
    for (size_t i = 0; i < ast->array.element_count; i++)
      rt_array_set(v, i, rt_ast_to_runtime_value(ast->array.elements[i]));
    return v;
  }
  case AST_LAMBDA: {
    RuntimeList *lst = HEAP_LIST();
    heap_list_append(lst, HEAP_SYM("lambda"));

    // params sublist
    RuntimeList *params = HEAP_LIST();
    for (int i = 0; i < ast->lambda.param_count; i++)
      heap_list_append(params, HEAP_SYM(ast->lambda.params[i].name));
    heap_list_append(lst, WRAP_LIST(params));

    // body exprs
    for (int i = 0; i < ast->lambda.body_count; i++)
      heap_list_append(lst, rt_ast_to_runtime_value(ast->lambda.body_exprs[i]));
    return WRAP_LIST(lst);
  }

  case AST_LAYOUT: {
    RuntimeList *lst = HEAP_LIST();
    heap_list_append(lst, HEAP_SYM("layout"));
    heap_list_append(lst, HEAP_SYM(ast->layout.name));
    for (int i = 0; i < ast->layout.field_count; i++) {
      ASTLayoutField *f = &ast->layout.fields[i];
      RuntimeList *field = HEAP_LIST();
      heap_list_append(field, HEAP_SYM(f->name));
      heap_list_append(field, HEAP_SYM("::"));
      if (f->is_array) {
        RuntimeList *arr = HEAP_LIST();
        heap_list_append(arr, HEAP_SYM(f->array_elem ? f->array_elem : "?"));
        char size_buf[32];
        snprintf(size_buf, sizeof(size_buf), "%d", f->array_size);
        heap_list_append(arr, HEAP_SYM(size_buf));
        heap_list_append(field, WRAP_LIST(arr));
      } else {
        heap_list_append(field, HEAP_SYM(f->type_name ? f->type_name : "?"));
      }
      heap_list_append(lst, WRAP_LIST(field));
    }
    if (ast->layout.packed) {
      heap_list_append(lst, HEAP_SYM(":packed"));
      heap_list_append(lst, HEAP_SYM("True"));
    }
    if (ast->layout.align) {
      char align_buf[32];
      snprintf(align_buf, sizeof(align_buf), "%d", ast->layout.align);
      heap_list_append(lst, HEAP_SYM(":align"));
      heap_list_append(lst, HEAP_SYM(align_buf));
    }
    return WRAP_LIST(lst);
  }

  case AST_PMATCH: {
    // Represent pmatch as a list of (pattern -> body) pairs
    RuntimeList *lst = HEAP_LIST();
    for (int i = 0; i < ast->pmatch.clause_count; i++) {
      ASTPMatchClause *cl = &ast->pmatch.clauses[i];
      RuntimeList *clause = HEAP_LIST();
      // patterns
      for (int j = 0; j < cl->pattern_count; j++) {
        ASTPattern *pat = &cl->patterns[j];
        if (pat->kind == PAT_VALUE_EXPR) {
          RuntimeList *value_pattern = HEAP_LIST();
          heap_list_append(value_pattern, HEAP_SYM("="));
          heap_list_append(value_pattern,
                           rt_ast_to_runtime_value(pat->value_expr));
          heap_list_append(clause, WRAP_LIST(value_pattern));
          continue;
        }
        RuntimeValue *pv = HEAP_VAL();
        pv->type = RT_SYMBOL;
        switch (pat->kind) {
        case PAT_WILDCARD:
          pv->data.symbol_val = strdup("_");
          break;
        case PAT_VAR:
          pv->data.symbol_val = strdup(pat->var_name);
          break;
        case PAT_LITERAL_INT: {
          char buf[32];
          snprintf(buf, sizeof(buf), "%lld", (long long)pat->lit_value);
          pv->data.symbol_val = lasting_string(buf);
          break;
        }
        case PAT_LITERAL_NIL:
          pv->data.symbol_val = strdup("nil");
          break;
        case PAT_LIST_EMPTY:
          pv->data.symbol_val = strdup("[]");
          break;
        default:
          pv->data.symbol_val = strdup("_");
          break;
        }
        heap_list_append(clause, pv);
      }
      heap_list_append(clause, HEAP_SYM("->"));
      heap_list_append(clause, rt_ast_to_runtime_value(cl->body));
      heap_list_append(lst, WRAP_LIST(clause));
    }
    return WRAP_LIST(lst);
  }

  default: {
    return HEAP_SYM("<unknown>");
  }
  }
}

#undef HEAP_VAL
#undef HEAP_LIST
#undef WRAP_LIST
#undef HEAP_SYM
