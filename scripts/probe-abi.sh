#!/usr/bin/env bash
# Co-authored by Mega-DOS contributors and OpenAI Codex. MIT, see LICENSE.
# Host inspection only. Never execute the generated programs.
set -euo pipefail

cd "$(dirname "$0")/.."
readable="$PWD/scripts/probe-readable.m"
zig="${ZIG:-../MD-Core/.build/tools/ziglang/zig}"
if ! zig=$(command -v "$zig"); then
    echo "Set ZIG to the Zig executable (tested with 0.14.1)." >&2
    exit 1
fi
if [[ "$zig" != /* ]]; then zig="$PWD/$zig"; fi
work=$(mktemp -d)
echo "Inspect the generated files in $work"
cd "$work"
clang --version
"$zig" version
"$zig" lld-link --version

# Isolate the calling convention in this one LP64 dispatch wrapper.
for mode in normal bounded; do
    opts=(-O2)
    if [[ "$mode" == bounded ]]; then opts=(-O2 -fno-optimize-sibling-calls); fi
    clang --target=x86_64-pc-cygwin -ffreestanding -nostdinc -mno-red-zone \
        -std=c23 -fobjc-runtime=gnustep-2.0 -fobjc-arc "${opts[@]}" \
        -S -emit-llvm "$readable" -o "$mode.ll"
    for cc in win64cc x86_64_sysvcc; do
        stem="$mode-$cc"
        sed -e "s/define dso_local i32 @read_chunk/define dso_local $cc i32 @read_chunk/" \
            -e "s/call i32 @objc_msgSend/call $cc i32 @objc_msgSend/" \
            -e "s/declare dso_local ptr @objc_msgSend/declare dso_local $cc ptr @objc_msgSend/" \
            "$mode.ll" > "$stem.ll"
        # Stop if a new Clang changes the input pattern.
        grep -F "define dso_local $cc i32 @read_chunk" "$stem.ll"
        grep -F "call $cc i32 @objc_msgSend" "$stem.ll"
        grep -F "declare dso_local $cc ptr @objc_msgSend" "$stem.ll"
        clang --target=x86_64-pc-cygwin -x ir -mno-red-zone \
            "${opts[@]}" -c "$stem.ll" -o "$stem.obj"
        xcrun llvm-objdump -h "$stem.obj" | grep -F '.text '
        xcrun llvm-objdump -dr "$stem.obj"
    done
done

# Two machines, one symbol. Compare both orders against single-target archives.
for t in x86_64 aarch64; do
  if [ "$t" = x86_64 ]; then id=64; else id=88; fi
  clang --target="$t-pc-windows-msvc" -ffreestanding -O2 -std=c23 -fno-asynchronous-unwind-tables -fno-unwind-tables -c -x c -o "read-$t.obj" - <<C
int read_block(void){return $id;}
C
  clang --target="$t-pc-windows-msvc" -ffreestanding -O2 -std=c23 -fno-asynchronous-unwind-tables -fno-unwind-tables -c -x c -o "copy-$t.obj" - <<'C'
extern int read_block(void);
int start(void) {return read_block();}
C
done
"$zig" ar --format=coff rcs x-first.lib read-x86_64.obj read-aarch64.obj
"$zig" ar --format=coff rcs arm-first.lib read-aarch64.obj read-x86_64.obj
for lib in x-first.lib arm-first.lib; do
  echo "$lib"
  "$zig" ar t "$lib"
  xcrun llvm-nm --print-armap "$lib"
  for t in x86_64 aarch64; do
    if [ "$t" = x86_64 ]; then machine=x64; else machine=arm64; fi
    link=("$zig" lld-link /entry:start /machine:"$machine" /subsystem:native
          /timestamp:0 /nodefaultlib "copy-$t.obj")
    if "${link[@]}" /out:"$lib-$t.exe" "$lib" 2>"$lib-$t.log"; then
      xcrun llvm-objdump -d "$lib-$t.exe"
    else
      cat "$lib-$t.log"
      # The known mixed-index result must not mask a different failure.
      [[ "$t" == x86_64 ]] && grep -qF 'machine type arm64 conflicts with x64' "$lib-$t.log" || exit 1
    fi
    "$zig" ar p "$lib" "read-$t.obj" > "selected-$t.obj"
    cmp "read-$t.obj" "selected-$t.obj"
    "$zig" ar --format=coff rcs "$lib-$t-only.lib" "selected-$t.obj"
    "${link[@]}" /out:"$lib-$t-only.exe" "$lib-$t-only.lib"
    xcrun llvm-objdump -d "$lib-$t-only.exe"
  done
done
for t in x86_64 aarch64; do
    cmp "x-first.lib-$t-only.exe" "arm-first.lib-$t-only.exe"
done

# Jump to a separate entry stub. Only the adapter input uses Microsoft x64.
clang -target x86_64-pc-windows-msvc -c -x assembler -o adapter.obj - <<'ASM'
.text
.globl transfer
transfer:
 cli
 cld
 mov %r8,%rsp
 mov %rcx,%rdi
 mov %rdx,%rsi
 xor %eax,%eax
 xor %ebx,%ebx
 xor %ecx,%ecx
 xor %edx,%edx
 xor %ebp,%ebp
 xor %r8d,%r8d
 xor %r9d,%r9d
 xor %r10d,%r10d
 xor %r11d,%r11d
 xor %r12d,%r12d
 xor %r13d,%r13d
 xor %r14d,%r14d
 xor %r15d,%r15d
 jmp kernel_start
ASM
clang -target x86_64-pc-windows-msvc -c -x assembler -o start.obj - <<'ASM'
.text
.globl kernel_start
kernel_start:
 call kernel_entry
 ud2
ASM
# Compile the actual C body as LP64. Translate only the three ELF directives
# in this fixture. A general assembler or object converter needs more work.
clang --target=x86_64-unknown-none-elf -ffreestanding -mgeneral-regs-only \
    -mno-red-zone -fno-ident -fno-asynchronous-unwind-tables -fno-unwind-tables \
    -fno-addrsig -Werror -std=c23 -O2 -S -x c -o body.s - <<'C'
static_assert(sizeof(long) == 8 && sizeof(void *) == 8);
[[noreturn]] void kernel_entry(const unsigned *data, unsigned long n) {
    if (n < 4 || *data != 0x4842444du) __builtin_trap();
    for (;;) __asm__ volatile("hlt");
}
C
sed -E '/^[[:space:]]*\.(type|size)[[:space:]]/d; /\.note\.GNU-stack/d' body.s > body-coff.s
clang --target=x86_64-pc-windows-msvc -c body-coff.s -o body.obj
"$zig" lld-link /entry:transfer /nodefaultlib /fixed /subsystem:native \
    /timestamp:0 /out:handoff.exe adapter.obj start.obj body.obj
xcrun llvm-objdump -d handoff.exe
