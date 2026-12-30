# Parametric execution on the CPU

There are three optional operations for writing new programs, plus two ways to run existing programs faster. Use them for **new** designs whose construction matches. Keep the original program and compare before adopting a different construction. A lofted spiral with a rounded lip, for example, needs its own profile and fillet. A vessel with a flat lip is a different design.

## Round-wire coil

```python
PARAMS = {
    "height": {"kind":"length", "value":180, "min":120, "max":240, "step":10, "label":"Height"}
}

def build(p):
    return maker_coil(height=p["height"], radius=36, wire_radius=3, turns=16)
```

The wire centre follows a right-handed helix about Z from (radius, 0, wire_radius). The rise is the nominal height less two wire radii. The wire section is normal to the path, so the measured height can be slightly smaller than the nominal height. Both ends have flat caps normal to the tangent. The coil has no ground ends or load rating.

Use at least one whole turn, a wire radius of at least 0.1 mm and a centre radius at least twice that. The builder conservatively checks the closest approach of adjacent turns, including 0.12 mm of margin. Keep height and outer radius within 10,000 mm. Reducing the turn count can fix a pitch or mesh-budget failure.

## Fluted vessel

```python
PARAMS = {
    "height": {"kind":"length", "value":150, "min":130, "max":220, "step":10, "label":"Height"},
    "twist": {"kind":"angle", "value":95, "min":35, "max":110, "step":5, "label":"Twist"},
    "flutes": {"kind":"count", "value":10, "min":6, "max":14, "step":1, "label":"Flutes"},
    "depth": {"kind":"length", "value":3, "min":2, "max":5, "step":0.5, "label":"Rib depth"}
}

def build(p):
    return maker_vessel(height=p["height"], base_diameter=84, body_diameter=106,
                        rim_diameter=64, flutes=p["flutes"], depth=p["depth"],
                        twist=p["twist"], wall=2.8, base=3)
```

The crest radius follows a quadratic through half the specified diameters at the foot, halfway up and at the mouth. Its widest point can lie between those stations. Each flute varies sinusoidally from crest to trough, a radial change of depth. Twist is the total rotation in degrees. The cavity has a constant **radial** inset, so the shortest distance across a steep wall may be smaller. The base and lip are flat.

Use height and diameters from 10 to 500 mm, at most 360 degrees of twist in either direction, 2 to 32 whole flutes, nonnegative depth and at least 0.5 mm each for the wall, base and remaining cavity height. The minimum inner radius must be at least 5 mm. These limits alone do not certify a combination. A highly detailed shape can exceed the file or spline budget.

## Translated components

```python
from build123d import *

PARAMS = {
    "gap": {"kind":"length", "value":20, "min":12, "max":30, "step":1, "label":"Offset"}
}

def build(p):
    peg = Pos(0, 0, 3) * Cylinder(3, 6)
    return maker_copies(peg, {"Left": (-p["gap"], 0, 0), "Right": (p["gap"], 0, 0)})
```

Give each copy a unique name and a finite translation from the prototype in millimetres. The result is a dictionary of whole parts. Wrap a value in the usual shape and motion dictionary for a movable component. Build the prototype completely before placing it. Use ordinary build123d when individual copies need cuts or rotations. Only consecutive placements from one call share the kernel triangulation in that job. Keep the part order stable. The operation adds no limit to the number of parts. File size, compute, memory, collision and final geometry checks still apply.

## Rounded hollow lofts

Open **View code** on a version that constructs a hollow shape with two periodic spline lofts, a subtraction and a fillet on the two top edges. Select **Try a faster mesh for rounded lofts**, then **Draw it**. This adds a comment on the first line of the new version. The original remains available. Clear the option and draw again to return to ordinary construction. A failed attempt leaves the earlier version available.

The suggestion in the editor is approximate. Inside the drawing worker, the program must match the supported operations. It must supply two equal sequences of 18–64 evenly spaced horizontal sections, with 48–192 points per section ordered radially from the positive X axis. The inner loft begins at the floor and extends through the top. Both top edges must be selected for a 0.1–1 mm round. Invalid sections, insufficient material, excessive resolution or other operations can prevent a direct draw. Remove the comment and use the full kernel if that happens.

