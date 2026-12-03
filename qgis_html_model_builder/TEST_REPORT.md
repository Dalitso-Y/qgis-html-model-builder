# HTML Model Builder 0.3.1 validation

Validated with the installed QGIS 4.2.3 / Qt6 runtime on Windows.

Passed:
- Native DEM/vector export into one HTML, inert JSON and embedded asset checks.
- Project-based output filenames, including unsaved, Unicode and invalid filename cases.
- Reset on Close, window X and Escape; closure ignored while export is active.
- Reopen after project filename changes; raising an open dialog preserves active edits.
- Boundary selector state, transformed polygon/raster extents and terrain intersection.
- Missing, invalid, empty and non-overlapping boundary errors.
- Strict NoData rejection and explicitly enabled replacement, including 0, negative,
  entirely missing rasters and rejection of nonfinite values.
- Replacement count/value in the embedded terrain provenance.
- Profile persistence of boundary selection and an explicit zero replacement.
- Colour swatches without hexadecimal text and plain-text DEM/browse controls.
- Existing HTML remains intact on failed export.
- Python/static checks, JavaScript syntax and DOM/Plotly smoke test for initialization,
  compass rotation, removed camera controls, search, height, terrain and PNG controls.
- Native Qt offscreen screenshot inspected after loading system fonts.

Commands: tests/test_native.py, tests/test_dialog_regressions.py,
tests/test_boundary_nodata.py, tests/test_export_stub.py, tests/test_structure.py,
node --check web/js/app.js, node tests/test_viewer.cjs.

GDAL emits a statistics warning for the intentionally all-NoData test fixture.
All assertions pass. Browser/WebGL visual rendering has not been verified.
Boundary selection exports a rectangular layer extent; it does not mask terrain
to a polygon outline.
