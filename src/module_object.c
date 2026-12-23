#include "module_object.h"
#include "compat.h"

#include <llvm-c/Core.h>
#include <llvm-c/Object.h>

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#if !defined(_WIN32)
#include <elf.h>
#endif

static bool metadata_name(const char *name) {
    return name && (!strcmp(name, ".monad.mqti") ||
                    !strcmp(name, ".monad.sema") ||
                    !strcmp(name, ".monad.info"));
}

bool monad_object_read_section(const char *module_path,
                               const char *section_name,
                               unsigned char **data, size_t *size) {
    if (!module_path || !metadata_name(section_name) || !data || !size)
        return false;
    *data = NULL;
    *size = 0;
    LLVMMemoryBufferRef buffer = NULL;
    char *error = NULL;
    if (LLVMCreateMemoryBufferWithContentsOfFile(module_path, &buffer,
                                                 &error)) {
        if (error) LLVMDisposeMessage(error);
        return false;
    }
    LLVMBinaryRef binary = LLVMCreateBinary(buffer, NULL, &error);
    if (error) LLVMDisposeMessage(error);
    bool ok = false;
    unsigned char *copy = NULL;
    size_t copied = 0;
    unsigned matches = 0;
    if (binary &&
        (LLVMBinaryGetType(binary) == LLVMBinaryTypeCOFF ||
         LLVMBinaryGetType(binary) == LLVMBinaryTypeELF64L ||
         LLVMBinaryGetType(binary) == LLVMBinaryTypeELF64B ||
         LLVMBinaryGetType(binary) == LLVMBinaryTypeELF32L ||
         LLVMBinaryGetType(binary) == LLVMBinaryTypeELF32B)) {
        LLVMSectionIteratorRef section = LLVMObjectFileCopySectionIterator(binary);
        if (section) {
            while (!LLVMObjectFileIsSectionIteratorAtEnd(binary, section)) {
                const char *name = LLVMGetSectionName(section);
                if (name && strcmp(name, section_name) == 0) {
                    matches++;
                    uint64_t length = LLVMGetSectionSize(section);
                    const char *contents = LLVMGetSectionContents(section);
                    if (matches != 1 || length == 0 ||
                        length > 64u * 1024u * 1024u || !contents)
                        break;
                    copied = (size_t)length;
                    copy = malloc(copied);
                    if (!copy) break;
                    memcpy(copy, contents, copied);
                }
                LLVMMoveToNextSection(section);
            }
            ok = matches == 1 && copy &&
                LLVMObjectFileIsSectionIteratorAtEnd(binary, section);
            LLVMDisposeSectionIterator(section);
        }
    }
    if (binary) LLVMDisposeBinary(binary);
    LLVMDisposeMemoryBuffer(buffer);
    if (!ok) {
        free(copy);
        return false;
    }
    *data = copy;
    *size = copied;
    return true;
}

static char *option_with_path(const char *option, const char *path) {
    size_t a = strlen(option), b = strlen(path);
    if (a > SIZE_MAX - b - 1) return NULL;
    char *value = malloc(a + b + 1);
    if (!value) return NULL;
    memcpy(value, option, a);
    memcpy(value + a, path, b + 1);
    return value;
}

static bool read_payload(const char *path, unsigned char **out, size_t *size) {
    *out = NULL;
    *size = 0;
    FILE *file = fopen(path, "rb");
    if (!file) return false;
    struct stat info;
    bool ok = fstat(fileno(file), &info) == 0 && info.st_size > 0 &&
        (uint64_t)info.st_size <= 64u * 1024u * 1024u;
    unsigned char *bytes = ok ? malloc((size_t)info.st_size) : NULL;
    ok = ok && bytes &&
        fread(bytes, 1, (size_t)info.st_size, file) == (size_t)info.st_size;
    fclose(file);
    if (!ok) { free(bytes); return false; }
    *out = bytes;
    *size = (size_t)info.st_size;
    return ok;
}

static bool read_native_object(const char *path, unsigned char **out,
                               size_t *size, mode_t *mode) {
    *out = NULL;
    *size = 0;
    FILE *file = fopen(path, "rb");
    if (!file) return false;
    struct stat info;
    bool ok = fstat(fileno(file), &info) == 0 && info.st_size > 0 &&
        (uint64_t)info.st_size <= 512u * 1024u * 1024u;
    unsigned char *bytes = ok ? malloc((size_t)info.st_size) : NULL;
    ok = ok && bytes &&
        fread(bytes, 1, (size_t)info.st_size, file) == (size_t)info.st_size;
    fclose(file);
    if (!ok) { free(bytes); return false; }
    *out = bytes;
    *size = (size_t)info.st_size;
    *mode = info.st_mode;
    return ok;
}

