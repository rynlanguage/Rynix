# ryn-gpu

GPU compute framework written in Ryn. No Rust or C++ is used in the framework: Vulkan is reached through
the platform loader (`vulkan-1.dll`) with `load_library` / `load_symbol` and `extern "C"` function pointers.
The kernels are SPIR-V modules that Ryn code builds at run time.

## Status

| Stage | State |
| --- | --- |
| 1. Analysis of the Ryn compiler and its FFI | done, see "Compiler findings" |
| 2. Modular architecture | `src/memory.ryn` (raw memory), `src/vk.ryn` (Vulkan backend), `src/spirv.ryn` (SPIR-V builder), `src/kernels.ryn` (kernels in Ryn) |
| 3. Working Vulkan Compute backend | done: detect device, buffer, compute pipeline, dispatch, wait |
| 4. GPU memory management | basic: device-local buffers in a 64 MiB pool block, staging transfers, object counter. Not yet: suballocator with free lists, RAM/VRAM offloading, reusable staging |
| 5. First compute kernel | done: kernels built by Ryn code run on the GTX 1650 |
| 6. Sync and async execution | done for one queue: batches record copies and dispatches with barriers, submit returns at once, `wait`/`poll`. Not yet: semaphores, multi-queue |
| 7. Ryn -> SPIR-V | done for a kernel subset: src/compiler.ryn compiles Ryn-syntax kernel sources (kernels/*.rk) to SPIR-V through the builder in src/spirv.ryn, with `shared` workgroup arrays (`u32[N]` and `f32[N]`) and a SHA-256 kernel cache (`src/cache.ryn`). Not yet: structs, vectors, atomics, f16/bf16, several kernels per file |
| 8. Tensor operations, optimisations | in progress: reduction (`u32` and `f32`), prefix sum (`prefix_sum.rk`), saxpy, and `f32` matrix multiply (`matmul.rk`), all compiled from source. Not yet: FP16/BF16, kernel fusion |
| 9. Multi-GPU, other backends | not started |

## Kernel language (`kernels/*.rk`, compiled by `src/compiler.ryn`)

A source file holds one kernel. Parameters `name: u32[]` or `name: f32[]` are storage buffers, bound at 0, 1, ...
in the order written. Every workgroup has 64 invocations.

```
kernel reduce_sum64(input: u32[], output: u32[]) {
    shared tile: u32[64]
    lane := local_id()
    ...
    barrier()
    mut stride: u32 = 32
    while stride > 0 {
        when lane < stride { tile[lane] = tile[lane] + tile[lane + stride] }
        barrier()
        stride = stride / 2
    }
    when lane == 0 { output[group] = tile[0] }
}
```

- Statements: `name := e` (immutable, inferred), `name: T = e`, `mut name: T = e` (mutable, assigned with `=`, `+=`,
  `-=`), `buf[i] = e`, `shared name: u32[N]` / `shared name: f32[N]`, `when c { } else { }` / `else when`, `while c { }`, `barrier()`.
- Expressions: `+ - * /` and `%` (u32; `/` and `%` are unsigned, `%` is not defined for f32), comparisons,
  `&& || !`, unary `-` on f32, `e as T` between u32 and f32, literals (`3` is u32, `2.5` is f32), and
  `global_id()`, `local_id()`, `group_id()` (u32), `len(buf)` (u32).
- Types never convert implicitly; a mismatch is an error. Errors name the line: `line 2: unknown name`.

The compiler is three passes over one struct: `lex` (bytes -> tokens; float literals become their f32 bit
patterns), the parser (tokens -> nodes in a flat array linked by `next`), and `gen_kernel` (nodes -> SPIR-V).
Mutable locals become function variables created at the start of the entry block; everything else is an SSA
value.
## Kernels

`src/kernels.ryn` contains the kernels. Each one is a Ryn function that builds a module with `spirv::Module`
and returns its words; `gpu.compute_words(words, bindings)` makes the pipeline.

- `add_one()` - `v[i] = 2 v[i] + 1` over one u32 buffer.
- `scale_add()` - `out[i] = 3 a[i] + b[i]` over three u32 buffers.
- `reduce_sum64()` - one sum per workgroup of 64 values, via workgroup memory, a barrier and a loop that
  halves the active lanes.
- `reverse_in_group(spin)` - each element reads its mirror lane's value from workgroup memory; used to test
  barriers. `spin` delays the upper warp so that a missing barrier is seen reliably.
- `saxpy_f32()` - `out[i] = 2.5 x[i] + y[i]` over f32 buffers.

Every kernel guards `i < length` with the buffer length (`OpArrayLength`), so the last partly empty workgroup
is safe.

## Execution model

- `gpu.compute(...)` / `gpu.compute_words(words, bindings)` give a kernel; `kernel.plan()` gives its handles
  as plain values.
- `gpu.batch()` makes an empty command buffer with its own descriptor pool and fence. `batch.copy(...)` and
  `batch.dispatch(plan, handle, size, groups)` (or `dispatch_all` for several buffers) record work. Each one
  ends with a pipeline barrier, so the next command sees its results. `batch.submit()` returns at once,
  `batch.poll()` never blocks, `batch.wait()` blocks. A batch is used once.
- `gpu.upload`, `gpu.download`, `Compute.run` and `Compute.run_all` are synchronous: they wait on a fence.
- Resources a submitted batch names must stay alive until `wait` returns. Releasing a submitted batch waits
  for the GPU first.

## Memory model

- `Gpu.buffer(size)` allocates a device-local storage buffer. The first 64 MiB of device-local memory is one
  pool block; buffers are bound into it at aligned offsets. The pool is linear: space is handed back only
  when every buffer in the block has been released. A buffer that does not fit (or that is larger than the
  block) gets its own allocation.
- `Gpu.upload(target, size, data)` and `Gpu.download(source, size, data)` copy through a temporary
  host-visible staging buffer, submit a copy on the queue and wait for it. They allocate a staging buffer on
  every call.
- `Gpu.outstanding()` counts buffers, compute pipelines and batches that have not been released;
  `Gpu.pool_used()` reports the pool bytes in use. When the `Gpu` is released with objects still alive it
  prints `rgpu: N GPU object(s) were not released before the device`.

## Layout

- `src/memory.ryn` - helpers for C structures (put/get of 8/32/64-bit values, zeroed blocks, byte copies).
- `src/vk.ryn` - `Gpu` (loader, instance, device, queue, pool block, copy command), `Buffer`, `Compute`
  (shader module, descriptor set layout with N bindings, pipeline, command buffer, fence), `Plan`, `Batch`.
- `src/spirv.ryn` - `Module`: builds a SPIR-V 1.3 compute module. Sections are kept apart and written in the
  order the logical layout requires; types and constants are cached; blocks are explicit (`selection_merge`,
  `branch_if`, `loop_merge`, `label_id`).
- `src/compiler.ryn` - the compiler from kernel source to SPIR-V (`compiler::compile(source) -> Compiled`).
- `src/cache.ryn` - in-memory SHA-256 SPIR-V kernel cache (`KernelCache::compile_cached`).
- `kernels/*.rk` - kernel sources: `add_one.rk`, `saxpy.rk`, `reduce_sum64.rk`, `reduce_f32.rk`, `prefix_sum.rk`, `matmul.rk`.
- `src/kernels.ryn` - the same kernels written directly as builder calls (reference for the builder).
- `examples/hello_gpu` - detect -> allocate -> upload -> run -> download -> verify -> release.
- `tests/release_loop` - 40 rounds of open, upload, run, download and release.
- `tests/pool_checks` - pool placement, pool reclamation, object counter, 1 MiB round trip.
- `tests/batch_chain` - copy, three dependent dispatches and copy in one submitted batch; the result must be `8x+7`.
- `tests/codegen_check` - `add_one` (synchronous) and `scale_add` (three buffers, one batch).
- `tests/reduce_check` - workgroup sums of 1000 values; checked against closed-form range sums.
- `tests/barrier_check` - mirror-lane reads across warps, with a delayed upper warp.
- `tests/float_check` - f32 `saxpy`, exact equality.
- `tests/compile_check` - compiles `kernels/*.rk` from source, runs them on the GPU (exact results), and checks
  that five bad sources are rejected with the right line.
- `tests/tensor_check` - compiles and runs `prefix_sum.rk`, `reduce_f32.rk` (`shared f32`), and `matmul.rk` via `KernelCache`, verifying exact GPU output and cache hit/miss counts.
- `tests/run_tests.ps1` - runs all programs plus a negative control and checks the leak report.
  `-Validation` also runs the programs under the Khronos validation layer and fails on any message.

## Running

```
powershell -ExecutionPolicy Bypass -File tests\run_tests.ps1
powershell -ExecutionPolicy Bypass -File tests\run_tests.ps1 -Validation
```

Requirements: `ryn` 0.1.13 on PATH and a Vulkan 1.1 driver with a compute queue. The Vulkan SDK is only
needed for `spirv-dis` / `spirv-val` when inspecting modules by hand.

## Verified

- `tests/run_tests.ps1` passes: 12 checks (9 more with `-Validation`) including the negative control (a wrong expected formula gives
  `mismatches=1000`). The leak report is checked on every program.
- `-Validation`: the Khronos validation layer reports no messages for any program (SPIR-V of every kernel
  is validated by the driver's layer when the shader module is created).
- Mutation checks (the test must fail when the code is broken):
  - batch barriers removed: `batch_chain` gives `mismatches=1000` on each of three runs;
  - buffer counter decrement removed: `hello_gpu` reports `3 GPU object(s) were not released`;
  - barrier removed from `reverse_in_group(4096)`: 1816-2288 mismatches per run, against 0 with the barrier.
- An earlier mutation (reduction without its in-loop barrier) passed. On this GPU the lanes of one warp run
  in step, so the reduction does not expose a missing barrier; `reverse_in_group` does, which is why it exists.

## Fixed in stage 7

- A kernel that read the wrong constant: `OpAccessChain` took the id of a constant as the literal component
  index. The builder takes literal indices now (found by disassembling the generated module with `spirv-dis`).

## Known problems

- The compiler handles one kernel per file, 64-invocation workgroups, u32 and f32 scalars, storage buffers and
  u32 shared arrays. No structs, vectors, atomics, f16/bf16, function calls or user functions.
- There is no kernel cache: each compile and each `compute_words` builds the pipeline again.
- The pool is linear: a long-lived buffer keeps the space of released buffers before it occupied until the
  whole block is free.
- Upload and download allocate and free a staging buffer per call; there is no reusable staging pool yet.
- A batch holds at most 256 dispatches of up to 8 bindings each, and cannot be reused after `wait`.
- Two submitted batches that touch the same buffer are not ordered against each other (no semaphores yet).
- The validation runs depend on `DISABLE_LAYER_NV_OPTIMUS_1=1` on this machine (the NVIDIA Optimus layer
  crashes the instance otherwise; the Khronos layer itself is fine).
- `glslc.exe` and `glslangValidator.exe` from the installed SDK crash on every input, so GLSL is not used.
- Host memory from `memory::alloc` is not released on the error paths of the examples (process exit only).

## Compiler findings (Ryn 0.1.13)

1. Values with destructors cannot be stored in enum payloads, so `Result<Gpu, String>` is rejected (R0905
   "enum field type"). The framework returns structs with an `error: String` field instead.
2. Integer to `char` cast is not supported (`n as char` -> R0905). `char_from_u32` works.
3. `Map()` without explicit type arguments is rejected (`unknown function Map`), both with a later `insert`
   and with a type annotation. Write `Map<K, V>()`; the type is not inferred from the annotation.
4. `use std::arena::Arena` is rejected (R0420); the module must be imported as `use std::arena`.
5. `ryn check <dir>` and `ryn run <dir>` resolve `path:` dependencies relative to the current directory, so
   run them from the project directory.
6. A module named `mem` clashes with `std::mem` inside another module; the framework module is `memory`.
7. Passing a value with a destructor to a function moves it: `gpu.method(...)` borrows, but `f(gpu)` moves
   `gpu` and later uses are R0240. Use a `when` block to scope temporaries. Plain structs of scalars (such as
   `Plan`) are copied.
8. Shift counts must be `u32`; `x >> i` with `i: u64` is R0206.
9. `print` takes `{}` placeholders; `echo` takes `{name}` interpolation with a variable name only.
10. A `mut` method (`mut self`) needs a `mut` binding at the call site.
11. Function parameters cannot be `mut`; copy into a local `mut` binding instead (`mut result := out`).
12. Raw pointers to f32 work: `*p = 0.5` and `*p != expected` with `p := addr as *f32`.
13. `when` works as an expression with `else`: `last := when c { a } else { b }`.
