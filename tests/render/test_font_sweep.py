"""Font sweep -- panels must fit when a different font is forced.

Proves the font-metric normalization end-to-end: every panel must fit at
every resolution with each forced font.  The default run sweeps the fonts at
the medium tier, which takes seconds.  ``--deep-font-sweep`` runs every tier
too, for one-off confirmations.  It is what catches tier-specific slack.

The sweep fonts are the host's installed families listed in SWEEP_FONTS.
The module skips when none is installed.
"""

import pytest
from preview_panel import FONT_SIZES, RESOLUTIONS, build_and_measure

from render.test_fit_matrix import TESTED_PANELS

pytestmark = pytest.mark.render

SWEEP_FONTS = ["DejaVu Sans", "Cantarell"]


def _installed_families():
    import gi

    gi.require_version("PangoCairo", "1.0")
    from gi.repository import PangoCairo

    return {f.get_name() for f in PangoCairo.font_map_get_default().list_families()}


_INSTALLED = _installed_families()
FORCED_FONTS = [f for f in SWEEP_FONTS if f in _INSTALLED]

if not FORCED_FONTS:
    pytest.skip(
        "no sweep font installed (expected DejaVu Sans or Cantarell)",
        allow_module_level=True,
    )


def pytest_generate_tests(metafunc):
    """Sweep tiers depend on ``--deep-font-sweep``."""
    if "font_family" not in metafunc.fixturenames:
        return
    metafunc.parametrize("font_family", FORCED_FONTS)
    deep = metafunc.config.getoption("--deep-font-sweep")
    metafunc.parametrize("font_size", FONT_SIZES if deep else ["medium"])


@pytest.mark.parametrize("width,height", RESOLUTIONS)
@pytest.mark.parametrize("panel", TESTED_PANELS)
def test_panels_fit_forced_font(weston, panel, width, height, font_size, font_family):
    """Each panel fits its resolution with a forced font."""
    result = build_and_measure(panel, width, height, font_size, font_family=font_family)
    assert result["fits"], (
        f"{panel} does not fit {width}x{height} @ {font_size} with {font_family}: "
        f"min {result['min_w']}x{result['min_h']} violations={result['violations']}"
    )


@pytest.mark.skipif("DejaVu Sans" not in _INSTALLED, reason="DejaVu Sans not installed")
def test_wide_font_shrink_engages(weston):
    """The normalization must actually fire for a wide font (not vacuous).
    wf must exceed 1 and the job-status row must still fit at 800x480."""
    result = build_and_measure("job_status", 800, 480, "medium", font_family="DejaVu Sans")
    assert result["font_width_factor"] > 1.05, (
        f"expected DejaVu Sans to normalize as wide, got wf={result['font_width_factor']}"
    )
    assert result["fits"], (
        f"job_status does not fit 800x480 @ medium with DejaVu Sans: "
        f"min {result['min_w']}x{result['min_h']}"
    )
