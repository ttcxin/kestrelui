"""Licence declarations shared by the bundle guard and the release audit."""

import re


GCC = "GPL-3.0-or-later WITH GCC-exception-3.1"
FREETYPE = "FTL OR GPL-2.0-or-later"
# Match license names without depending on how the notice writes the version.
GPL_NAME = (r"\b(?:(?:GNU[\s-]+)?(?:(?:Lesser|Library|Affero)[\s-]+)?"
            r"General[\s-]+Public[\s-]+Licen[cs]e\b"
            r"|(?:GPL|LGPL|AGPL)(?=\b|v(?:ersion)?\.?\s*\d|\d))")
GPL_REFERENCE = re.compile(
    rf"(?<=[\s(;,])(?:"
    rf"(?:compatib(?:le|ility)\s+with|see|mentions?|with\s+(?:a\s+)?reference to)\s+(?:the\s+)?{GPL_NAME}"
    rf"|{GPL_NAME}(?:[-\s]*(?:v(?:ersion)?\.?\s*)?\d+(?:\.\d+)*(?:-only|-or-later|\+)?)?"
    r"[-\s]+compatib(?:le|ility)\b)",
    re.IGNORECASE,
)
DISALLOWED_LICENSE = re.compile(rf"{GPL_NAME}|\bWITH\b", re.IGNORECASE)
GLIBC = ("libc6", "LGPL-2.1-or-later")
SYSTEM = {
    "libc.so.6": GLIBC,
    "libm.so.6": GLIBC,
    "libdl.so.2": GLIBC,
    "libpthread.so.0": GLIBC,
    "librt.so.1": GLIBC,
    "ld-linux-x86-64.so.2": GLIBC,
    "libstdc++.so.6": ("libstdc++6", GCC),
    "libgcc_s.so.1": ("libgcc-s1", GCC),
    "libexpat.so.1": ("libexpat1", "MIT"),
    "libz.so.1": ("zlib1g", "Zlib"),
    "libEGL.so.1": ("libegl1", "MIT"),
    "libGL.so.1": ("libgl1", "MIT"),
    "libasound.so.2": ("libasound2t64", "LGPL-2.1-or-later"),
    "libpulse.so.0": ("libpulse0", "LGPL-2.1-or-later"),
    "libsystemd.so.0": ("libsystemd", "LGPL-2.1-or-later"),
    "libsndfile.so.1": ("libsndfile", "LGPL-2.1-or-later"),
    "libmpg123.so.0": ("mpg123", "LGPL-2.1-only"),
    "libmp3lame.so.0": ("LAME", "LGPL-2.0-or-later"),
    "libmvec.so.1": GLIBC,
    "libsamplerate.so.0": ("libsamplerate0", "BSD-2-Clause"),
    "libXau.so.6": ("libXau", "MIT/X11"),
    "libXdmcp.so.6": ("libXdmcp", "MIT/X11"),
    "libX11.so.6": ("libx11-6", "MIT/X11 and other permissive notices"),
    "libXext.so.6": ("libxext6", "MIT/X11"),
    "libXcursor.so.1": ("libxcursor1", "MIT/X11"),
    "libXi.so.6": ("libxi6", "MIT/X11"),
    "libXfixes.so.3": ("libxfixes3", "MIT/X11"),
    "libXrandr.so.2": ("libxrandr2", "MIT/X11"),
    "libXss.so.1": ("libxss1", "MIT/X11"),
    "libdrm.so.2": ("libdrm2", "MIT"),
    "libgbm.so.1": ("libgbm1", "MIT (Mesa GBM)"),
    "libwayland-client.so.0": ("libwayland-client0", "MIT"),
    "libwayland-cursor.so.0": ("libwayland-cursor0", "MIT"),
    "libwayland-egl.so.1": ("libwayland-egl1", "MIT"),
    "libxkbcommon.so.0": ("libxkbcommon0", "MIT/X11"),
    "libdecor-0.so.0": ("libdecor-0-0", "MIT"),
}
def shipped_license(component, license_id, *, gcc_runtime=False):
    """Apply the release licence policy to a shipped component."""
    if gcc_runtime and license_id.strip() == GCC:
        return "Accepted (GCC runtime exception)"
    if license_id == FREETYPE and (component == "FreeType" or component.startswith("libfreetype-")):
        return "Dual (FTL used)"
    # Only skip explicit references after a declared license. The rest of the
    # field can still contain a GPL-family declaration or an SPDX exception.
    license_id = license_id.strip()
    proprietary = re.fullmatch(
        r"(?:LicenseRef-)?(?:Proprietary|Commercial|Unlicensed)(?: License)?", license_id, re.I
    )
    if (proprietary or DISALLOWED_LICENSE.match(license_id)
            or DISALLOWED_LICENSE.search(GPL_REFERENCE.sub("", license_id))):
        raise RuntimeError(f"Disallowed license for shipped component {component}: {license_id}")
    return "No"