The worker evaluates the original sections and interpolates a closed mesh. Previews, STL and 3MF use triangles. For STEP, the worker fits four smooth spline surfaces to the same full-precision samples, one for each wall and one for each rounded edge. Open CASCADE joins them to the flat faces and checks the solid. Open Maker then reads the STEP file back in a separate box. The two representations can differ between samples, especially near a tight round. Compare the actual exports before relying on a fit.

The ordinary construction still applies to versions without the comment and to Size edits above 200%. For a rounded loft that Open Maker can draw again, the new STEP file is kept separately as `rounded.step`. An earlier cached `part.step` stays intact. Export again to get the matching surface.

### Endpoint accuracy

A rapidly twisting flute can cause a high-order endpoint tangent to overshoot between the last two sections. The opt-in mesher compares this estimate with the cubic through the four nearest sections. It limits the difference in the endpoint term to 0.2 mm by blending the slope across the whole ring. The drawing includes a note when this happens. That limit applies to one interpolation term. It cannot guarantee a surface tolerance or minimum wall thickness.

### Measuring STEP solids

A STEP file may contain both solids and separate sheets. A reference picture and its dimensions retain both. The solid check measures the solids separately and reports when sheets were set aside. Files made entirely of surfaces remain readable. The reader checks for triangles that collapse at display precision and uses the existing middle point of a straight edge to split its neighbour when the pairing is unambiguous. It does not fill openings.

