"""Unit tests for font-metric normalization (no display / weston needed).

The factor measurement that depends on which fonts are installed runs in a
subprocess, so it cannot poison the parent process's font map.
"""

import json
import logging
import os
import subprocess
import sys

import pytest

from ks_includes import font_metrics

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_PROBE = """
import json, sys
import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import PangoCairo
from ks_includes import font_metrics
fm = PangoCairo.font_map_get_default()
names = {f.get_name() for f in fm.list_families()}
out = {"present": {f: f in names for f in sys.argv[1:]}}
for f in sys.argv[1:]:
    out[f] = list(font_metrics.measure_font_factors(f))
print(json.dumps(out))
"""


def _probe(families):
    """Measure factors in a fresh interpreter; returns the probe's dict."""
    env = dict(os.environ)
    env["PYTHONPATH"] = REPO
    proc = subprocess.run(
        [sys.executable, "-c", _PROBE, *families],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert proc.returncode == 0, f"probe failed:\n{proc.stderr}"
    return json.loads(proc.stdout.strip().splitlines()[-1])


# --- family resolution (pure, no fonts involved) -------------------------


def test_resolve_font_family_base_default():
    """No shipped theme declares a family anymore; base.css's Noto Sans wins."""
    for theme in ("material-dark", "material-darker", "no-such-theme"):
        assert font_metrics.resolve_font_family(theme) == "Noto Sans"


# --- baseline measurement (subprocess) ------------------------------------


def test_baseline_matches_noto():
    """The hardcoded baseline must match a fresh Noto Sans measurement.  If
    this fails, re-record BASELINE in font_metrics.py."""
    result = _probe(["Noto Sans"])
    if not result["present"]["Noto Sans"]:
        pytest.skip("Noto Sans not installed; cannot check baseline drift")
    wf, hf = result["Noto Sans"]
    assert 0.98 <= wf <= 1.02 and 0.98 <= hf <= 1.02, (
        f"baseline drifted from Noto Sans measurement (wf={wf}, hf={hf}); "
        "re-record BASELINE in font_metrics.py"
    )


# --- clamp policy ----------------------------------------------------------


def test_shrink_limit_clamp(monkeypatch, caplog):
    """A pathological font is clamped at the shrink limit and logged loudly."""
    monkeypatch.setattr(font_metrics, "measure_font_factors", lambda family: (3.0, 0.5))
    with caplog.at_level(logging.WARNING):
        factors = font_metrics.factors_for("Pathological")
    limit = 1.0 / font_metrics._SHRINK_LIMIT
    assert factors == (limit, 0.5)
    assert "Pathological" in caplog.text
