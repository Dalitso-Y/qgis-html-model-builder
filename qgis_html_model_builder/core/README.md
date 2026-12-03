# HTML Model Builder 0.3.1

Install the ZIP through QGIS > Plugins > Manage and Install Plugins > Install from ZIP.
Designed for QGIS 4 / Qt6; validated with the installed QGIS 4.2.3 runtime.

## Workflow
1. Load your terrain and optional vector layers in QGIS.
2. Choose the terrain, DEM band or numeric contour field, and export area.
   To use another layer, select Boundary layer extent and choose a polygon or raster.
   Its rectangular extent is transformed to the terrain CRS and limited to terrain coverage.
   This selects bounds; it does not apply a polygon-shaped mask.
   Optionally enable a fixed DEM NoData replacement elevation. Zero and negative values
   are accepted; replacement is off by default and never changes the source raster.
   Use a projected terrain CRS in metres, with elevations in metres.
   Use 1× height for natural relief. Mesh samples control detail and file size.
3. Select vector overlays, display names, colours and line/point symbols.
   Raster overlays are not supported. Polygons are shown as draped outlines.
4. Set the heading and optional manual or calculated metrics.
   Calculated metrics use the complete source layer, including its active provider filter;
   they are not restricted to the exported extent.
5. In Export, choose a .html filename and click Build offline HTML.
   The initial name is the saved QGIS project name with .html, beside the project file.
   Unsaved projects use the title, or Untitled_Project.html, in the home folder.
   Existing files require replacement confirmation.
6. Open that HTML directly in a WebGL-capable browser. Share only that file.

The numbered scrollable dialog follows the Raster Point Sampling Tool layout.
Save/load profiles retain the output filename and settings; layer references use
project IDs, so profiles work best with the same saved QGIS project.
Closing the dialog (Close, window X or Escape) clears its log and restores all
selection defaults. Save a profile before closing if you want to reuse settings.

## Offline output
CSS, the bundled Plotly runtime and scene JSON are embedded in the HTML.
No server, CDN, network access, fonts, companion folders or Python is needed
to open the exported model. The browser still needs WebGL.
Plotly's license notice remains in the embedded runtime and is included in the plugin.

The supplied Bumuntu estate HTML informs the forest-and-cream palette, heading,
sidebar controls and height control. Estate-specific facilities,
images, PDF documents and source data are not copied into unrelated exports.
Features can be clicked or searched; layers and terrain can be toggled.
Drag to orbit, scroll to zoom and shift-drag to pan. PNG capture is provided.
Camera preset buttons have been removed.
Mobile layouts retain access to layers and feature information below the viewer.

## Limits
DEM NoData is rejected unless a replacement elevation is explicitly enabled.
The exported provenance records how many sampled mesh cells were replaced and the value.
Replacement counts refer to exported samples, not the number of source raster pixels.
This fill option applies to raster terrain, not contour interpolation.
Contour interpolation may use SciPy if available or the documented approximate
IDW fallback. Review the method in the exported provenance.
The 15,000-feature limit produces an error rather than silently truncating a layer.
Vector geometry is draped on terrain; this is not building extrusion or texture mapping.
Geometry at the extent edges retains the original sampled-vertex inclusion behavior;
clip vectors to the chosen area in QGIS for reliable boundary-crossing geometry.
Export runs on the GUI thread to safely read live QGIS layers, so QGIS can be busy
during large exports. No cancellation or background-processing claim is made.

## Validation
Real QGIS 4.2.3: DEM/vector export, transformed boundary extents, NoData replacement,
project filenames, profile persistence, colour swatches, dialog closure/reset,
embedded/inert JSON and atomic failure protection.
Mock integration, static contracts, JavaScript syntax and a DOM/Plotly control
smoke test also pass. Browser/WebGL visual rendering remains unverified.

## License

Copyright (c) 2026 Dalitso Yambani.

Project code is free software: you may redistribute and modify it under the
GNU General Public License, version 3 or any later version
([GPL-3.0-or-later](LICENSE)). The full license text is also supplied as
[LICENSE.txt](LICENSE.txt) for compatibility with earlier packages.
The bundled Plotly.js runtime retains its own
[MIT notice](web/js/PLOTLY_LICENSE.txt). Software licensing does not grant
rights to datasets or images supplied by plugin users.