static bool range_ok(uint64_t offset, uint64_t length, size_t total) {
    return offset <= total && length <= total - offset;
}

typedef struct {
    unsigned char magic[8];
    uint32_t version;
    uint32_t flags;
    uint64_t native_digest;
    uint64_t mqti_digest;
    uint64_t sema_digest;
    uint32_t native_section_count;
    uint32_t reserved;
} MonadObjectInfo;

enum { MONAD_OBJECT_INFO_VERSION = 2, MONAD_OBJECT_HAS_SEMA = 1 };

static uint64_t digest_bytes(uint64_t hash, const void *data, size_t size) {
    const unsigned char *bytes = data;
    for (size_t i = 0; i < size; i++) {
        hash ^= bytes[i];
        hash *= UINT64_C(1099511628211);
    }
    return hash;
}

static uint64_t payload_digest(const void *data, size_t size) {
    return digest_bytes(UINT64_C(1469598103934665603), data, size);
}

static const char mqti_name[] = ".monad.mqti";
static const char sema_name[] = ".monad.sema";
static const char info_name[] = ".monad.info";

static size_t metadata_names_size(bool has_sema) {
    return sizeof(mqti_name) + sizeof(info_name) +
        (has_sema ? sizeof(sema_name) : 0);
}

typedef struct {
    const void *bytes;
    size_t size;
} ObjectPart;

/* Windows refuses to replace a file that another process is reading. When a
 * concurrent compiler has already published these same bytes, nothing is
 * left to do. */
static bool already_published(const char *path, const ObjectPart *parts,
                              size_t part_count) {
    unsigned char *bytes = NULL;
    size_t size = 0, offset = 0;
    if (!read_payload(path, &bytes, &size)) return false;
    bool same = true;
    for (size_t i = 0; same && i < part_count; i++) {
        same = parts[i].size <= size - offset &&
            (parts[i].size == 0 ||
             memcmp(bytes + offset, parts[i].bytes, parts[i].size) == 0);
        offset += same ? parts[i].size : 0;
    }
    same = same && offset == size;
    free(bytes);
    return same;
}

/* Writes the parts beside output_path, verifies the result, and only then
 * replaces the previous artifact. */
static bool publish_object(const char *output_path, mode_t mode,
                           const ObjectPart *parts, size_t part_count) {
    char *temporary = option_with_path(output_path, ".tmp.XXXXXX");
    if (!temporary) return false;
    int fd = mkstemp(temporary);
    if (fd < 0) { free(temporary); return false; }
#if defined(_WIN32)
    (void)mode;
#else
    (void)fchmod(fd, mode & 0777);
#endif
    FILE *out = fdopen(fd, "wb");
    bool good = out != NULL;
    if (!out) close(fd);
    for (size_t i = 0; good && i < part_count; i++)
        good = parts[i].size == 0 ||
            fwrite(parts[i].bytes, 1, parts[i].size, out) == parts[i].size;
    if (out) {
        good = good && fflush(out) == 0 && fsync(fd) == 0;
        if (fclose(out) != 0) good = false;
    }
    good = good && monad_object_verify(temporary);
    bool replaced = good && monad_replace_file(temporary, output_path) == 0;
    if (!replaced) unlink(temporary);
    good = replaced || (good && already_published(output_path, parts, part_count));
    free(temporary);
    return good;
}

/* COFF objects keep their section headers directly after the file header and
 * their string table at the very end. Adding sections therefore moves the
 * native contents down by the size of the new headers:
 *
 *   file header | native headers | new headers | native contents |
 *   metadata payloads | symbols | native strings + metadata names */
enum {
    COFF_HEADER_SIZE = 20,
    COFF_SECTION_SIZE = 40,
    COFF_SYMBOL_SIZE = 18,
    COFF_RELOCATION_SIZE = 10,
    COFF_LINE_SIZE = 6,
    COFF_MAX_SECTIONS = 0xfeff,
    COFF_MACHINE_AMD64 = 0x8664,
    COFF_MACHINE_ARM64 = 0xaa64
};

/* Informational, removed at link time, byte aligned, readable. */
#define COFF_METADATA_FLAGS UINT32_C(0x40100a00)
#define COFF_UNINITIALIZED UINT32_C(0x00000080)
#define COFF_RELOCATION_OVERFLOW UINT32_C(0x01000000)

