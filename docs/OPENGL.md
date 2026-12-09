# OpenGL support

The `QOpenGL*` classes, including `QOpenGLWidget`, are unavailable in the
KiteUI 0.x series. They are **not planned for 0.1**.

KiteUI paints widgets into Skia raster buffers. SDL owns the native windows
and presents those pixel buffers. An OpenGL widget would need a current GL
context with a GPU-backed render target that can participate in the widget
paint and presentation lifecycle. The raster path does not supply either.

The planned path starts with an SDL-managed GL context and a Skia GPU surface
that shares that context. A PyOpenGL-compatible `QOpenGLWidget` can then expose
the context for drawing while KiteUI composes and presents the result. The
context and frame lifecycle will need to handle resizing, device pixel ratio,
and teardown across supported SDL platforms.