To repeat the geometry check, download the [June 2024 NIST PMI STEP archive](https://www.nist.gov/system/files/documents/noindex/2024/06/19/NIST-PMI-STEP-Files.zip) and run `python -m tools.nist_benchmark NIST-PMI-STEP-Files.zip`. Keep the file intact so its checksum matches. The local benchmark checks each solid mesh for positive volume and paired edges. It does not certify the original STEP topology, annotations or manufacturing tolerances. The [NIST test project](https://www.nist.gov/ctl/smart-connected-systems-division/smart-connected-manufacturing-systems-group/mbe-pmi-0) supplies the reference files.

## Assemblies with simple parts

An assembly made from translated boxes, cylinders and spheres can omit the full Python drawing library. The worker uses the same Open CASCADE primitives, mesh tolerances and checks. Only simple programs with named parts and supported alignments qualify, including one union or cut between two boxes. Rotations, shape queries, custom methods, Size edits and complex operations use the full library. There is no new part-count limit.

For eligible assemblies, the first meshing pass groups up to sixteen independent primitives at a time. This bounds simultaneous work. Larger assemblies continue in successive groups. Each copy has its own topology. The writer keeps the original part order and checks the finer resolutions separately for curved parts. This can increase peak worker memory on a tray of many spheres.

If a fresh kernel worker has already finished loading, an eligible assembly can use it once on release. An unused worker contains no prior design. The lighter assembly worker can start immediately when there is no ready kernel. The program never inherits geometry from a prior job.

During a direct preview the one spare worker slot can prepare the required imports. It receives no code, sizes or geometry until a fresh final is requested. A general draw or STEP requires a full kernel worker and discards a direct spare. Existing idle expiry and shutdown rules still apply.

## How dispatch works

1. The existing source and slider checks run first. The parent reads the syntax tree only to decide which libraries to preload. A program consisting of a literal PARAMS declaration and a single direct return of a coil or vessel can skip importing the CAD kernel for its mesh. Imports, extra statements and other designs retain normal loading. No original program is translated automatically.
2. The same locked worker evaluates the program. A named recipe checks finite dimensions, counts and shape constraints before allocation. It samples a parametric surface with a chord error budget, closes it and writes a binary STL. Eligible uniform Size edits refine the sampling for enlargements, then scale the coordinates once. The parent still cleans and validates the result. Rough draws are for display only.
3. Each new final draw has a fresh worker. A preview worker may stay with the same code and edits. A direct mesh draw by itself leaves the preloaded full kernel available. A successful interactive release can then change which imports are prepared for the next slider edit. No recipe output, Python namespace or kernel geometry is shared across users.
4. STEP uses a full solid and the existing independent reader check. A coil uses the standard helix sweep. A vessel uses smooth spline surfaces fitted to its analytical equations with shared closure edges. It is an approximation. Check the reimported solid separately from its coarser display triangulation. Assemblies and general Size edits can require the full kernel.
5. The stored program is still Python. These helper names require a compatible Open Maker build. Older installations can lack them. Keep a conventional version or export the shape before downgrading.

## From a slider to the viewer

A detailed design asks for a rough drawing after a pause. The same wait applies when two drawings show an identical stationary sequence of parts and the page can estimate a lower count by showing just the requested prefix. This only affects previews. A different placement, a joint or a count beyond the known sequence retains the earlier behavior. A single frame can account for at most 100 ms of the 400 ms pause. Releasing the slider cancels this wait. A lightweight estimate can stay on screen while a size change is pending. A finished result or rollback restores the normal view. The estimate is never the file to save or export.

After a successful interactive release of a direct mesh recipe, the next worker can start imports in the existing spare slot. It receives no program or geometry. It replaces an unused general worker if needed. Each fresh drawing still consumes one worker, and going back to a general drawing or STEP may have to load the full kernel again. The spare expires when idle and closes with the engine.

On a dense single solid the parent can number identical corners in the normalized STL, check every face for area and run the usual directed edge check on the welded corner numbers. Only the topology check uses welded positions. Triangle coordinates and order come from the original normalized records. A failed check or a full temporary lookup returns to the established cleanup and validation path. Assemblies still validate each piece separately. No identifiers or geometry from a prior request are reused.

For a moving mesh the page can ask for `application/vnd.open-maker.mesh-v1`. On compatible hosts the successful response begins with four little-endian unsigned 32-bit integers giving the JSON byte length, coordinate count, index count and coordinate width. The UTF-8 response metadata retains dimensions and part information. After zero padding to an eight-byte boundary come the coordinates and unsigned 32-bit indices. Positions use four bytes only if every coordinate round-trips exactly, otherwise eight. Errors, superseded requests, older clients and other API calls keep their JSON response. A page that receives JSON still reads it normally.

## Count previews and multipart validation

When two drawings establish a stationary row of independent parts, a smaller estimate can use a prefix of the original position, normal and adjacency buffers. Prefix estimates live only in the viewer. A shared snapshot lasts for one live edit. The displayed bounds and edge ranges are derived from the retained parts. A new request, response or release invalidates the estimate.

During a drag, a plain static row can draw its triangles together, using a separate colour attribute to preserve individual shades. The temporary colour array is limited to 360 kB. A larger row uses ordinary rendering. The existing meshes handle moving, cut, selected, hidden and differently painted parts. The grouped preview stays in place until the exact result arrives. Clicks during that wait use the original triangle ranges to select the part. The settled drawing restores individual meshes. Sustained contention during a drag can further lower the drawing resolution. The settled view uses full detail.

The parent reads the normalized assembly once, verifies the complete list of triangle counts and checks each piece separately. It removes the same collapsed faces as before. For eligible pieces, reuse the closure index only if expanding it exactly reproduces every point. A near-coincident seam takes the full validation path. The final viewer measurement uses the indexed coordinates of the actual parts after confirming the ordering against the complete drawing. These optimizations do not change the worker program, STEP generation or saved design format.

## Acceptance and rollback

Run the recipe, execution and instance tests with CAD enabled, then the complete Python suite. Use the existing design benchmark and range sweep on the same saved settings. Record cold and preloaded time, peak sampled worker memory, triangle count, geometry deviations, control extremes, interference, reimport and release-to-display separately. A cached repeat is not a fresh build. Test remote transfer and at least one resource-constrained host before setting a service target.

Retain the previous snapshot and saved designs. To back out, stop offering the helpers for new designs first. Keep a compatible reader and worker for programs already using them. Removing support before migrating those programs would break edits and STEP regeneration.
