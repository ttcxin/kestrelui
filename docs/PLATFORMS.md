# Windows, macOS, and Linux

KestrelUI's wheel is pure Python (`py3-none-any`). Desktop rendering also needs an SDL2-compatible shared library for the architecture of the Python interpreter. The Skia and HarfBuzz dependencies install their own platform wheels. The SDL2 support floor is 2.24.

## Install SDL2

| OS | Installation and discovery |
| --- | --- |
| Linux | Install the distribution's SDL2 runtime. On Debian and Ubuntu use `sudo apt install libsdl2-2.0-0`. On Fedora use `sudo dnf install SDL2`. The system lookup probes `SDL2-2.0` and `libSDL2-2.0.so.0`. |
| Windows | Extract the matching SDL2 runtime archive. In PowerShell, set `$env:KESTRELUI_SDL2_LIBRARY = 'C:\absolute\path\SDL2.dll'`. CI verifies the official x64 archive's SHA-256 and exports the full path to the extracted DLL. [SDL2 release assets](https://github.com/libsdl-org/SDL/releases/tag/release-2.32.10) |
| macOS | Install `brew install sdl2-compat`. The loader checks Homebrew's Apple Silicon and Intel prefixes. For a custom prefix, run `export KESTRELUI_SDL2_LIBRARY="$(brew --prefix sdl2-compat)/lib/libSDL2.dylib"`. A classic SDL2 dylib or `SDL2.framework` also works as an explicit library. [Homebrew formula](https://formulae.brew.sh/formula/sdl2-compat) |

The search starts with `KESTRELUI_SDL2_LIBRARY`, then checks `kestrelui/platform/sdl2/lib/` for the platform's default library filename. The published wheel leaves this directory empty. The loader then tries the system lookup name and default name. On macOS it also tries `libSDL2.dylib`, the standard Homebrew library paths, and `SDL2.framework/SDL2` in the application's `Contents/Frameworks`, the user's `~/Library/Frameworks`, and `/Library/Frameworks`. Windows bare DLL discovery follows Python's secure DLL search. Use the explicit full path for portable ZIP installs. `python -m kestrelui` reports the selected library and version.

## Platform inventory

**Linux** results use the in-process offscreen backend and real SDL2 with its offscreen video driver. **Windows** and **macOS** results use lexical path modules, native-call doubles, decoded SDL events, and static review. The hosted Windows and macOS matrix will exercise native Python and library loading. Display-server features such as Retina monitor changes and IME candidate windows still need a desktop run.

