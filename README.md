# Rynix

Rynix is the 3D/game/multimedia library for Ryn. Version 0.3.2 provides a small
Linux/Windows Vulkan foundation for interactive 3D programs: FPS camera and input,
indexed meshes, primitives, PNG textures, a glTF/GLB subset, lighting, and CPU
ray/collision queries. Existing immediate 2D drawing and `draw_cube` remain.

Version 0.3.2 adds native Linux support, portable cameras and picking,
scene transforms, continuous character sweeps and fixed-step timing.
See [CHANGELOG.md](CHANGELOG.md).

The library code, asset readers, geometry generation, and platform/Vulkan
interop are written in Ryn. Linux calls X11 and Vulkan directly, uses libpng for
PNG decoding, and ALSA with a Ryn POSIX worker for audio. Windows retains Win32,
WIC and waveOut. There is no SDL, companion native library or Rust build.
The 2D shaders are pre-generated SPIR-V words in `src/vk_data.ryn`. The 3D mesh
shaders are assembled in Ryn when a `Gpu` opens: `src/spirv.ryn` writes the SPIR-V
module, and `src/shaders.ryn` describes the vertex and fragment stages with it. No
GLSL or external compiler is involved.

**Compiler compatibility:** this checkout is checked, release-built and run with
the installed Ryn 0.1.7 on Linux, without changing the compiler. ABI records that
need pointers/nested fields use owned C-layout storage; stack-array mesh setup,
alias constructors and sample output avoid unsupported native compiler forms.
See [README-VALIDATION.md](README-VALIDATION.md) for current evidence and limits.

## Native platforms

| Platform | Window/input | Rendering | PNG | Audio |
| --- | --- | --- | --- | --- |
| Linux x86-64/glibc | Direct X11 ABI, keyboard/button edges, pointer capture | System Vulkan loader and Xlib surface | libpng 1.6 | ALSA + a Ryn pthread worker |
| Windows x86-64 | Existing Win32 and Raw Input | Existing Vulkan/Win32 surface | WIC | waveOut |

Linux requires the system runtime libraries `libX11.so.6`, `libvulkan.so.1`,
`libpng16.so.16`, `libasound.so.2` and glibc/POSIX threads. Graphics also needs a
working Vulkan driver and an X display (`DISPLAY`). Wayland sessions use
XWayland; a direct Wayland backend is not implemented. Missing display/device
support yields an unready window/Gpu/Output; check the existing readiness methods.

The same `Window::open` / `Gpu::open(window.native_handle())` application API is
used on both platforms. Treat `native_handle()` as opaque; its representation is
platform-specific. Linux window managers may override a requested window size:
`width()`/`height()` report actual client dimensions, and drawing follows the
actual Vulkan extent. Escape/explicit close and independent window lifetimes
work without process-wide quit messages.

## Dependency

