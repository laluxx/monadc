# /// Makefile — standalone Monad Emit build and release contract
# //// Toolchain and build graph
CC ?= cc
AR ?= ar
PYTHON ?= python3
BUILD ?= build
JOBS ?= 8
CFLAGS ?= -std=gnu11 -O2 -g -Wall -Wextra -Werror
CPPFLAGS ?= -I.
LDLIBS ?= -lm -ldl -pthread
ARFLAGS = rcsD

SOURCES := $(sort $(wildcard *.c))
OBJECTS := $(patsubst %.c,$(BUILD)/%.o,$(SOURCES))
DEPS := $(OBJECTS:.o=.d)
LIBRARY := $(BUILD)/libmonad_emit.a
TEST_SOURCES := $(sort $(wildcard tests/test_*.c))
TEST_BINS := $(patsubst tests/%.c,$(BUILD)/%,$(TEST_SOURCES))
TEST_ENV ?=
ORACLE := $(BUILD)/oracle_driver
ANALYZE_SOURCES ?= binary.c runtime_abi.c opt_pipeline.c opt_sroa.c \
	opt_facts.c opt_algebraic.c opt_loop_unroll.c opt_profile_layout.c \
	verify.c machine.c

.PHONY: all test check syntax tests audit oracle analyze analyze-all \
	check-gcc check-clang sanitize coverage fuzz-mdir release-check clean

all: $(LIBRARY)

$(BUILD):
	mkdir -p $@

$(BUILD)/%.o: %.c | $(BUILD)
	$(CC) $(CPPFLAGS) $(CFLAGS) -MMD -MP -c $< -o $@

$(LIBRARY): $(OBJECTS)
	$(AR) $(ARFLAGS) $@ $^

-include $(DEPS)

# //// Fast local contracts
syntax:
	@set -e; for f in $(SOURCES) $(TEST_SOURCES) tests/oracle_driver.c; do \
	  $(CC) $(CPPFLAGS) -std=gnu11 -Wall -Wextra -Werror -fsyntax-only $$f; \
	done

$(BUILD)/test_%: tests/test_%.c $(LIBRARY)
	$(CC) $(CPPFLAGS) $(CFLAGS) $< $(LIBRARY) $(LDLIBS) -o $@

tests: $(TEST_BINS)
	@set -e; for t in $(TEST_BINS); do $(TEST_ENV) ./$$t; done

audit:
	$(PYTHON) tests/audit_tree.py

test check: syntax audit tests

# //// Native semantic oracle
$(ORACLE): tests/oracle_driver.c $(LIBRARY)
	$(CC) $(CPPFLAGS) $(CFLAGS) $< $(LIBRARY) $(LDLIBS) -o $@

oracle: $(ORACLE)
	./$(ORACLE)

# //// Independent compiler and sanitizer gates
check-gcc:
	$(MAKE) BUILD=build/gcc CC=gcc \
	  CFLAGS='-std=gnu11 -O2 -g -Wall -Wextra -Werror' check

check-clang:
	$(MAKE) BUILD=build/clang CC=clang \
	  CFLAGS='-std=gnu11 -O2 -g -Wall -Wextra -Wpedantic -Werror' check

sanitize:
	$(MAKE) BUILD=build/sanitize CC=clang \
	  CFLAGS='-std=gnu11 -O1 -g -Wall -Wextra -Wpedantic -Werror -fno-omit-frame-pointer -fno-sanitize-recover=all -fsanitize=address,undefined' \
	  TEST_ENV='MONAD_EMIT_TEST_PROGRAMS=8 MONAD_EMIT_TEST_INPUTS=8' check

# //// Static analysis
analyze:
	@set -e; for f in $(ANALYZE_SOURCES); do \
	  echo "ANALYZE $$f"; \
	  clang --analyze $(CPPFLAGS) -std=gnu11 -Wall -Wextra -Wpedantic -Werror $$f; \
	done

analyze-all:
	@set -e; for f in $(SOURCES); do \
	  echo "ANALYZE $$f"; \
	  clang --analyze $(CPPFLAGS) -std=gnu11 -Wall -Wextra -Wpedantic -Werror $$f; \
	done

# //// Coverage and hostile-input fuzzing
coverage:
	$(MAKE) BUILD=build/coverage CC=gcc \
	  CFLAGS='-std=gnu11 -O0 -g -Wall -Wextra -Werror --coverage' \
	  LDLIBS='$(LDLIBS) --coverage' check
	@echo 'coverage data written under build/coverage'

fuzz-mdir:
	$(MAKE) BUILD=build/fuzz CC=clang \
	  CFLAGS='-std=gnu11 -O1 -g -Wall -Wextra -Wpedantic -Werror -fno-omit-frame-pointer -fno-sanitize-recover=all -fsanitize=fuzzer-no-link,address,undefined' all
	clang $(CPPFLAGS) -std=gnu11 -O1 -g -fno-omit-frame-pointer \
	  -fsanitize=fuzzer,address,undefined tests/fuzz_mdir.c \
	  build/fuzz/libmonad_emit.a $(LDLIBS) -o build/fuzz/fuzz_mdir
	@echo 'run with: build/fuzz/fuzz_mdir -max_total_time=30'

# //// Release handoff gate
# Keep each configuration in an independent build directory so release checks do
# not race through shared objects or silently reuse incompatible instrumentation.
release-check: audit check-gcc check-clang sanitize analyze
	$(MAKE) BUILD=build/release CC=gcc \
	  CFLAGS='-std=gnu11 -O2 -g -Wall -Wextra -Werror' check oracle

clean:
	rm -rf build
