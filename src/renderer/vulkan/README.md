# Vulkan backend

Vulkan is the graphics backend. The implementation currently lives in
`src/graphics.ryn`, with generated entry-point names and SPIR-V words in
`src/vk_data.ryn`. Vulkan handles, enums, and setup details must stay inside the
backend; public APIs expose renderer-independent concepts only.


Linux and Windows use the same pipeline/device/swapchain/cache implementation.
Linux creates `VK_KHR_xlib_surface` directly from the Ryn X11 backend;
Windows retains `VK_KHR_win32_surface`. No SDL layer is involved.
C ABI setup records with pointers/nested fields use owned C-layout memory,
while the mesh push block is flat 224-byte scalar data. This avoids unsupported
stack-shadow and aggregate forms in Ryn 0.1.7 without compiler modifications.
The renderer still requires `maxPushConstantsSize >= 224`.