static uint32_t get16(const unsigned char *at) {
    return (uint32_t)at[0] | (uint32_t)at[1] << 8;
}

static uint32_t get32(const unsigned char *at) {
    return get16(at) | get16(at + 2) << 16;
}

static void put16(unsigned char *at, uint32_t value) {
    at[0] = (unsigned char)value;
    at[1] = (unsigned char)(value >> 8);
}

static void put32(unsigned char *at, uint32_t value) {
    put16(at, value & 0xffff);
    put16(at + 2, value >> 16);
}

typedef struct {
    const unsigned char *bytes;
    size_t section_count;
    size_t contents;      /* first byte after the section headers */
    size_t symbols;
    size_t strings;
    size_t strings_size;  /* includes the leading length field */
} CoffObject;

static const unsigned char *coff_section(const CoffObject *object,
                                         size_t index) {
    return object->bytes + COFF_HEADER_SIZE + index * COFF_SECTION_SIZE;
}

/* A name longer than eight bytes is "/" and its decimal string offset. */
static bool coff_section_name(const CoffObject *object, size_t index,
                              char *name, size_t capacity) {
    const char *field = (const char *)coff_section(object, index);
    if (field[0] != '/') {
        memcpy(name, field, 8);
        name[8] = '\0';
        return true;
    }
    size_t offset = 0, digits = 1;
    for (; digits < 8 && field[digits]; digits++) {
        if (field[digits] < '0' || field[digits] > '9') return false;
        offset = offset * 10 + (size_t)(field[digits] - '0');
    }
    if (digits == 1 || offset < 4 || offset >= object->strings_size)
        return false;
    const char *text = (const char *)object->bytes + object->strings + offset;
    size_t room = object->strings_size - offset;
    if (!memchr(text, '\0', room)) return false;
    snprintf(name, capacity, "%s", text);
    return true;
}

static bool coff_relocations(const CoffObject *object, size_t index,
                             size_t *offset, size_t *size) {
    const unsigned char *section = coff_section(object, index);
    size_t count = get16(section + 32);
    *offset = get32(section + 24);
    if (count == 0xffff && (get32(section + 36) & COFF_RELOCATION_OVERFLOW)) {
        if (!range_ok(*offset, COFF_RELOCATION_SIZE, object->symbols))
            return false;
        count = get32(object->bytes + *offset);
    }
    *size = count * COFF_RELOCATION_SIZE;
    return true;
}

static bool coff_contents_ok(const CoffObject *object, size_t offset,
                             size_t size) {
    return size == 0 || (offset >= object->contents &&
                         range_ok(offset, size, object->symbols));
}

/* Accepts ordinary 64-bit relocatable objects whose string table ends the
 * file. Anything else, including /bigobj, is a cache miss. */
static bool coff_object_open(const unsigned char *bytes, size_t size,
                             bool allow_metadata, CoffObject *object) {
    if (size < COFF_HEADER_SIZE || size > UINT32_MAX) return false;
    uint32_t machine = get16(bytes);
    object->bytes = bytes;
    object->section_count = get16(bytes + 2);
    object->contents = COFF_HEADER_SIZE +
        object->section_count * COFF_SECTION_SIZE;
    object->symbols = get32(bytes + 8);
    uint64_t strings = (uint64_t)object->symbols +
        (uint64_t)get32(bytes + 12) * COFF_SYMBOL_SIZE;
    if ((machine != COFF_MACHINE_AMD64 && machine != COFF_MACHINE_ARM64) ||
        object->section_count == 0 ||
        object->section_count > COFF_MAX_SECTIONS || get16(bytes + 16) != 0 ||
        object->symbols < object->contents || !range_ok(strings, 4, size))
        return false;
    object->strings = (size_t)strings;
    object->strings_size = get32(bytes + object->strings);
    if (object->strings_size < 4 ||
        object->strings_size != size - object->strings)
        return false;
    for (size_t i = 0; i < object->section_count; i++) {
        const unsigned char *section = coff_section(object, i);
        bool stored = !(get32(section + 36) & COFF_UNINITIALIZED);
        size_t relocations = 0, relocations_size = 0;
        char name[16];
        if (!coff_section_name(object, i, name, sizeof(name)) ||
            (!allow_metadata && !strncmp(name, ".monad.", 7)) ||
            (stored && !coff_contents_ok(object, get32(section + 20),
                                         get32(section + 16))) ||
            !coff_relocations(object, i, &relocations, &relocations_size) ||
            !coff_contents_ok(object, relocations, relocations_size) ||
            !coff_contents_ok(object, get32(section + 28),
                              (size_t)get16(section + 34) * COFF_LINE_SIZE))
            return false;
    }
    return true;
}

