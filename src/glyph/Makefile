CC ?= cc
# Standalone Glyph is independent of Emit. The explicit integration gate uses
# the sibling subsystem only when requested.
EMIT_ROOT ?= ../emit
EMIT_BUILD ?= build
CFLAGS ?= -std=c11 -O2 -g -Wall -Wextra -Wpedantic -Werror
CPPFLAGS ?= -Iinclude -Isrc

SRC := \
	src/util.c \
	src/sha256.c \
	src/hash.c \
	src/schema.c \
	src/builder.c \
	src/seal.c \
	src/verify.c \
	src/diagnostic.c \
	src/qtt_import.c \
	src/render.c
OBJ := $(SRC:.c=.o)

.PHONY: all clean test qtt-native-check emit-bridge-check

all: libglyph.a

libglyph.a: $(OBJ)
	ar rcs $@ $^

src/%.o: src/%.c include/glyph/glyph.h src/glyph_internal.h
	$(CC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@

tests/test_kernel: tests/test_kernel.c libglyph.a
	$(CC) $(CPPFLAGS) $(CFLAGS) -DGLYPH_TESTING $< libglyph.a -o $@

tests/test_qtt_import: tests/test_qtt_import.c libglyph.a
	$(CC) $(CPPFLAGS) $(CFLAGS) -DGLYPH_TESTING $< libglyph.a -o $@

tests/test_render: tests/test_render.c libglyph.a
	$(CC) $(CPPFLAGS) $(CFLAGS) -DGLYPH_TESTING $< libglyph.a -o $@

tests/test_instance_schema: tests/test_instance_schema.c libglyph.a
	$(CC) $(CPPFLAGS) $(CFLAGS) -DGLYPH_TESTING $< libglyph.a -o $@

tests/monad_qtt_mock.o: integration/monad_qtt.c include/glyph/glyph_qtt_native.h include/glyph/glyph.h tests/qtt_mock/qtt/semantic_ir.h
	$(CC) -Itests/qtt_mock -Iinclude $(CFLAGS) -c integration/monad_qtt.c -o $@

tests/test_qtt_native: tests/test_qtt_native.c tests/monad_qtt_mock.o libglyph.a
	$(CC) -Itests/qtt_mock -Iinclude -Isrc $(CFLAGS) $< tests/monad_qtt_mock.o libglyph.a -o $@

# Verified Glyph -> operational IR -> machine IR integration. This intentionally
# does not belong to the kernel-only test target: Glyph remains buildable by
# itself, while integration must link both independently built libraries.
tests/test_glyph_emit: tests/test_glyph_emit.c integration/glyph_emit.c libglyph.a include/glyph/glyph_emit.h $(EMIT_ROOT)/$(EMIT_BUILD)/libmonad_emit.a
	$(CC) $(CPPFLAGS) -I$(EMIT_ROOT) $(CFLAGS) \
		tests/test_glyph_emit.c integration/glyph_emit.c libglyph.a \
		$(EMIT_ROOT)/$(EMIT_BUILD)/libmonad_emit.a -lm -ldl -pthread -o $@

tests/qtt_native_stubs.o: tests/test_qtt_native.c include/glyph/glyph_qtt_native.h
	$(CC) -Itests/qtt_mock $(CPPFLAGS) $(CFLAGS) -Dmain=glyph_qtt_fixture_main \
		-c tests/test_qtt_native.c -o $@

tests/test_glyph_emit_artifact: tests/test_glyph_emit_artifact.c integration/glyph_emit_artifact.c integration/glyph_emit.c tests/monad_qtt_mock.o tests/qtt_native_stubs.o libglyph.a include/glyph/glyph_emit.h $(EMIT_ROOT)/$(EMIT_BUILD)/libmonad_emit.a
	$(CC) -Itests/qtt_mock $(CPPFLAGS) -I$(EMIT_ROOT) $(CFLAGS) \
		tests/test_glyph_emit_artifact.c integration/glyph_emit_artifact.c \
		integration/glyph_emit.c tests/monad_qtt_mock.o tests/qtt_native_stubs.o libglyph.a \
		$(EMIT_ROOT)/$(EMIT_BUILD)/libmonad_emit.a -lm -ldl -pthread -o $@

# Refresh the independently maintained Emit library before deciding whether a
# bridge test needs relinking. A stale test binary must never be a green gate.
$(EMIT_ROOT)/$(EMIT_BUILD)/libmonad_emit.a:
	$(MAKE) -C $(EMIT_ROOT) BUILD=$(EMIT_BUILD) all
	@test -f $@

emit-bridge-check:
	$(MAKE) -C $(EMIT_ROOT) BUILD=$(EMIT_BUILD) all
	$(MAKE) tests/test_glyph_emit tests/test_glyph_emit_artifact
	./tests/test_glyph_emit
	./tests/test_glyph_emit_artifact

# Compile the production bridge against the real Monad source tree. QTT_ROOT is
# the directory that contains qtt/, reader.h, types.h and effects/.
qtt-native-check: libglyph.a
	@test -n "$(QTT_ROOT)" || { echo "set QTT_ROOT=/path/to/monad/src" >&2; exit 2; }
	$(CC) -Iinclude -I$(QTT_ROOT) $(CFLAGS) -c integration/monad_qtt.c -o /tmp/glyph-monad-qtt-check.o
	rm -f /tmp/glyph-monad-qtt-check.o

test: tests/test_kernel tests/test_qtt_import tests/test_render tests/test_instance_schema tests/test_qtt_native
	./tests/test_kernel
	./tests/test_qtt_import
	./tests/test_render
	./tests/test_instance_schema
	./tests/test_qtt_native

clean:
	rm -f $(OBJ) libglyph.a tests/test_kernel tests/test_qtt_import tests/test_render tests/test_instance_schema tests/test_qtt_native tests/test_glyph_emit tests/test_glyph_emit_artifact tests/qtt_native_stubs.o tests/monad_qtt_mock.o
