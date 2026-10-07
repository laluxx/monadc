/* The complete Monad embedding tutorial: one owner, one typed binding, one
 * direct native call. Build against an installed SDK with
 *   cc embedding.c -lmonad-embed -pthread
 * or open the file inside the checkout with no flags at all. */
#if __has_include(<monad/monad.h>)
#include <monad/monad.h>
#elif __has_include("../../src/embed/include/monad/monad.h")
#include "../../src/embed/include/monad/monad.h"
#else
#error "install the Monad SDK, or open this file from the checkout tree"
#endif

#include <stdio.h>

static int64_t double_value(int64_t x) { return 2 * x; }

static int fail(const char *what, monad_error_t *error) {
    fprintf(stderr, "%s failed: %s\n", what,
            error->message ? error->message : "unknown error");
    return 1;
}

int main(void) {
    monad_error_t error = {0};
    monad_t *monad = NULL;
    if (monad_open(&monad, &error) != MONAD_OK)
        return fail("open", &error);

    /* Registration validates the signature once; the hot path stays a
     * plain C call through the function pointer found below. */
    if (monad_define_i64_function(monad, "double", double_value,
                                  "doubles an integer", &error) != MONAD_OK) {
        monad_close(monad, &(monad_error_t){0});
        return fail("define", &error);
    }

    monad_i64_function_t double_fn = NULL;
    if (monad_find_i64_function(monad, "double", &double_fn, &error)
            != MONAD_OK) {
        monad_close(monad, &(monad_error_t){0});
        return fail("find", &error);
    }

    printf("double(21) = %lld\n", (long long)double_fn(21));

    /* Close releases every binding, detaches, and destroys the runtime. */
    if (monad_close(monad, &error) != MONAD_OK)
        return fail("close", &error);
    return 0;
}