/* Binds everything the linker reads except file offsets, which packing moves,
 * so an object and the module made from it have the same digest. */
static uint64_t coff_native_digest(const CoffObject *object,
                                   size_t section_count, size_t strings_size) {
    const unsigned char *bytes = object->bytes;
    uint64_t hash = UINT64_C(1469598103934665603);
    hash = digest_bytes(hash, bytes, 2);
    hash = digest_bytes(hash, bytes + 12, 8);
    for (size_t i = 0; i < section_count; i++) {
        const unsigned char *section = coff_section(object, i);
        size_t relocations = 0, relocations_size = 0;
        if (!coff_relocations(object, i, &relocations, &relocations_size))
            return 0;
        hash = digest_bytes(hash, section, 20);
        hash = digest_bytes(hash, section + 32, 8);
        if (!(get32(section + 36) & COFF_UNINITIALIZED))
            hash = digest_bytes(hash, bytes + get32(section + 20),
                                get32(section + 16));
        hash = digest_bytes(hash, bytes + relocations, relocations_size);
        hash = digest_bytes(hash, bytes + get32(section + 28),
                            (size_t)get16(section + 34) * COFF_LINE_SIZE);
    }
    hash = digest_bytes(hash, bytes + object->symbols,
                        object->strings - object->symbols);
    return digest_bytes(hash, bytes + object->strings + 4, strings_size - 4);
}

static void coff_move(unsigned char *field, size_t distance) {
    uint32_t offset = get32(field);
    if (offset) put32(field, offset + (uint32_t)distance);
}

static bool coff_object_pack(const char *native_object_path,
                             const char *interface_path,
                             const char *semantic_path,
                             const char *output_path) {
    unsigned char *native = NULL, *mqti = NULL, *sema = NULL;
    size_t native_size = 0, mqti_size = 0, sema_size = 0;
    mode_t mode = 0;
    CoffObject object = {0};
    bool good = read_native_object(native_object_path, &native, &native_size,
                                   &mode) &&
        read_payload(interface_path, &mqti, &mqti_size) &&
        (!semantic_path || read_payload(semantic_path, &sema, &sema_size)) &&
        coff_object_open(native, native_size, false, &object);
    size_t added = semantic_path ? 3 : 2;
    size_t distance = added * COFF_SECTION_SIZE;
    size_t names_size = metadata_names_size(semantic_path != NULL);
    good = good && object.section_count + added <= COFF_MAX_SECTIONS &&
        (uint64_t)native_size + distance + mqti_size + sema_size +
            sizeof(MonadObjectInfo) + names_size <= UINT32_MAX;
    /* A "/" name holds at most seven decimal digits. */
    good = good && object.strings_size + names_size <= 9999999;

    MonadObjectInfo info = {0};
    size_t headers_size = object.contents + distance;
    unsigned char *headers = good ? calloc(1, headers_size) : NULL;
    good = good && headers;
    if (good) {
        memcpy(info.magic, "MONADMO", 7);
        info.version = MONAD_OBJECT_INFO_VERSION;
        info.flags = semantic_path ? MONAD_OBJECT_HAS_SEMA : 0;
        info.native_digest = coff_native_digest(&object, object.section_count,
                                                object.strings_size);
        info.mqti_digest = payload_digest(mqti, mqti_size);
        info.sema_digest = semantic_path ? payload_digest(sema, sema_size) : 0;
        info.native_section_count = (uint32_t)object.section_count;

        memcpy(headers, native, object.contents);
        for (size_t i = 0; i < object.section_count; i++) {
            unsigned char *section = headers + COFF_HEADER_SIZE +
                i * COFF_SECTION_SIZE;
            coff_move(section + 20, distance);
            coff_move(section + 24, distance);
            coff_move(section + 28, distance);
        }
        struct { const char *name; size_t size; } metadata[3];
        size_t count = 0;
        metadata[count].name = mqti_name;
        metadata[count++].size = mqti_size;
        if (semantic_path) {
            metadata[count].name = sema_name;
            metadata[count++].size = sema_size;
        }
        metadata[count].name = info_name;
        metadata[count++].size = sizeof(info);
        size_t payload = object.symbols + distance;
        size_t name = object.strings_size;
        for (size_t i = 0; i < count; i++) {
            unsigned char *section = headers + object.contents +
                i * COFF_SECTION_SIZE;
            char field[24];
            int length = snprintf(field, sizeof(field), "/%zu", name);
            memcpy(section, field, (size_t)length);
            put32(section + 16, (uint32_t)metadata[i].size);
            put32(section + 20, (uint32_t)payload);
            put32(section + 36, COFF_METADATA_FLAGS);
            payload += metadata[i].size;
            name += strlen(metadata[i].name) + 1;
        }
        put16(headers + 2, (uint32_t)(object.section_count + added));
        put32(headers + 8, (uint32_t)payload);
        put32(native + object.strings,
              (uint32_t)(object.strings_size + names_size));
        const ObjectPart parts[] = {
            {headers, headers_size},
            {native + object.contents, object.symbols - object.contents},
            {mqti, mqti_size}, {sema, sema_size}, {&info, sizeof(info)},
            {native + object.symbols, native_size - object.symbols},
            {mqti_name, sizeof(mqti_name)},
            {sema_name, semantic_path ? sizeof(sema_name) : 0},
            {info_name, sizeof(info_name)},
        };
        good = publish_object(output_path, mode, parts,
                              sizeof(parts) / sizeof(parts[0]));
    }
    free(native); free(mqti); free(sema); free(headers);
    return good;
}

