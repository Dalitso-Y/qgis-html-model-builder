# Contributing

HTML Model Builder exports QGIS terrain and vector layers to one offline HTML file. Changes should preserve that single-file output and keep the QGIS workflow clear.

## Before making a change

Check existing issues and pull requests for related work. For a substantial feature or a change to the export format, open an issue describing the intended behavior before starting implementation.

Bug reports should include:

- The plugin version, QGIS version, operating system and browser version where relevant.
- Steps to reproduce, the expected result and the actual result.
- Terrain type, CRS, band or elevation field, export extent mode and NoData settings.
- A small synthetic dataset or a description that allows the problem to be reproduced without private project data.
- The relevant error message or a redacted processing log.

Use the reporting guidance in [SECURITY.md](SECURITY.md) for a potential vulnerability.

## Development environment

The plugin metadata declares QGIS 4.0 through 4.99 and uses Qt6 through `qgis.PyQt`. Native validation has been performed with QGIS 4.2.3; the full declared version range has not been tested.

Use the Python environment supplied with a compatible QGIS installation. Runtime imports include QGIS, NumPy and the Qt bindings provided by QGIS. Contour interpolation uses SciPy when it is available and otherwise falls back to approximate inverse-distance weighting. Native tests also use GDAL's Python bindings. Installing Python packages into an unrelated system interpreter does not configure the QGIS runtime.

Node.js is needed only for the JavaScript syntax and viewer-control tests. Those tests use Node's built-in modules and do not require an npm install.

See [docs/TESTING.md](docs/TESTING.md) for reproducible commands and the limits of each test.

## Making changes

- Keep QGIS reads and Qt widget operations consistent with the current GUI-thread workflow. Do not introduce background access to live project layers without a safe ownership design.
- Use explicit UTF-8 when reading or writing text. Keep interface control labels free of the encoding errors covered by the regression tests.
- Preserve clear validation errors and atomic HTML replacement. Invalid input should not overwrite a previous successful export.
- Embed the exported scene, styles and JavaScript in the HTML. Do not add a required CDN, server, external font or companion file.
- Keep the distinction between a boundary's rectangular extent and a polygon mask explicit.
- Keep DEM NoData replacement opt-in and record its effect in the exported provenance.
- Treat layer attributes and profile content as input data. Preserve safe JSON embedding and DOM text handling.
- Preserve the bundled Plotly license and notices. Avoid editing the minified vendor runtime for ordinary viewer changes.

Keep changes focused. Add a regression check when a behavior change needs protection, and update user documentation when the workflow or limitations change.

Project code and documentation use [GPL-3.0-or-later](LICENSE) (GNU GPL version 3 or any later version). Read the [licensing scope](docs/LICENSING.md) and [third-party notices](THIRD_PARTY_NOTICES.md) before adding or replacing bundled code. Contribute only material you have permission to share; software licensing does not provide rights to someone else's GIS data.

## Pull requests

Describe the problem, the resulting behavior and the relevant validation. Include QGIS and browser versions for manual checks. For interface changes, attach a screenshot made with synthetic data and explain any remaining visual checks.

Run the checks appropriate to the change in [docs/TESTING.md](docs/TESTING.md). A passing mock or DOM test is not evidence of successful rendering in QGIS or WebGL. State any checks you could not run.

Do not include private project data, generated client exports, credentials, machine-specific paths or temporary build files. Follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) in repository discussions.
