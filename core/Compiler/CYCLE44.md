# Cycle 44 — closed AMD64 native image linking

## What was ported

Nytrix anchors: `backend/mach/arch/x86/object.c`,
`object64.c` and `format.c`. This is a closed-world implementation
in Monad's existing checked word/effect architecture, not a C transliteration.

- Canonical ELF64 call objects now bind recursive calls to their own
  STB_GLOBAL/STT_FUNC symbol (index 2). The generic external-only writer
  still rejects owner shadowing. External providers start at index 3.
  Byte readback independently checks the actual symbol, relocation type,
  site and signed addend. No duplicate undefined self symbol is generated.
- `Format/ELF64/StaticLink.mon`: explicit input/placement/image types,
  exact import inventory, duplicate/missing provider checks, canonical
  object replay, CALL opcode/zero-field/overlap checks, deterministic
  16-byte function alignment, INT3 inter-function padding, bounded images,
  signed rel32 internal resolution, and independent final-byte readback.
  The verifier derives observed destinations and masks only relocation
  fields before comparing all remaining bytes to the original layout.
- `Format/ELF64/Executable.mon`: directly constructs and verifies a
  sectionless Linux x86-64 ET_EXEC. One RX PT_LOAD contains headers/text;
  PT_GNU_STACK requests RW, not executable, stack permissions. No dynamic
  loader, host linker, writable data segment or external symbol remains.
  Entry at 0x401000, base 0x400000. A 16-byte startup calls the zero-arity
  entry under normal SysV alignment, uses the Linux exit syscall and
  terminates unexpected fallthrough with UD2. Exit status is low eight bits.
- `Driver/NativeExecutable.mon`: source-level effect SSA and typed
  RuntimeHIR entry points. Whole-module source call arity and provider
  contracts are preflighted before accepting any image. Typed foreign
  parameter and result representations are checked before erasure;
  an entry must return signed/unsigned word and take no parameters.
  Each function still traverses the existing independent compilation
  audit. Image verification reconstructs original objects and placement.

The canonical format is deliberately limited to one word function per
object, up to 1024 objects and 16 MiB text, nonvariadic direct SysV AMD64
calls. This is not a general-purpose linker, JIT, PIE, shared-library,
TLS, external libc, arbitrary ELF or source-language self-hosting claim.
The older kernel/bootstrap and assembly CLI routes remain intact.

## Practical host CLI

The separate portable Python host linker `Driver/link.py` consumes
canonical emitted ET_REL objects with explicit ABI metadata. It validates
the object structure, all direct calls, unique contracts and closed
provider inventory, writes an RX executable without invoking ld/as/cc,
reopens the byte layout, and atomically publishes a chmod-0755 file only
after success. This is a reference implementation of the format protocol,
not an evaluator of the new Monad modules. Raw object code is trusted;
the arity manifest is a declaration, not ABI inference or a semantic proof.

For example, for canonical `main.o` calling zero-argument `leaf.o`,
create `abi.json`:

```json
{
  "main": {"arity": 0, "calls": {"leaf": 0}},
  "leaf": {"arity": 0, "calls": {}}
}
```

From the directory containing Compiler/:

```sh
python3 Compiler/Driver/link.py main.o leaf.o --abi-manifest abi.json \
  --entry main -o program --map --ui auto
./program
echo $?
readelf -h -l program
```

The existing terminal presentation is reused: auto detects a TTY,
plain emits no animation or ANSI color, live shows read progress;
diagnostics stay on stderr and the optional function map uses stdout.
A failed link leaves an existing executable unchanged.

## Independent tests and growth

```sh
python3 -B Compiler/Test/Reference/optimize_cycle44.py --generated 256 \
  --grow --corpus .compiler-state/cycle44
python3 -B Compiler/Test/Integration/check.py --root .
```

Linux AMD64 hardware gate (host reference, not native Monad evaluation):

- 9 fixed executions per run: forward/backward/repeated calls, self and
  mutual recursion in both placement orders, eight-argument SysV and
  stack alignment, intentional divide SIGFPE, standalone CLI image.
- 512 distinct generated/reordered closed call graphs across two growth
  runs (seeds 440044–440555), 10,102 generated/replayed CALL relocations,
  with independently evaluated exit values. Next stored seed 440556.
- 32 object/image/manifest rejection cases per fixed campaign, including
  wrong relocation kind/index/addend/opcode, overlap, nonzero hole,
  wrong symbols, unresolved providers, entry/ABI mismatch, executable
  permissions, changed CALL target and padding, truncation/trailing bytes,
  duplicate manifest key and preservation of old output.
- GNU readelf/objdump inspected the ET_REL records, self reference and
  entry/load/stack metadata. No GNU linker was used by this campaign.
- 29 additional nullary Monad Bool laws are registered, including typed
  signature checks, exact ELF self binding, source-to-image roundtrip,
  eight-argument and recursive source modules, object/image mutation.

The integration suite still reports inherited gaps: cycles 32 and 33
reference suites are absent, three roots are blocked and 25 whole-tree
internal modules are missing. The native type-check and Bool evaluator
adapters are unavailable in this environment, so native acceptance is
BLOCKED, not PASS. Successful path closure and independent CPU execution
do not establish that the new Monad code has compiled or executed.

## LOC and next gate

Compared with Cycle 43: 1,182 added and 55 removed Monad lines (net
+1,127), including the 29 Bool laws. Cumulative gross additions since
Cycle 37: 7,763 Monad lines. Python and prose excluded.

Cycle 45: scalar SSE2/XMM representation and independently checked
encodings, feature gating and ABI interactions before claiming floating
point source support. Follow with SIMD, general constant division,
optional BMI2, and further register scheduling. Preserve fallback routes.