static bool coff_object_verify(const char *module_path) {
    unsigned char *bytes = NULL;
    size_t size = 0;
    mode_t mode = 0;
    CoffObject object = {0};
    bool good = read_native_object(module_path, &bytes, &size, &mode) &&
        coff_object_open(bytes, size, true, &object);
    const unsigned char *mqti = NULL, *sema = NULL, *info_bytes = NULL;
    size_t mqti_size = 0, sema_size = 0, info_size = 0;
    unsigned mqti_count = 0, sema_count = 0, info_count = 0;
    for (size_t i = 0; good && i < object.section_count; i++) {
        const unsigned char *section = coff_section(&object, i);
        const unsigned char *payload = bytes + get32(section + 20);
        size_t payload_size = get32(section + 16);
        char name[16];
        good = coff_section_name(&object, i, name, sizeof(name));
        if (!good || strncmp(name, ".monad.", 7)) continue;
        good = get32(section + 36) == COFF_METADATA_FLAGS;
        if (!strcmp(name, mqti_name)) {
            mqti_count++; mqti = payload; mqti_size = payload_size;
        } else if (!strcmp(name, sema_name)) {
            sema_count++; sema = payload; sema_size = payload_size;
        } else if (!strcmp(name, info_name)) {
            info_count++; info_bytes = payload; info_size = payload_size;
        }
    }
    MonadObjectInfo info = {0};
    good = good && mqti_count == 1 && sema_count <= 1 && info_count == 1 &&
        info_size == sizeof(info);
    if (good) memcpy(&info, info_bytes, sizeof(info));
    size_t names_size = metadata_names_size(sema_count == 1);
    good = good && !memcmp(info.magic, "MONADMO", 7) &&
        info.magic[7] == 0 && info.version == MONAD_OBJECT_INFO_VERSION &&
        info.reserved == 0 &&
        (info.flags & ~MONAD_OBJECT_HAS_SEMA) == 0 &&
        ((info.flags & MONAD_OBJECT_HAS_SEMA) != 0) == (sema_count == 1) &&
        info.native_section_count ==
            object.section_count - 2 - sema_count &&
        object.strings_size >= names_size + 4 &&
        info.mqti_digest == payload_digest(mqti, mqti_size) &&
        info.sema_digest == (sema ? payload_digest(sema, sema_size) : 0) &&
        info.native_digest == coff_native_digest(
            &object, info.native_section_count,
            object.strings_size - names_size);
    free(bytes);
    return good;
}

#if !defined(_WIN32)
static bool size_add(size_t *value, size_t amount) {
    if (amount > SIZE_MAX - *value) return false;
    *value += amount;
    return true;
}

/* The first native writer intentionally accepts only ordinary little-endian
 * ELF64 relocatable objects. Unsupported variants are cache misses, never
 * candidates for a partially rewritten native object. */
