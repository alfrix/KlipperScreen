"""Font-metric normalization.

Custom themes can request any font family.  A family that is not installed
falls back to the system default, and fonts differ in glyph dimensions, so
the declared font says nothing about what renders and fixed-resolution
layouts can overflow.

Measure the effective font with Pango and derive width/height factors
against a hardcoded baseline.  ``update_layout`` divides the computed font
size by the larger factor, normalizing any font into the design space the
layout constants were tuned for.
"""

import functools
import logging
import pathlib
import re

import gi

gi.require_version("Pango", "1.0")
from gi.repository import Pango

_KSDIR = pathlib.Path(__file__).parent.parent.resolve()

# The content that drives layout width/height: the heater row's worst case
# and representative body text.
REFERENCE_STRINGS = {
    "temp": "200/205° \u200760%",
    "text": "Print Completed Successfully",
}

# Noto Sans Regular 132055, measured at 100px: (width, height) per string.
# Hardcoded on purpose: live "Noto Sans" would measure the fallback on
# systems that lack it.  Re-record on font-version drift, guarded by
# tests/test_font_metrics.py.
BASELINE = {
    "temp": (937, 183),
    "text": (1806, 183),
}

# Fonts needing more than this correction are a config problem: clamp and warn.
_SHRINK_LIMIT = 0.75

# Reference strings are a proxy for worst-case content.  Measured rows can
# exceed the predicted width by ~1%, and the largest tiers have no slack.
# Normalized fonts render at 1/SAFETY_MARGIN of the baseline's dimensions.
SAFETY_MARGIN = 1.02

# Factors are size-independent, so measure once at a fixed size.
_MEASURE_PX = 100.0


def resolve_font_family(theme_name):
    """The font family in effect.  Checks theme CSS, then base.css, then the
    GTK default.  First ``font-family`` declaration only."""
    for css_path in (
        _KSDIR / "styles" / str(theme_name) / "style.css",
        _KSDIR / "styles" / "base.css",
    ):
        try:
            css = css_path.read_text()
        except OSError:
            continue
        match = re.search(r"font-family\s*:\s*([^;]+)", css)
        if match:
            family = match.group(1).strip().split(",")[0].strip().strip("\"'")
            if family:
                return family
    try:
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        name = Gtk.Settings.get_default().get_property("gtk-font-name") or ""
    except Exception:  # pragma: no cover - no GTK settings available
        name = ""
    # "Cantarell 11" -> "Cantarell".  The size is irrelevant, factors are
    # size-independent.
    return re.sub(r"\s+[\d.]+$", "", name.strip())


@functools.lru_cache(maxsize=None)
def measure_font_factors(family):
    """(width_factor, height_factor) of ``family`` vs the baseline, each the
    max over the reference strings."""
    import cairo

    gi.require_version("PangoCairo", "1.0")
    from gi.repository import PangoCairo

    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 8, 8)
    context = PangoCairo.create_context(cairo.Context(surface))
    width_factor = 0.0
    height_factor = 0.0
    for key, text in REFERENCE_STRINGS.items():
        layout = Pango.Layout.new(context)
        size = f"{family} {_MEASURE_PX}" if family else str(_MEASURE_PX)
        description = Pango.FontDescription(size)
        layout.set_font_description(description)
        layout.set_text(text, -1)
        width, height = layout.get_pixel_size()
        width_factor = max(width_factor, width / BASELINE[key][0])
        height_factor = max(height_factor, height / BASELINE[key][1])
    return width_factor, height_factor


def factors_for(family):
    """Clamped (width, height) factors, warning when the shrink limit binds."""
    width_factor, height_factor = measure_font_factors(family)
    limit = 1.0 / _SHRINK_LIMIT
    clamped = (min(width_factor, limit), min(height_factor, limit))
    if clamped != (width_factor, height_factor):
        logging.warning(
            "Font %r exceeds the %.2fx normalization limit (wf=%.2f hf=%.2f); "
            "correcting by no more than %.0f%%.  Check the theme's font-family.",
            family,
            limit,
            width_factor,
            height_factor,
            _SHRINK_LIMIT * 100,
        )
    return clamped