| Feature and implementation | Linux | Windows | macOS | Verification |
| --- | --- | --- | --- | --- |
| `QDir`, `QFileInfo`, `QUrl` | POSIX separators and leading root | Drive, drive-relative, rooted, and UNC paths represented with slashes. File URLs escape reserved characters and preserve UNC authorities. | POSIX paths, including application bundles, spaces and Unicode spellings | `test_paths.py` runs `ntpath` and `posixpath` tables. Real file and URL tests cover file metadata and file I/O. |
| `QFile`, `QSaveFile`, `QTemporaryFile`, `QIODevice` | POSIX open, no-clobber rename through link/unlink, binary data by default | Native binary descriptors and no-clobber rename. Text devices translate CRLF. Windows permission operations expose the Python/Win32 writable bit. | Same POSIX strategy as Linux | Core I/O suite covers text/binary data, rename collision, error recovery, and atomic file replacement. Windows-only file system operations await CI. |
| `QFileSystemModel`, `QDirModel`, `QFileDialog`, `QFileSystemWatcher` | Synchronous local listing and polling. Chooser uses a root shortcut. | Case-normalized model lookups, drive and UNC paths, one shortcut per drive. Watches use polling. | Case equivalence follows filesystem identity checks. App bundles are ordinary traversable folders. | Simulated drive and share lookups, differing volume case behavior, and real chooser/model tests. Poll interval uses `KESTRELUI_FSWATCH_INTERVAL_MS`. |
| `QStandardPaths` | HOME and XDG config, data, cache, runtime and user-dir settings. Shared configuration and data paths are ordered. | USERPROFILE with separate APPDATA, LOCALAPPDATA, PROGRAMDATA, SystemRoot and temporary directories. Uses conventional profile subfolders for Desktop, Documents, Music, Movies, Pictures and Downloads. | Home-relative Library directories, system Library fallbacks, and a bundle's `Contents/Resources` for app data | Simulated writable/shared location tables and real locate/executable tests. Windows redirected profile subfolders need explicit application configuration. [Qt folder definitions](https://doc.qt.io/qt-6/qstandardpaths.html) |
| `QSettings` | Native `.conf` and explicit INI format use XDG config roots. | `winreg` under HKCU/HKLM Software. Key lookup ignores case and nested groups become subkeys. Scoped INI files use APPDATA or PROGRAMDATA. Explicit disk paths use files. | Binary plist under user or system Library/Preferences. Application domains produce reverse-DNS file names. Native settings can read legacy JSON from XDG_CONFIG_HOME. | Registry fake, actual plist/INI readback, legacy JSON, type and array round trips, failed-write retries and multiple instances. [Qt storage behavior](https://doc.qt.io/qt-6/qsettings.html) |
| `QFileSelector`, `QResource`, `uic`, `rcc` | Locale, distro, `linux`, `unix` selectors | Locale and `windows`; native asset roots including UNC | Locale, `osx`, `darwin`, `mac`, `macos`, `unix`; native paths include bundles | Simulated selectors, compiled resource modules and chooser tests. Resource names use forward slashes. `QT_FILE_SELECTORS` and `QT_NO_BUILTIN_SELECTORS` override built-ins. |
| `QStorageInfo`, `QLockFile` | `/proc/mounts`, `statvfs`, POSIX PID and inode checks | Drive mask, free-space and read-only flags via kernel32. Stale lock ownership checks use registry-independent process handles and file signatures. | Mount output, `statvfs`, POSIX PID and inode checks | Real Linux storage and lock tests and Windows drive chooser path coverage. Windows mount metadata and macOS mount probing await CI. |
| `QProcess` | Native argument vectors, selector-driven process pipes, new session for detached processes, SIGTERM/SIGKILL | CRT quoting via `list2cmdline`, native executable search and explicit path suffix handling. Case-insensitive environment, `PeekNamedPipe` reads, detached process flags, `WM_CLOSE` for termination and `TerminateProcess` for kill. High-bit exit codes count as crashes. | Same POSIX process strategy as Linux | Thirty-two quotation vectors, executable suffix tests, environment, detached flags and exit classification. Linux runs real process and pipe tests. |
| SDL loading and diagnostics | Shared object plus `dladdr` for diagnostics | DLL plus GetModuleFileNameW | Dylib or framework plus `dladdr` | Linux real SDL2, simulated candidate order, official Windows ZIP digest and Homebrew formula review. |
| SDL creation, display geometry, and DPI | HiDPI flag and renderer-size ratio | SDL DPI-awareness `permonitorv2` and DPI-scaled coordinates before video initialization | Retina-capable window flag and drawable pixels; borderless topmost popups are positioned in desktop coordinates | 1, 1.25, 1.5 and 2 DPR simulations, logical geometry, physical backing surface and display-change notifications. [SDL DPI scaling](https://wiki.libsdl.org/SDL2/SDL_HINT_WINDOWS_DPI_SCALING) |
| Keyboard, native sequence text and menu display | KDE/X11 defaults with GNOME table available | Windows StandardKey bindings and portable-style native captions | Command maps to Qt Control by default; `AA_MacDontSwapCtrlAndMeta` changes the mapping while standard shortcuts keep their hardware modifiers. Menus show native modifier and navigation glyphs. | StandardKey tables, raw decoded key events, modifier keycodes and native text round trips. [Standard shortcuts](https://doc.qt.io/qt-6/qkeysequence.html#standard-shortcuts) |
| Widget platform conventions | Leading-aligned tabs, accept before reject, Classic wizard style, and mnemonic underlines on keyboard cues | Same tab, button and mnemonic conventions as Linux, with Modern wizard style | Centered tabs, reject before accept, Mac wizard style with macOS button labels and Cancel on the left, and hidden mnemonic underlines | Simulated platform tests cover dialog button order, wizards, tab alignment and mnemonic repainting. Line editors use platform StandardKey bindings and add Ctrl+Y for redo on Linux and Windows. |
| Mouse, wheel, touch and drag actions | SDL logical input, fractional wheel deltas, control/shift drag modifiers | Same SDL coordinates, wheel decode and modifier convention | SDL wheel inversion flag is carried through to Qt. Option selects drag copy; Command mapping applies to pointer events as well. | Decoded wheel events cover legacy/new SDL coordinate layouts, normal/flipped directions and fractional scroll. Drag-routing tests simulate all three OSes. |
| Clipboard and IME | SDL UTF-8 clipboard, optional native primary selection, per-window input rect | SDL UTF-8 clipboard and logical IME input rect | SDL UTF-8 clipboard and logical IME input rect | Clipboard ownership, text round trip, pending rectangle applied on focus, real SDL UTF-8 input/preedit tests. Rich MIME and the Qt search buffer are local to KestrelUI. |
| Text and fonts | FontMgr with Inter/Noto-family candidates and Noto Color Emoji | FontMgr with Segoe UI Variable Text and Segoe UI, regional YaHei/JhengHei/Yu Gothic/Malgun fallback, and Segoe UI Emoji | FontMgr with system UI/SF candidates and Helvetica Neue fallback, PingFang/Hiragino/Apple SD Gothic, and Apple Color Emoji | Simulated FontMgr exercises default UI, four CJK locales and native emoji ordering. Installed family availability and native raster appearance depend on the host. |
| `QLibrary`, `QPluginLoader` | .so names and versions, dlclose; Python plugins | .dll names, FreeLibrary; Python plugins | .dylib/.bundle/.so names, dlclose; Python plugins | Library lookup, native symbol calls and unload tests run against the host math library in CI. |
| `QSocketNotifier`, `QWinEventNotifier`, IPC | POSIX descriptors, including pipes, and flock-backed IPC | Socket selectors accept WinSock handles. `QWinEventNotifier` polls waitable handles with `WaitForSingleObject`. Flock-backed IPC is unavailable. | POSIX descriptors and flock-backed IPC | Existing descriptor, process, and IPC suites cover available hosts. Windows handle polling needs native coverage. |
| `QSysInfo`, product metadata, `QOperatingSystemVersion` | freedesktop OS data and uname-style kernel metadata. The OS version enum reports Unknown on desktop Linux. | Windows product and kernel version strings, build architecture from Python's platform tag, and version segments from `sys.getwindowsversion()` | macOS product version and version segments from `platform.mac_ver()`, with Darwin kernel metadata | Core system-value tests and static review. Android, iOS, tvOS and watchOS also have OS type mappings. |
| `QDateTime`, `QTimeZone`, `QLocale` | POSIX timezone database or `TZ`, locale environment | OS current-offset fallback. IANA zone names need a TZif database through `PYTHONTZPATH` or Python's optional tzdata. | System timezone database or `TZ`; locale environment | Named-zone DST tests. CI extracts two pinned IANA TZif fixtures on Windows without installing a package. [Python zoneinfo](https://docs.python.org/3/library/zoneinfo.html) |
| `QPrinter`/system services, `QMacCocoaViewContainer` | CUPS command discovery and submission when present | Shell print verb through `os.startfile`, PDF fallback | CUPS commands where present; Cocoa view container is a compatibility stub | PDF and POSIX spool tests. Windows shell printing and Cocoa embedding need native coverage. |
| Accessibility | AT-SPI through optional Jeepney and D-Bus | No native bridge | No native bridge | Linux private D-Bus integration test. `KESTRELUI_ACCESSIBILITY`, `AT_SPI_BUS_ADDRESS`, and `DBUS_SESSION_BUS_ADDRESS` select or configure the bridge. |
| Tooling, CI and wheel | Distribution SDL2 and AT-SPI packages; Linux x86-64 dependency audit | Official checksummed runtime ZIP in PowerShell; TZif fixtures for tests | Homebrew SDL2 compatibility dylib | Linux/macOS/Windows × Python 3.11–3.13. Offline workflow structure tests cover conditional steps, matrix and cache references. Packaging build checks wheel/sdist. |

SDL's other startup hints enable focus click-through and extended IME editing, request the native candidate UI where supported, and disable renderer vsync. `KESTRELUI_SDL_RENDERER=software` selects the software renderer. `SDL_VIDEODRIVER=offscreen` keeps SDL active while preventing native desktop windows. `KESTRELUI_PLATFORM=offscreen` selects the in-process backend, whose scale can be set by `QT_SCALE_FACTOR`. Animation, clipboard, theme and locale simulation use the same logical geometry as the desktop backend.

`QSettings` reads legacy Kestrel JSON when the native scoped store is absent, then writes the native format on sync. Explicit `.json` NativeFormat paths keep their JSON representation. INI and custom registry/plist value encodings preserve typed Kestrel values, including byte arrays, supported Qt values, and lists/maps. Registry type encodings beyond native strings and unsigned integers, plist preference synchronization with other applications, and Qt's global settings fallback chain have limited interoperability.

The project policy and existing open dependency audit are recorded in [Third-party notices](../THIRD_PARTY_NOTICES.md). This platform work adds no runtime or development dependencies.

## Environment variables

“All” means Linux, Windows and macOS. The table covers KestrelUI's named reads and the platform overrides used through Python and SDL for the features above. Bulk environment copies inherit the caller's variables. CUPS child commands receive `LC_ALL=C` so their output can be parsed consistently.

| Variable | Platforms | Purpose | Default |
| --- | --- | --- | --- |
| `APPDATA` | Windows | Absolute roaming directory for `QStandardPaths` and user-scoped `QSettings` files | `<home>/AppData/Roaming` |
| `AT_SPI_BUS_ADDRESS` | Linux | Supplies the AT-SPI bus address. With `KESTRELUI_ACCESSIBILITY=1`, this can bypass the session bus lookup. | Obtain the address from the session bus when the bridge starts |
| `DBUS_SESSION_BUS_ADDRESS` | Linux | Signals that a session bus is available and supplies its address to Jeepney | Unset. Automatic startup needs this or `AT_SPI_BUS_ADDRESS`. |
| `DISPLAY` | Linux | An X11 display selects the desktop-first OpenGL provider order when SDL is using a desktop driver. | Unset in headless runs |
| `HOME` | Linux, macOS | Home directory for `QStandardPaths` and Python home expansion | `Path.home()` for `QStandardPaths`, which uses the user database on POSIX if HOME is unset |
| `HOMEDRIVE` | Windows | Drive component of Python's home lookup when `USERPROFILE` is unavailable | Empty drive component |
| `HOMEPATH` | Windows | Path component of Python's home lookup when `USERPROFILE` is unavailable | Python requires a home path if `USERPROFILE` is unset |
| `KESTRELUI_ACCESSIBILITY` | Linux | `0` disables the AT-SPI bridge. `1` bypasses the desktop accessibility status check. | Automatic when a bus is advertised, Jeepney is installed and desktop accessibility is enabled |
| `KESTRELUI_ANIMATIONS` | All | `0` makes toolkit animations complete immediately. Read at import. | Animations enabled |
| `KESTRELUI_FSWATCH_INTERVAL_MS` | All | Filesystem watcher polling interval in milliseconds. Values below 1 are clamped to 1. | 500 ms if unset or invalid |
| `KESTRELUI_NO_ANIMATIONS` | All | Any nonempty value skips the `QToolBox` transition and disables `QMovie`'s frame-processing time adjustment. | Unset |
| `KESTRELUI_OPENGL` | All | Selects `auto`, `sdl`, Linux `egl`, or `0` to disable OpenGL. | `auto` |
| `KESTRELUI_PLATFORM` | All | Chooses `sdl2` or `offscreen` when `createPlatform()` receives no explicit name | `sdl2` |
| `KESTRELUI_SDL2_LIBRARY` | All | First SDL2 library candidate, before bundled and system lookup | Unset |
| `KESTRELUI_SDL_RENDERER` | All | `software` skips the accelerated renderer attempt | Try accelerated, then software |
| `LANG` | All | Locale for `QLocale.system()` after `LC_ALL` and `LC_NUMERIC` | Python's current locale, then `C` |
| `LC_ALL` | All | First locale override for `QLocale.system()` | `LC_NUMERIC` if set, then `LANG`, Python's current locale or `C` |
| `LC_NUMERIC` | All | Locale for `QLocale.system()` when `LC_ALL` is empty or unset | `LANG` if set, then Python's current locale or `C` |
| `LOCALAPPDATA` | Windows | Absolute root for local data, config, and cache locations in `QStandardPaths` | `<home>/AppData/Local` |
| `PATH` | All | Executable discovery through `shutil.which()` in `QStandardPaths` and CUPS discovery, and through the host process launcher in `QProcess` | Python or OS executable search defaults |
| `PATHEXT` | Windows | Executable suffixes used by `shutil.which()` in `QStandardPaths.findExecutable()` | Python's default executable suffixes |
| `PROGRAMDATA` | Windows | Absolute root for shared data and config in `QStandardPaths` and system-scoped `QSettings` files | `ProgramData` on the home drive for `QStandardPaths`, `C:/ProgramData` for `QSettings` |
| `PYTHONTZPATH` | All | Python `zoneinfo` search path for IANA time zones | Python's compiled-in search paths, with optional `tzdata` package fallback |
| `QT_API` | All | Selects `pyqt6` or `pyside6` for the QtPy alias when the binding alias is enabled | KestrelUI identity if unset |
| `QT_FILE_SELECTORS` | All | Comma-separated `QFileSelector` selectors after explicit extras and before built-ins. Cached on first use. | No environment selectors |
| `QT_NO_BUILTIN_SELECTORS` | All | Any nonempty value suppresses the locale, language and platform selectors | Built-ins enabled |
| `QT_PLUGIN_PATH` | All | Existing directories included in `QCoreApplication.libraryPaths()` | Empty |
| `QT_SCALE_FACTOR` | All | Positive finite device pixel ratio for the in-process offscreen backend | 1 if unset or invalid |
| `SDL_VIDEODRIVER` | All | Chooses the SDL2 video driver. `offscreen` keeps SDL active without opening desktop windows. | SDL auto-detection |
| `SystemRoot` | Windows | Absolute Windows directory for `QStandardPaths` fonts | `Windows` on the home drive |
| `TEMP` | All | On Windows, first absolute `QStandardPaths` temp override. Also a Python `tempfile` candidate on all platforms. | `TMP`, then `<local app data>/Temp` for `QStandardPaths` on Windows. Python checks `TMPDIR` first and falls back to its platform temp directory search. |
| `TMP` | All | On Windows, second absolute `QStandardPaths` temp override. Also a Python `tempfile` candidate on all platforms. | `<local app data>/Temp` for `QStandardPaths` on Windows, or Python's platform temp directory search for `tempfile` |
| `TMPDIR` | All | First candidate in Python's `tempfile.gettempdir()` search | `TEMP`, then `TMP`, then Python's platform temp directory search |
| `TZ` | All | IANA time zone for local date/time conversion, with an optional leading colon | `/etc/localtime` where available, then the OS local offset |
| `USERPROFILE` | Windows | Home directory for `QStandardPaths` and Python home expansion | `Path.home()` for `QStandardPaths`, with `HOMEDRIVE` and `HOMEPATH` as Python's fallback |
| `WAYLAND_DISPLAY` | Linux | A Wayland display selects the desktop-first OpenGL provider order when SDL is using a desktop driver. | Unset in headless runs |
| `XDG_CACHE_HOME` | Linux | Absolute writable cache base in `QStandardPaths` | `<home>/.cache` |
| `XDG_CONFIG_DIRS` | Linux | Colon-separated shared config roots for `QStandardPaths`, which skips nonabsolute entries. System-scoped `QSettings` uses only the first entry if absolute. | `/etc/xdg` |
| `XDG_CONFIG_HOME` | Linux, macOS | On Linux, absolute user config base for `QStandardPaths` and `QSettings`. On macOS, legacy JSON lookup for scoped native settings. | Linux uses `<home>/.config`. macOS checks for legacy JSON in the scoped Library/Preferences directory. |
| `XDG_DATA_DIRS` | Linux | Colon-separated shared data roots in `QStandardPaths`, also used for shared application and font directories. Nonabsolute entries are skipped. | `/usr/local/share:/usr/share` |
| `XDG_DATA_HOME` | Linux | Absolute writable data base in `QStandardPaths`, including user font and application directories | `<home>/.local/share` |
| `XDG_RUNTIME_DIR` | Linux | Absolute writable runtime directory in `QStandardPaths` | Python's `tempfile.gettempdir()` |

Linux user folders can be overridden in `user-dirs.dirs` under `XDG_CONFIG_HOME`. KestrelUI reads the `XDG_DESKTOP_DIR`, `XDG_DOCUMENTS_DIR`, `XDG_DOWNLOAD_DIR`, `XDG_MUSIC_DIR`, `XDG_PICTURES_DIR` and `XDG_VIDEOS_DIR` file entries and expands `$HOME` in their values. Defaults are Desktop, Documents, Downloads, Music, Pictures and Videos under the home directory.

At SDL startup, KestrelUI sets these hints at override priority. The Windows DPI hints apply to Windows video. The other hints apply where SDL supports them.

| SDL environment hint | KestrelUI startup value |
| --- | --- |
| `SDL_WINDOWS_DPI_AWARENESS` | `permonitorv2` |
| `SDL_WINDOWS_DPI_SCALING` | `1` |
| `SDL_MOUSE_FOCUS_CLICKTHROUGH` | `1` |
| `SDL_IME_SUPPORT_EXTENDED_TEXT` | `1` |
| `SDL_IME_SHOW_UI` | `1` |
| `SDL_RENDER_VSYNC` | `0` |