static bool native_object_sections(const unsigned char *bytes, size_t size,
                                   bool allow_metadata,
                                   Elf64_Ehdr *header, Elf64_Shdr **out) {
    if (size < sizeof(*header)) return false;
    memcpy(header, bytes, sizeof(*header));
    if (memcmp(header->e_ident, ELFMAG, SELFMAG) ||
        header->e_ident[EI_CLASS] != ELFCLASS64 ||
        header->e_ident[EI_DATA] != ELFDATA2LSB ||
        header->e_ident[EI_VERSION] != EV_CURRENT ||
        header->e_type != ET_REL || header->e_ehsize != sizeof(*header) ||
        header->e_shentsize != sizeof(Elf64_Shdr) ||
        header->e_shnum == 0 || header->e_shnum >= SHN_LORESERVE - 2 ||
        header->e_shstrndx == SHN_XINDEX ||
        header->e_shstrndx >= header->e_shnum ||
        !range_ok(header->e_shoff,
                  (uint64_t)header->e_shnum * sizeof(Elf64_Shdr), size))
        return false;
    Elf64_Shdr *sections = malloc((size_t)header->e_shnum * sizeof(*sections));
    if (!sections) return false;
    memcpy(sections, bytes + header->e_shoff,
           (size_t)header->e_shnum * sizeof(*sections));
    Elf64_Shdr names = sections[header->e_shstrndx];
    if (names.sh_type != SHT_STRTAB || names.sh_size == 0 ||
        names.sh_size > UINT32_MAX - 32 ||
        !range_ok(names.sh_offset, names.sh_size, size) ||
        bytes[names.sh_offset] != '\0') {
        free(sections);
        return false;
    }
    const char *table = (const char *)bytes + names.sh_offset;
    for (size_t i = 0; i < header->e_shnum; i++) {
        if (sections[i].sh_name >= names.sh_size ||
            !memchr(table + sections[i].sh_name, '\0',
                    (size_t)names.sh_size - sections[i].sh_name)) {
            free(sections);
            return false;
        }
        const char *name = table + sections[i].sh_name;
        if (!allow_metadata && !strncmp(name, ".monad.", 7)) {
            free(sections);
            return false;
        }
    }
    *out = sections;
    return true;
}

/* Packing appends the metadata names to the section-name table, which clang
 * also uses for symbol names. Only its native prefix, names_size, is bound. */
static uint64_t native_sections_digest(const unsigned char *bytes, size_t size,
                                       const Elf64_Ehdr *header,
                                       const Elf64_Shdr *sections,
                                       size_t section_count,
                                       size_t names_size) {
    uint64_t hash = UINT64_C(1469598103934665603);
    if (!bytes || !header || !sections || section_count > header->e_shnum)
        return 0;
    for (size_t i = 0; i < section_count; i++) {
        const Elf64_Shdr *section = &sections[i];
        if (i == header->e_shstrndx) {
            if (names_size > section->sh_size ||
                !range_ok(section->sh_offset, names_size, size)) return 0;
            hash = digest_bytes(hash, bytes + section->sh_offset, names_size);
            continue;
        }
        hash = digest_bytes(hash, &i, sizeof(i));
        hash = digest_bytes(hash, &section->sh_type, sizeof(section->sh_type));
        hash = digest_bytes(hash, &section->sh_flags, sizeof(section->sh_flags));
        hash = digest_bytes(hash, &section->sh_size, sizeof(section->sh_size));
        hash = digest_bytes(hash, &section->sh_link, sizeof(section->sh_link));
        hash = digest_bytes(hash, &section->sh_info, sizeof(section->sh_info));
        hash = digest_bytes(hash, &section->sh_addralign,
                            sizeof(section->sh_addralign));
        hash = digest_bytes(hash, &section->sh_entsize,
                            sizeof(section->sh_entsize));
        if (section->sh_type != SHT_NOBITS && section->sh_size) {
            if (!range_ok(section->sh_offset, section->sh_size, size)) return 0;
            hash = digest_bytes(hash, bytes + section->sh_offset,
                                (size_t)section->sh_size);
        }
    }
    return hash;
}

