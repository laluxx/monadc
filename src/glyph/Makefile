CC ?= cc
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

.PHONY: all clean test qtt-native-check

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
	rm -f $(OBJ) libglyph.a tests/test_kernel tests/test_qtt_import tests/test_render tests/test_instance_schema tests/test_qtt_native tests/monad_qtt_mock.o
