# OpenGL support

Use `QOpenGLWidget` from `kestrelui.QtWidgets` to embed GL content in a
widget tree. `QOpenGLWindow` in `kestrelui.QtGui` runs the same lifecycle
in a top-level window. Both support drawing with the built-in ctypes
function table. Applications can also issue GL calls with PyOpenGL.

## Rendering and lifecycle

1. KestrelUI creates a context with a hidden SDL2 window or a Linux EGL
   pbuffer. The visible window keeps its raster backing store.
2. With that context current, KestrelUI calls `initializeGL()` once. It
   allocates a color FBO at the logical size multiplied by DPR, with
   optional depth, stencil and multisampling. It calls
   `resizeGL(w, h)` with logical dimensions and sets the GL viewport in
   physical pixels.
3. `paintGL()` draws into the bound FBO. When changing the framebuffer
   binding with raw GL, use `defaultFramebufferObject()` to return to
   the widget or window target.
4. KestrelUI resolves MSAA, reads RGBA pixels with `glReadPixels`, and
   reverses the rows for the top-left image origin. The QImage carries
   the target DPR and is painted with the same clipping, styling,
   sibling stacking and raster presentation as other widgets. Ordinary
   QPainter drawing directed at the GL widget during `paintGL()` is
   recorded as a raster overlay and replayed over the readback.

Call `update()` to schedule a paint. Use `makeCurrent()` and
`doneCurrent()` when issuing GL commands outside the lifecycle hooks.
Use `grabFramebuffer()` for GL pixels, or `QWidget.grab()` for the
composited widget and its children. A GL widget emits `aboutToCompose`
just before the raster window flush and `frameSwapped` after it.
Offscreen captures do not trigger those presentation signals.

Readback is synchronous and can stall the graphics pipeline. At 4 bytes
per pixel a 1280 × 720 logical target at DPR 2 transfers about 14 MiB
for each readback, plus CPU row reversal and raster composition. A
double-buffered PBO path would add frame latency and state management.
The current implementation uses immediate readback so the presented
frame and framebuffer capture can reflect the same draw. Render time
depends on scene complexity, pixel area, samples and the driver.

## Providers

| Platform | Context provider | Verification |
| --- | --- | --- |
| Linux desktop | Hidden SDL GL window, with EGL fallback | SDL context exercised with SDL's offscreen driver on the test host |
| Linux headless | Mesa surfaceless EGL display and a small pbuffer, with SDL fallback | Mesa llvmpipe desktop GL and GLES tested offscreen |
| Windows | Hidden SDL GL window using the installed driver | Desktop runtime unverified |
| macOS | Hidden SDL GL window using system OpenGL | Desktop runtime unverified |

KestrelUI loads the system GL implementation at runtime through SDL or
`libEGL.so.1`. GL libraries and drivers are supplied by the OS.
Mesa is predominantly MIT licensed and libglvnd uses MIT-style terms.
PyOpenGL 3.1.10 is BSD licensed and optional. The isolated ecosystem
runner uses its pure-Python wheel. No runtime dependency was added.
[Mesa licensing](https://docs.mesa3d.org/license.html),
[libglvnd license](https://sources.debian.org/src/libglvnd/1.7.0-3/debian/copyright/),
[PyOpenGL package](https://pypi.org/project/PyOpenGL/3.1.10/).

## Environment variables

| Variable | Effect |
| --- | --- |
| `KESTRELUI_OPENGL` | `auto` prefers EGL on headless Linux and SDL on the desktop. `egl` (Linux) and `sdl` select only that provider. `0` disables context creation for fallback testing. |
| `SDL_VIDEODRIVER` | Use `offscreen` to run SDL without a desktop window. Linux without `DISPLAY` or `WAYLAND_DISPLAY` uses the headless provider order. |
| `KESTRELUI_SDL2_LIBRARY` | Overrides the system SDL library lookup. |
| `KESTRELUI_PLATFORM`, `QT_SCALE_FACTOR` | `KESTRELUI_PLATFORM=offscreen` selects the in-process raster platform. Set `QT_SCALE_FACTOR=2` there to test DPR 2. |
| `LIBGL_ALWAYS_SOFTWARE` | Mesa's `1` setting selects software rendering where supported. |
| `PYOPENGL_PLATFORM` | Set to `egl` before importing PyOpenGL when using EGL. For SDL use the PyOpenGL platform matching SDL's native widget context. |

A headless example run:

```sh
env -u DISPLAY -u WAYLAND_DISPLAY SDL_VIDEODRIVER=offscreen \
    KESTRELUI_PLATFORM=offscreen QT_SCALE_FACTOR=2 \
    python3 examples/opengl_cube.py --frames 30
```

Set `KESTRELUI_OPENGL=0` to run the same example with the raster
“OpenGL unavailable” message.

## Compatibility limits

- When context creation fails, `QOpenGLContext.create()` returns false
  and KestrelUI logs the first reason. The widget keeps its raster
  placeholder behavior. `QGraphicsView.setViewport(QOpenGLWidget())`
  retains the GL widget if its context is available and continues to
  draw the graphics scene with the raster painter. When unavailable it
  installs a plain QWidget.
- `QOffscreenSurface` carries surface validity and format information.
  Each context owns the actual native drawable. Swap interval and
  buffering preferences have no effect on the raster window's
  presentation timing.
- The function tables cover common desktop and ES operations with
  ctypes calling conventions. Use ctypes arrays or addresses for
  pointer arguments, or `getProcAddress()` for a driver entry point
  outside the table. Choose compatible versions and providers for
  sharing. Create and destroy SDL surfaces on the GUI thread, and
  release current bindings before moving a context to another thread.
- The helpers cover 2D textures, tightly packed pixels, a single color
  attachment per FBO and common shader uniforms. KHR_debug is optional.
  Framebuffer preservation depends on the selected update behavior and
  driver support. The window's partial-update modes call underlay and
  overlay hooks into the same GL target.
- QOpenGLPaintDevice has no implementation. QPainter draws into the
  raster surface, and native QPainter commands and GL commands cannot
  be interleaved inside a graphics scene. Use a plain `QOpenGLWidget`
  viewport for raster graphics items in pyqtgraph instead of its
  viewport subclass that opts into native QPainter commands. See
  [API coverage](API_COVERAGE.md#qtgui) for helper subsets.