static bool elf_object_pack(const char *native_object_path,
                            const char *interface_path,
                            const char *semantic_path,
                            const char *output_path) {
    unsigned char *native = NULL, *mqti = NULL, *sema = NULL;
    size_t native_size = 0, mqti_size = 0, sema_size = 0;
    mode_t native_mode = 0;
    Elf64_Ehdr header;
    Elf64_Shdr *sections = NULL;
    bool good = read_native_object(native_object_path, &native, &native_size,
                                   &native_mode) &&
        read_payload(interface_path, &mqti, &mqti_size) &&
        (!semantic_path || read_payload(semantic_path, &sema, &sema_size)) &&
        native_object_sections(native, native_size, false, &header, &sections);
    if (!good) {
        free(native); free(mqti); free(sema); free(sections);
        return false;
    }
    const Elf64_Shdr old_names = sections[header.e_shstrndx];
    MonadObjectInfo info = {0};
    memcpy(info.magic, "MONADMO", 7);
    info.version = MONAD_OBJECT_INFO_VERSION;
    info.flags = semantic_path ? MONAD_OBJECT_HAS_SEMA : 0;
    info.native_digest = native_sections_digest(
        native, native_size, &header, sections, header.e_shnum,
        (size_t)old_names.sh_size);
    info.mqti_digest = payload_digest(mqti, mqti_size);
    info.sema_digest = semantic_path ? payload_digest(sema, sema_size) : 0;
    info.native_section_count = header.e_shnum;
    good = info.native_digest != 0 && info.mqti_digest != 0 &&
        (!semantic_path || info.sema_digest != 0);
    size_t names_size = (size_t)old_names.sh_size +
        metadata_names_size(semantic_path != NULL);
    size_t new_count = (size_t)header.e_shnum + 2 + (semantic_path != NULL);
    size_t total_size = native_size;
    good = good && size_add(&total_size, mqti_size) &&
        size_add(&total_size, sema_size) &&
        size_add(&total_size, sizeof(info)) &&
        size_add(&total_size, names_size) &&
        size_add(&total_size, 7) &&
        size_add(&total_size,
                 new_count * sizeof(Elf64_Shdr));
    if (!good) {
        free(native); free(mqti); free(sema); free(sections);
        return false;
    }
    size_t mqti_offset = native_size;
    size_t sema_offset = mqti_offset + mqti_size;
    size_t info_offset = sema_offset + sema_size;
    size_t names_offset = info_offset + sizeof(info);
    size_t headers_offset = (names_offset + names_size + 7) & ~(size_t)7;
    Elf64_Shdr *new_sections = good
        ? calloc(new_count, sizeof(*new_sections)) : NULL;
    char *new_names = good ? malloc(names_size) : NULL;
    good = good && new_sections && new_names;
    if (good) {
        memcpy(new_sections, sections,
               (size_t)header.e_shnum * sizeof(*sections));
        memcpy(new_names, native + old_names.sh_offset,
               (size_t)old_names.sh_size);
        memcpy(new_names + old_names.sh_size, mqti_name, sizeof(mqti_name));
        if (semantic_path)
            memcpy(new_names + old_names.sh_size + sizeof(mqti_name),
                   sema_name, sizeof(sema_name));
        size_t info_name_offset = (size_t)old_names.sh_size +
            sizeof(mqti_name) + (semantic_path ? sizeof(sema_name) : 0);
        memcpy(new_names + info_name_offset, info_name, sizeof(info_name));
        new_sections[header.e_shstrndx].sh_offset = names_offset;
        new_sections[header.e_shstrndx].sh_size = names_size;
        new_sections[header.e_shnum] = (Elf64_Shdr){
            .sh_name = (uint32_t)old_names.sh_size,
            .sh_type = SHT_PROGBITS, .sh_flags = SHF_EXCLUDE,
            .sh_offset = mqti_offset, .sh_size = mqti_size, .sh_addralign = 1
        };
        if (semantic_path)
            new_sections[header.e_shnum + 1] = (Elf64_Shdr){
                .sh_name = (uint32_t)(old_names.sh_size + sizeof(mqti_name)),
                .sh_type = SHT_PROGBITS, .sh_flags = SHF_EXCLUDE,
                .sh_offset = sema_offset, .sh_size = sema_size,
                .sh_addralign = 1
            };
        new_sections[header.e_shnum + 1 + (semantic_path != NULL)] =
            (Elf64_Shdr){
                .sh_name = (uint32_t)info_name_offset,
                .sh_type = SHT_PROGBITS, .sh_flags = SHF_EXCLUDE,
                .sh_offset = info_offset, .sh_size = sizeof(info),
                .sh_addralign = 8
            };
        header.e_shoff = headers_offset;
        header.e_shnum = (Elf64_Half)new_count;
        memcpy(native, &header, sizeof(header));
    }
    if (good) {
        static const unsigned char zeros[8] = {0};
        const ObjectPart parts[] = {
            {native, native_size}, {mqti, mqti_size}, {sema, sema_size},
            {&info, sizeof(info)}, {new_names, names_size},
            {zeros, headers_offset - names_offset - names_size},
            {new_sections, new_count * sizeof(*new_sections)},
        };
        good = publish_object(output_path, native_mode, parts,
                              sizeof(parts) / sizeof(parts[0]));
    }
    free(native); free(mqti); free(sema); free(sections);
    free(new_sections); free(new_names);
    return good;
}