For a released package, Ryn resolves and downloads dependencies from
[pods.ryn-lang.xyz](https://pods.ryn-lang.xyz). Put the release version in your
project's `ryn.yaml`; manual source copying is unnecessary:

```yaml
dependencies:
  rynix: "0.3.2"
```

When developing against this checkout, use a path dependency:

```yaml
dependencies:
  rynix:
    path: ../Rynix
```

## Minimal 3D application

```ryn
use rynix::graphics
use rynix::math
use rynix::three_d
use rynix::time
use rynix::window

fun main() -> i32 {
    mut window := window::Window::open(1280, 720, "My Ryn game")
    when !window.is_open() { return 1 }
    mut gpu := graphics::Gpu::open(window.native_handle())
    when !gpu.is_ready() { return 2 }
    mut camera := three_d::FpsCamera::new(math::Vec3::new(0.0, 2.0, 8.0))
    camera.set_angles(0.0, -10.0)
    mut clock := time::Clock::start()

    while window.poll_events_for(1) {
        dt := clock.tick()
        when window.key_pressed(window::KeyCode::ESCAPE) {
            when window.mouse_captured() { window.release_mouse() }
            else { window.close() break }
        }
        when window.mouse_pressed(window::MouseButton::LEFT) { window.capture_mouse() }
        camera.update(&window, dt)
        view := camera.camera()
        frame := gpu.begin()
        frame.clear(math::Color::rgb(25, 38, 54))
        frame.draw_plane(view, math::Vec3::ZERO, math::Vec2::new(20.0, 20.0), math::Color::GRAY)
        frame.draw_cube_color(view, math::Vec3::new(-1.5, 0.5, 0.0), math::Vec3::ONE, 0.2, math::Color::ORANGE)
        frame.draw_sphere(view, math::Vec3::new(1.5, 1.0, 0.0), 1.0, math::Color::PURPLE)
    }
    return 0
}
```

Click the client area to capture the mouse. WASD moves relative to the camera;
Shift sprints, Space moves up, Ctrl moves down, and the mouse changes yaw/pitch.
Escape first releases the mouse and then closes the window. The title-bar X
also closes it. Losing focus releases capture; regaining focus requires another
click. Raw relative motion continues at the screen edges. The first capture
starts with zero deltas.

Keep each frame scoped inside the loop: its destructor ends recording and
presents. Create Window before Gpu so Gpu is destroyed before the window.
Frames must finish before their Gpu leaves scope. A minimized window yields an
inert frame; a resize recreates the swapchain, depth image and framebuffers.
The renderer computes aspect from the actual frame dimensions.

## Graphics and assets

`graphics` is the public drawing facade. Constructors forward to the CPU
resource modules; Vulkan handles are internal.

| API | Behavior |
| --- | --- |
| `Gpu::open(window.native_handle())`, `is_ready()` | Create and check the Vulkan renderer. |
| `gpu.begin()`, `gpu.width()`, `gpu.height()` | Begin a frame and read the current render extent. |
| `frame.clear(color)`, `fill_rect(x, y, w, h, color)`, `fill_circle(x, y, radius, color)` | Existing 2D operations. Coordinates are pixels. |
| `frame.draw_cube(camera, position, scale, yaw)` | Compatible white cube. |
| `frame.draw_cube_color(camera, position, scale, yaw, color)` | Colored cube. |
| `frame.draw_plane(camera, position, size: Vec2, color)` | XZ plane; size is full X/Z extent. |
| `frame.draw_sphere(camera, position, radius, color)` | Outward-facing indexed sphere. |
| `graphics::Mesh::new(vertices, indices)` | Copy vertex/index slices into an owned CPU mesh. Invalid indices yield an unready mesh. |
| `graphics::Mesh::cube()`, `plane()`, `sphere(segments, rings)` | Reusable generated meshes. Cube/plane have unit extent; sphere has radius one. |
| `graphics::Vertex::new(position, normal, uv)` | Position/normal Vec3 and UV Vec2; 32-byte vertex layout. |
| `graphics::Material::new(color)` | Base color, metallic = 0, roughness = 1. Fields remain editable. |
| `graphics::Texture::load(path)`, `white()` | Decode PNG or create a 1x1 white texture. |
| `graphics::Model::load(path)` | Load the supported glTF 2.0/GLB subset. |
| Mesh/Texture/Model `is_ready()` | Report load/construction success. Mesh and Model also expose vertex/index counts; Texture exposes width/height. |

3D drawing uses vertex/index buffers, a depth buffer with LESS testing/writing,
back-face culling, and dynamic viewport/scissor. Cube yaw and mesh/model yaw are
**radians**. Positive scale components are required. Primitive/color/mesh/model
draw methods return `bool` for successful resource preparation and recording;
the compatible four-argument `draw_cube` has no return value.

Load resources outside the loop and borrow them when drawing:

```ryn
mesh := graphics::Mesh::cube()
texture := graphics::Texture::load("assets/metal.png")
material := graphics::Material::new(math::Color::WHITE)
model := graphics::Model::load("assets/ship.glb")

// Inside a frame, with view := camera.camera():
frame.draw_mesh(&mesh, view, math::Vec3::ZERO, math::Vec3::ONE, 0.0, material)
frame.draw_mesh_textured(&mesh, &texture, view, math::Vec3::new(2.0, 0.0, 0.0), math::Vec3::ONE, 0.0, material)
frame.draw_model(&model, view, math::Vec3::new(-2.0, 0.0, 0.0), math::Vec3::ONE, 0.0)
```

The first draw uploads and caches buffers/images for that device. A device cache
retains CPU allocations until Gpu destruction, so dropping a caller's resource
handle cannot invalidate submitted drawing. CPU handles can outlive a Gpu.
Rendering/resource methods are for one thread. The initial cache supports up to
256 distinct textures per device and does not evict resources early.

PNG decoding preserves RGBA. GPU upload uses a staging buffer, optimal image,
layout transitions, image view, sampler, and descriptor sets. The current 3D
pipeline is opaque: it does not implement alpha blending, mipmaps, or sRGB/PBR.
`metallic` and `roughness` are stored for later shading; the current shader
uses base color, texture, Lambert sun and ambient light, the point light, and fog.

## Cameras, light, and queries

`three_d::Camera::new(eye, target, up, fov_degrees)` remains available. Public
fields include `aspect`, `near_plane`, and `far_plane` (defaults 16:9, 0.1,
1000). Methods: `move_by`, `look_toward`, `view_matrix`, `projection_matrix`,
`view_projection_matrix`, `view_projection_for(width, height)`, and `center_ray`.
The projection uses Vulkan depth 0..1 and flips clip Y once.

`FpsCamera` exposes `speed`, `sprint_speed`, `sensitivity`, `yaw`, `pitch`,
`fov_degrees`, `near_plane`, and `far_plane`. Defaults are 5 units/s, 10 units/s,
0.12 degrees/pixel, and 60-degree vertical FOV. FPS yaw/pitch are **degrees**;
zero yaw looks along -Z, +90 along +X, and pitch is clamped to -89..89 by
`set_angles`/`look_by`. Methods: `forward`, `right`, `position`, `set_position`,
`set_angles`, `look_by(dx, dy)`, `move_local(forward, right, up, sprint, dt)`,
`update(&window, dt)`, `camera`, and `center_ray`. Combined movement is normalized
so diagonal motion is not faster. Time is seconds.

```ryn
gpu.set_ambient_light(three_d::AmbientLight::new(math::Color::WHITE, 0.25))
gpu.set_directional_light(three_d::DirectionalLight::new(
    math::Vec3::new(-0.4, -1.0, -0.2), math::Color::WHITE, 1.0
))
```

The directional vector points in the direction light travels. Normal inverse
scale and Y rotation are applied before Lambert evaluation. The default device
already has white ambient 0.25 and white directional light 0.8.

`Ray::new(origin, direction)` normalizes nonzero direction. `at(distance)`
evaluates the ray; `intersect_aabb(box)` and `intersect_plane(point, normal)`
return `Option<f32>` distance. An inside AABB hit returns zero. Parallel misses,
hits behind the origin, invalid AABBs, and zero-direction rays are rejected.
Both cameras expose `center_ray()` for interactions.

CPU-only applications should import `rynix::geometry` directly. `Aabb`,
`SphereCollider`, and `Ray` live there; `three_d` retains public aliases for
existing applications. Geometry does not load a window or renderer module.
Additional queries:

| API | Behavior |
| --- | --- |
| `ray.intersect_sphere(sphere)` | Nearest nonnegative hit distance, zero from inside; tangent hits count. |
| `ray.intersect_triangle(a, b, c)` | Double-sided triangle distance; edges count, degenerate/parallel/behind hits fail. |
| `sphere.intersects_aabb(box)`, `sphere.bounds()` | Sphere/box overlap and an enclosing box. A negative radius yields invalid bounds. |
| `box.center()`, `size()`, `closest_point(point)` | Box dimensions and clamped point; use valid boxes. |
| `box.translated(offset)`, `merged(other)` | Translate bounds or enclose two valid boxes. |

Both new ray queries return `Option<f32>` and need no mesh upload or GPU.

`Aabb::new(min, max)` has `is_valid`, `contains(point)`, and `intersects(other)`.
`SphereCollider::new(center, radius)` has `contains(point)` and `intersects(other)`.
Touching boundaries count as intersections. These are CPU geometry queries,
independent of Vulkan; they do not add a physics solver.

## Portable camera picking and transforms

`rynix::camera::Camera` contains the CPU camera implementation;
`three_d::Camera` remains a public alias with its compatible constructor.
`Camera` and `FpsCamera` provide `screen_ray(x, y, width, height)` and
`world_to_screen(point, width, height)`, returning `Option` on invalid inputs.
Coordinates start at the top-left; `(width/2, height/2)` is the center ray.
Both methods derive aspect from the supplied extent and apply the Vulkan Y flip
once. Screen rays may use coordinates outside the viewport for dragging tools.

`world_to_screen` returns pixel X/Y and Vulkan depth (near = 0, far = 1).
It rejects points at/behind the eye; in-front points outside clipping bounds are
still projected. `Camera::is_visible` tests viewport and depth bounds.
`Camera::is_valid` rejects nonfinite parameters and degenerate eye/target/up bases.

```ryn
// view := camera.camera(), after polling input:
pick := view.screen_ray(window.mouse_x() as f32, window.mouse_y() as f32,
    frame.width(), frame.height())
target := three_d::SphereCollider::new(math::Vec3::ZERO, 1.0)
hit := choose pick {
    Option::Some(ray) => ray.intersect_sphere(target).is_some(),
    Option::None => false,
}
echo hit
```

`rynix::transform::Transform3D::new(position, rotation, scale)` applies scale,
then X/Y/Z rotations in radians, then translation. `identity`, `matrix`,
`inverse_matrix`, `transform_point`, `transform_vector`, `transform_normal`, and
`transform_aabb` provide CPU scene operations. Inversion supports negative and
nonuniform scale; singular/nonfinite or unrepresentable inverses return `None`.
Normals use inverse-transpose and normalization. Bounds enclose all eight
transformed corners, including rotations and reflections. The renderer's
existing draw signatures still accept position/scale/yaw.

`Mat4` also provides `transform_vector` (w=0), `transform_vec4`, `transposed`, and
`is_finite`. Use explicit vector `add/sub/mul/div` methods with the current native
compiler; see quick_start for executable examples.

## Model subset

The loader supports glTF 2.0 JSON with an external binary buffer, or GLB 2.0
with its BIN chunk. It reads the first mesh's first TRIANGLES primitive:
float32 POSITION/NORMAL/TEXCOORD_0, strided buffer views, and unsigned 8/16/32-bit
indices. Missing indices become sequential; missing normals are generated from
triangles; missing UVs become zero. Bounds are checked before reading buffers.

The first primitive's material supplies baseColorFactor, metallicFactor,
roughnessFactor, and a PNG baseColorTexture. PNG may be external or an embedded
bufferView in GLB. Relative file paths resolve against the model file, including
UTF-8 paths. Failure produces an unready Model, with partial allocations freed.

This subset uses mesh-local coordinates. It does not apply the glTF node/scene
hierarchy, node transforms, skins, animations, morph targets, multiple
meshes/primitives/materials, sparse or normalized accessors, data URIs, JPEG,
texture transforms, or required extensions. These limitations are deliberate
and should be considered when exporting a model.
File names may contain literal UTF-8 characters; JSON `\u` escape sequences in
file names are not decoded by this minimal reader.

## Window, math, and time

Window methods retain open/poll/close, width/height, set_size/set_title,
key_down/key_pressed/key_released, mouse_down/mouse_pressed/mouse_released,
mouse_x/mouse_y, and is_focused. New relative input is `mouse_delta_x/y`,
`capture_mouse() -> bool`, `release_mouse()`, and `mouse_captured() -> bool`.
Read input after each poll. Auto-repeat is not a new press; a tap within a poll
records both press and release. Unfocused windows report no held keys.
On Windows, WM_CLOSE/WM_DESTROY update `is_open()` immediately without posting a
thread-wide WM_QUIT. Linux handles WM_DELETE_WINDOW and destroy/unmap/focus events
when polling its per-window X connection. Capture hides/confines/recenters the
pointer; this currently uses core X11 motion rather than XInput2 raw motion.
Losing focus releases capture and held keys. Left/right Shift/Ctrl/Alt are
aggregated correctly. Explicit close and Guard drop are safe after native close.

Math includes Vec2/3/4 arithmetic, dot/length, Vec3 cross/normalization,
try_normalized, ZERO/ONE/UP, from_angles (radians), Color RGB/RGBA and named
colors, column-major Mat4 translation/scale/rotations/perspective/look_at/mul/
transform_point, pi/radians/degrees/lerp, and scalar_min/scalar_max/clamp_value.
`time::Clock` has start/tick/delta/elapsed/fps; tick caps long stalls at 0.25 s.
`Vec2` has ZERO/ONE and `try_normalized`; Vec2/Vec3 `normalized_or_zero` return
zero for a zero-length vector, avoiding division by zero. `math::is_finite`
rejects NaN and infinities.

`time::FixedStep::new(seconds, max_steps)` separates simulation from rendering.
`advance(frame_seconds)` returns how many updates to run using `delta()` as the
constant dt. `alpha()` is the fractional remainder for render interpolation.
When the update limit is reached, whole excess steps are discarded and counted
in `dropped_seconds()`, retaining the fraction. `reset()` clears both counters.
An invalid interval defaults to 1/60 second, a zero limit becomes one, and
nonpositive/NaN/infinite frame durations are ignored. Keep the configured interval
and catch-up limit within a practical range.

```ryn
mut simulation := time::FixedStep::new(1.0 / 120.0, 16)
// Inside the frame loop, after reading input:
steps := simulation.advance(clock.tick())
mut i: u32 = 0
while i < steps {
    body.step(solids.as_slice(), simulation.delta())
    i += 1
}
// Render here; previous_position.lerp(body.position, simulation.alpha())
// can interpolate between states if previous_position is saved before each step.
```

The character integrator is semi-implicit Euler, so equal simulation steps
matter for reproducible gravity. FixedStep does not change Clock's stall cap;
its discarded counter describes only the time supplied to `advance`.

## Gameplay helpers

These modules are pure Ryn. They are CPU-side and need no Vulkan device, except
where a Gpu method is named.

**Character and collision** (`rynix::physics`). `CharacterController::new(feet,
size)` describes a box by its bottom-centre position and full positive extent.
`step(&solids, dt)` applies gravity (`gravity`, default 20 units/s²), then sweeps
X, Z and Y against the nearest faces of `geometry::Aabb` solids. This checks the
entire travel rather than discrete positions, so even a very fast, small body
cannot jump over a thin wall along an axis. Cost is linear in the number of solids, independent of speed. Tangential movement along a touched face is allowed.
`grounded` is true after landing, including zero-gravity rest; moving off a ledge
clears it. `jump()` starts a jump of `jump_speed` (default 7) only while grounded.
Invalid solids and invalid/nonpositive dt or nonpositive size are ignored.

Solids are a slice: use `solids.as_slice()` on a `Vec<geometry::Aabb>`.
Existing `Vec<three_d::Aabb>` also works because the type is an alias. Spawn
outside solids; existing penetration is not pushed out. Position, velocity,
gravity and size should be finite. Collision remains axis-aligned, with no
slopes, steps, rotation or general multi-body solver. Use FixedStep for a stable
simulation cadence.

**Procedural helpers** (`rynix::procgen`). `Random::new(seed)` is a xorshift32
generator with `next_u32`, `next_unit` (`[0, 1)`), `range`, and `range_i32`.
`value_noise(x, y, seed)` and `fractal_noise(x, y, octaves, seed)` return values in
`[0, 1]`. `Terrain::new(seed, scale, height)` with `height_at(x, z)` returns a height
in `[0, height]`. The same seed always gives the same output.

**Text** (`rynix::text` and `Frame::draw_text`). A built-in 5x7 bitmap font covers
printable ASCII. Lowercase letters draw as capitals, and other codes draw as a solid
box. `frame.draw_text(x, y, label, scale, color)` draws with filled rectangles, so it
needs no texture. `text::width(label, scale)` gives the pixel width. Text is drawn
after the 3D scene for HUD use; each lit row run is one 2D draw.

**Audio** (`rynix::audio`). Windows uses waveOut/winmm, and Linux uses ALSA.
Both play 16-bit mono PCM at 44100 Hz. `Sound::tone(frequency, seconds, volume)` and `Sound::silence(seconds)`
generate samples in Ryn. `Output::open()` gives a device; `is_ready()` reports whether
it opened. `play(&sound)` stops any sound already playing and returns whether the new
one started. `is_playing()` and `wait()` track completion. Without a device, `open`
returns an output that reports not ready and does nothing. Linux feeds playback
in a native Ryn worker, so long sounds do not require status polling to finish.
A mutex protects device/buffer state; stop/replacement and destruction join/stop
work before freeing samples or unloading libraries. Public Output operations are
intended for the application's audio/game thread.

**Fog and point light** (`three_d::Fog`, `three_d::PointLight`, `gpu.set_fog`,
`gpu.set_point_light`). Both are evaluated per pixel in the mesh fragment shader.
Fog is linear in distance from the eye: `Fog::linear(color, start, end)`, and
`Fog::off()` disables it. A point light fades linearly to zero at its radius and adds
`colour * intensity * falloff * max(dot(normal, to_light), 0)`; `intensity 0` turns it
off. The mesh push block is 224 bytes, so `Gpu::open` requires a device whose
`maxPushConstantsSize` is at least 224 (256 is common). If it is smaller, the Gpu is
not ready. The shared Gpu initialization also requires this limit for 2D use.

## Examples and verification

Run from the Rynix root so fixture paths resolve:

```sh
python3 tools/test.py                 # check/build all examples, run CPU checks
python3 tools/test.py --native        # also open native windows/Gpu/audio devices
python3 tools/test.py --compiler /path/to/ryn --native
ryn run examples/fps_3d
ryn run examples/game_features
```

On Linux/Windows the runner checks/builds every example and runs ten CPU programs:
math_check, physics_check, geometry_check, time_check, projection_check,
transform_check, quick_start, camera_check, cpu_3d and features_check.
With `--native`, Linux runs window_smoke, graphics_smoke, linux_native_smoke and
audio_smoke; Windows runs window_smoke, graphics_smoke, native_3d_smoke and
audio_smoke. Interactive examples are built but not run unattended. Individual
commands have a 120-second timeout and stop on failure.
The PowerShell equivalent on Windows is `./tools/test.ps1 -Native`.

`fps_3d` is a courtyard with stairs, walls, columns, colored primitives,
textured GLB crates, and a ray-based crosshair highlight. It uses the controls
in the minimal example. The original quick_start/window/math_check/window_smoke/
graphics_smoke examples remain. New camera_check and cpu_3d are GPU-free;
native_3d_smoke validates Windows resources, input edges, resize/minimize/restore,
and closing. linux_native_smoke validates native Linux uploads/draws, actual
rendered clear/rectangle pixels, keyboard repeat/tap/modifier transitions, extent
changes and independent window close. input_smoke is an interactive Windows
Raw Input/focus regression. physics_check and
features_check are GPU-free checks of the gameplay helpers. audio_smoke tests tones, completion without polling, stop and replacement through
the default audio device. game_features is an interactive demo
of procedural terrain, a character with gravity and jumping at a fixed 120 Hz, fog, a point light,
text, and audio; the unattended test script does not run it.

See [README-VALIDATION.md](README-VALIDATION.md) for architecture, library-side
compatibility fixes, test commands and separate compile/CPU/native/pixel evidence.
Linux/X11 and Windows share the Vulkan backend.

## License

Mozilla Public License 2.0. See [LICENSE](LICENSE).