static bool elf_object_verify(const char *module_path) {
    unsigned char *bytes = NULL;
    size_t size = 0;
    mode_t mode = 0;
    Elf64_Ehdr header;
    Elf64_Shdr *sections = NULL;
    bool good = read_native_object(module_path, &bytes, &size, &mode) &&
        native_object_sections(bytes, size, true, &header, &sections);
    good = good && header.e_shoff <= size &&
        (uint64_t)header.e_shnum * sizeof(Elf64_Shdr) <=
            size - header.e_shoff &&
        header.e_shoff + (uint64_t)header.e_shnum * sizeof(Elf64_Shdr) == size;
    const unsigned char *mqti = NULL, *sema = NULL, *info_bytes = NULL;
    size_t mqti_size = 0, sema_size = 0, info_size = 0;
    unsigned mqti_count = 0, sema_count = 0, info_count = 0;
    if (good) {
        const Elf64_Shdr *names = &sections[header.e_shstrndx];
        const char *table = (const char *)bytes + names->sh_offset;
        for (size_t i = 0; i < header.e_shnum; i++) {
            const char *name = table + sections[i].sh_name;
            const unsigned char *payload = bytes + sections[i].sh_offset;
            if (!range_ok(sections[i].sh_offset, sections[i].sh_size, size)) {
                good = false; break;
            }
            if (!strcmp(name, ".monad.mqti")) {
                mqti_count++; mqti = payload; mqti_size = sections[i].sh_size;
            } else if (!strcmp(name, ".monad.sema")) {
                sema_count++; sema = payload; sema_size = sections[i].sh_size;
            } else if (!strcmp(name, ".monad.info")) {
                info_count++; info_bytes = payload; info_size = sections[i].sh_size;
            }
        }
    }
    MonadObjectInfo info = {0};
    size_t added_names = metadata_names_size(sema_count == 1);
    good = good && mqti_count == 1 && sema_count <= 1 && info_count == 1 &&
        mqti && info_bytes && info_size == sizeof(info);
    if (good) memcpy(&info, info_bytes, sizeof(info));
    good = good && !memcmp(info.magic, "MONADMO", 7) &&
        info.magic[7] == 0 && info.version == MONAD_OBJECT_INFO_VERSION &&
        info.reserved == 0 &&
        (info.flags & ~MONAD_OBJECT_HAS_SEMA) == 0 &&
        ((info.flags & MONAD_OBJECT_HAS_SEMA) != 0) == (sema_count == 1) &&
        info.native_section_count > 0 &&
        info.native_section_count < header.e_shnum &&
        info.mqti_digest == payload_digest(mqti, mqti_size) &&
        info.sema_digest == (sema ? payload_digest(sema, sema_size) : 0) &&
        sections[header.e_shstrndx].sh_size >= added_names &&
        info.native_digest == native_sections_digest(
            bytes, size, &header, sections, info.native_section_count,
            (size_t)sections[header.e_shstrndx].sh_size - added_names);
    free(bytes);
    free(sections);
    return good;
}

static bool elf_object_file(const char *path) {
    unsigned char magic[SELFMAG];
    FILE *file = fopen(path, "rb");
    if (!file) return false;
    bool elf = fread(magic, 1, sizeof(magic), file) == sizeof(magic) &&
        !memcmp(magic, ELFMAG, SELFMAG);
    fclose(file);
    return elf;
}
#endif

bool monad_object_pack(const char *native_object_path,
                       const char *interface_path,
                       const char *semantic_path,
                       const char *output_path) {
    if (!native_object_path || !interface_path ||
        !output_path || !*output_path)
        return false;
#if !defined(_WIN32)
    if (elf_object_file(native_object_path))
        return elf_object_pack(native_object_path, interface_path,
                               semantic_path, output_path);
#endif
    return coff_object_pack(native_object_path, interface_path, semantic_path,
                            output_path);
}

bool monad_object_verify(const char *module_path) {
    if (!module_path) return false;
#if !defined(_WIN32)
    if (elf_object_file(module_path)) return elf_object_verify(module_path);
#endif
    return coff_object_verify(module_path);
}
