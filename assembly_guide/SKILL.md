---
name: assembly-guide
description: >-
  Authors, lints, renders, and audits step-by-step hardware, CAD, and
  electronics assembly/teardown guides with color-matched visual callouts,
  interactive HTML, and print PDFs. Use when creating assembly guides, build
  instructions, or repair manuals.
---

# Step-by-Step Assembly Guides (`assembly-guide`)

Produces assembly, maintenance, replacement, and teardown guides for whatever
context the user supplies. Every build ships two deliverables from one source:
an **interactive HTML guide** for on-screen use and a **print PDF** for the
bench.

## Bundled Toolkit & References

<!-- mdformat off(prevent table wrapping) -->

| Resource | Purpose |
| :--- | :--- |
| [references/instructional_grammar.md](references/instructional_grammar.md) | Unified step layout, procedure types, contrast-first colors, neutral visuals, marker shapes, camera zoom & projection, callout icons, pacing, and builder register |
| [references/schema_and_visual_authoring.md](references/schema_and_visual_authoring.md) | `guide.json` schema, `0-100` camera-projected marker coordinates, visual sources, and Markdown rules |
| `scripts/render_guide.py` | Zero-dependency CLI: `lint`, `build` (HTML, PDF, Markdown), `audit`, `recolor`, `init-sample` |

<!-- mdformat on -->

## 1. Seven Communication Laws

Read [references/instructional_grammar.md](references/instructional_grammar.md)
before drafting the first guide in a session. Every guide obeys seven laws:

1.  **Dual redundancy**: A builder can complete each step from the 1-3 visuals
    alone *or* from the bullets alone.
2.  **Color-matched 1-to-1 spatial binding (`G-COMPOUND-ACTION`,
    `G-FASTENER-COUNT-SYNC`, `G-COLOR-SYNC`)**: Each spatial bullet gets a color
    in contrast-first order (`red` → `blue` → `green` → `orange` → `magenta` →
    `cyan` → `yellow`; `black` for non-spatial bullets) and maps **1-to-1** to a
    matching marker (`circle`, `rect`, `arrow`, `path`, `arc`, or `loupe`).
    Never chain two physical actions on different parts into one colored bullet
    (`G-COMPOUND-ACTION`, e.g., placing 4x hex spacers *and* pressing a HAT onto
    a GPIO header, or sliding a servo to tension a belt *and* checking 4
    mounting holes)—split them into separate colored bullets. Every bullet
    naming `N >= 2` discrete screws, spacers, standoffs, or inserts must set
    `"fastener_count": N` and bind to `N` matching `circle` markers
    (`G-FASTENER-COUNT-SYNC`). Leave zero unreferenced orphan markers
    (`G-COLOR-SYNC`). At most **3 marker colors per step**, so look-alike hues
    (red/orange/magenta, blue/cyan) never share a step.
3.  **Small steps, grouped under headings (`G-SUBSTEP-LOAD`,
    `G-VISUAL-GROUPS`)**: A step holds **at most 4 action bullets** (warnings
    and `ⓘ` notes do not count) for one physical objective. When the actions
    need two different visuals (e.g. servo mount, then horn + hub plate, then
    pulley + center screw), each visual and its bullets become their **own
    step**, and related steps share one `"section"` heading (for example *"Servo
    and pulley"*). Two views of the *same* action (an exploded stack and its
    assembled view) may share a step. Number steps 1, 2, 3… straight through. Do
    **not** split a step that already has ≤ 4 related actions on one visual (for
    example four identical feet, or one connector with latch-open, insert,
    latch-closed).
4.  **Hazards before actions (`G-WARN-ORDER`)**: Every hazard or pin-alignment
    warning must use a dedicated `{"type": "warning", "text": "..."}` bullet
    object (never `"type": "action"` or `"color": "black"` with a `⚠` prefix)
    placed strictly *before* the action bullet where the mistake can happen, in
    the same step. When you split a step, each warning moves with the action it
    guards; splitting never drops a warning.
5.  **Observable datums from real geometry**: Replace "securely" and "properly"
    with fastener sizes and counts, torque, angles, and visual pass/fail checks
    that the design actually supports. Never invent a number, click, sound,
    feel, or purpose the design input does not state. Keep designer data (CAD
    identifiers, `X/Y/Z` heights, design-precision decimals like `Ø29.84 mm`)
    out of builder copy. **Ground every fact in the design input**: copy each
    quantity exactly; list only the tools, parts, and features the design names
    (the examples in this skill, such as a TX 8 Torx key or a hexagon nut
    pocket, are illustrations, not defaults); and describe each fastener's path
    exactly as the design states it—what the screw passes through, in order, and
    what it threads into. Spacers and standoffs are not threaded onto anything
    unless the design says so. If the design does not state a torque,
    deflection, or test value, leave it out rather than estimating one.
6.  **Show direction, orientation, and routes (`G-DIRECTION-VISUAL`,
    `G-ORIENTATION-CUE`, `G-ROUTING-VISUAL`, `G-FUTURE-PARTS`,
    `G-OCCLUDED-TARGET`)**: A fastener that goes in **upward or from
    underneath** gets a "flip the part over" instruction, a visual of the
    flipped part labeled with a `view_badge` (*"Bottom view: base flipped
    over"*), the screws drawn on their axes, and an `arrow` of the bullet's
    color. Fasteners driven **down from above**, or into a part that is already
    lying the right way up for the step, get **no** flip instruction and no
    `view_badge`. A part that **looks symmetric but is not** gets a bullet
    naming the feature that faces up and the one that faces down, plus a
    side-profile visual with an **UP** arrow (`up_axis`); truly symmetric parts
    get no orientation cue. Every visible protrusion on a newly introduced part
    gets one plain "what it's for" clause taken from the design (never guessed).
    Every **cable or belt route** is a colored bullet bound to a `path` (or
    `arrow`) marker from start to end. Every spatial marker must land on a
    **visible surface of its actual target**—never point an arrow onto an opaque
    wall, rim, or skirt hiding the target (`G-OCCLUDED-TARGET`). A visual never
    shows a part that is installed in a later step.
7.  **Plain words, real landmarks (`G-AXIS-LABEL`, `G-JARGON`,
    `G-DEFERRED-TORQUE`)**: Write for a first-time builder. Start each action
    with a **bold physical verb** (*Press*, *Slide*, *Thread*). Name places by
    landmarks (*"the side facing the speaker grille"*), never axis labels (`-Y`,
    `+X side`). Replace engineering terms with the builder vocabulary in
    [references/instructional_grammar.md](references/instructional_grammar.md)
    §5 (kerf → "the thin slot", captive nut → the nut in its pocket or slot,
    naming the real CAD shape—only call it hexagon-shaped when a closed hex
    recess keeps the nut from spinning, and tell the builder to brace the nut
    with pliers or a wrench inside wider open slots; inner race → "inner ring")
    only for features the design actually has; never add a pocket, slot, or nut
    the design does not describe. Add a short **why** after the action when
    skipping could put a part in backward or damage it, **or** when leaving a
    two-stage fastener loose (such as a split-clamp pinch screw or tensioning
    bolt)—state both what clamping/tensioning job it performs and which later
    step tightens it (`G-DEFERRED-TORQUE`). Keep the detail that matters: exact
    sizes, SKUs, torque, and look-alike warnings stay.

Guide copy describes the product being built. It never references other
publishers' guide styles, calls itself "print-ready", or calls the project an
"invention".

## 2. Context Intake & Procedure Type

Adapt to whatever input the user provides without inventing dimensions:

*   **CAD project or BOM**: Extract part names, fastener schedule, insert and
    nut-trap locations, cable channels, and mating axes. Map model IDs to human
    names with `display_names`. Always use **3D renders of the actual part
    geometry** (`"src"`) for printed/COTS parts staging and assembly steps—never
    represent 3D parts with generic 2D SVG circles/rectangles or placeholder
    boxes. For multi-part sub-assemblies (e.g., servo horn + hub plate + pulley
    stack, bearing + spindle + belt coupling, or multi-tier PCB stacks), provide
    **paired 3D renders**: an **Exploded Stack view** (coaxial alignment line +
    numbered `1..N` stack order naming hidden underside pockets, deferred screw
    holes, and hex key sizes) and an **Assembled In-Context (ghosted/X-ray)
    view** (obstructing outer housings rendered semi-transparent so internal
    belt or gear engagement is visible).
*   **Photos, video frames, or draft notes**: Sequence frames from a consistent
    builder viewpoint and group them into 1-up, 2-up, or 3-up steps.
*   **Lab rig, rack setup, or software workflow**: Decompose into atomic state
    changes and use `"tool_lineup"`, `"ui_screen"`, and `"svg"` visuals.

Choose the procedure type (`archetype`):

*   **`assembly`**: First-time build. Stage tools and fasteners up front, build
    subassemblies in collision-free order, add milestone notes on long builds,
    and end with calibration or a self-test.
*   **`roundtrip`** (default for repairs): Disassembly → parts preparation →
    explicit assembly → functional check and tool stowage. Required whenever
    reassembly adds torque limits, routing exclusions, single-use consumables,
    seal or datum checks, or calibration.
*   **`teardown`**: Symmetric disassembly that closes with a reverse-order
    reassembly note. Only valid when reassembly is a true mirror.

## 3. Standard Guide Arc

1.  **Introduction and variant note**: Exact scope; point sibling hardware
    revisions elsewhere up front.
2.  **Tools step**: Exact sizes in a neutral lineup with black bullets; box at
    most one easily confused item. Include workholding and surface protection.
3.  **State preparation and isolation**: Powered positioning and hot operations
    first, then cooldown, power off and unplug, and shielding.
4.  **Atomic disassembly steps**: Loosen vs. remove, ring counts that match
    fastener counts, latch warnings before connectors.
5.  **Parts preparation**: Stage new parts and consumables with quantities,
    showing **3D renders of every printed/COTS part** (never flat 2D circles or
    generic boxes). The `parts` table has **one row per hardware type** (each
    screw size, spacer or standoff, nut, washer, insert, cable)—never a single
    bundled row listing many items (`G-BOM-BUNDLED`)—and every piece of hardware
    a step names appears in it (`G-BOM-COVERAGE`). Never add rows for hardware
    the design does not use, and check CAD/scratchpad notes for synthetic
    verifier/simulation workaround parts (such as a dummy elastomer or foam
    sleeve placed inside an open split-clamp relief slot solely to silence an
    automated air-gap check): never present verifier-only artifacts as required
    purchased parts or mandatory assembly steps—omit them and flag them to the
    designer. Features printed into a part are called **posts** with *"(printed
    into the base shell, nothing to buy)"*, never "standoffs"
    (`G-PRINTED-STANDOFF`). Separate **machine screws/nuts/washers** from
    **brass heat-set inserts**, list required **power supplies and data
    cables**, call out **exact COTS SKUs + incompatible lookalike warnings**,
    mark **optional vs. required components** with exact search queries and
    package dimensions, and disambiguate **unused kit parts** (e.g., driven
    `25T` splined servo horn vs. unused smooth-bore idler disc) or **COTS vs.
    printable options** (e.g., fiberglass `GT2` belt vs. `TPU 95A` printed belt,
    or why a printed hub plate + pulley stack is used instead of a smooth-bore
    aluminum stepper pulley). Front matter gives effort cues (part count, tools,
    solder or no solder) rather than cost or build-time estimates.
6.  **Assembly, counter-torque, and datum checks**: Counter-hold before torque,
    state rotation direction, indent `ⓘ` torque checks, pair **Exploded Stack +
    Assembled In-Context (ghosted)** 3D renders on multi-part sub-assemblies,
    distinguish **integral printed floor posts** from **discrete hardware
    standoffs**, never invent port labels (`"Port 1"`) when a COTS board has
    unmarked parallel headers, state explicit **UP/DOWN face orientation** for
    axially asymmetric parts (hard-stop posts, single-flanged hubs/spindles),
    and ground every adjustment or tensioning direction in the transformed CAD
    slot/rail geometry rather than verbal intent alone. Fit **closed belts and
    chains** in this order, with **one action per bullet** (never combine two of
    these in one bullet): (1) give slack (loosen and slide the motor toward the
    driven part), (2) loop the belt on the **larger** pulley, (3) lower or seat
    that part, naming which end goes down, (4) hook the belt over the
    **smaller** pulley, (5) check the teeth mesh along the whole wrap.
    Tensioning, if the design allows it, is its own later step. Open-ended belts
    with clamps follow the design's own clamp → pulley → idler → clamp order
    instead.
7.  **Closed-loop verification and stowage**: Observable functional test, stow
    jigs and shields, short completion note.

## 4. Workflow: Author → Build → Verify Once → Deliver

Read
[references/schema_and_visual_authoring.md](references/schema_and_visual_authoring.md)
for the `guide.json` schema and marker coordinates.

```bash
# Resolve SKILL_DIR to the directory containing this SKILL.md
SKILL_DIR="<path-to-assembly-guide-skill>"
RG="python3 $SKILL_DIR/scripts/render_guide.py"
```

1.  **Author `guide.json`** next to the user's project or in a scratch output
    directory (keep generated preview artifacts out of version-controlled source
    trees unless requested). When rendering 3D CAD views:
    *   Render every step visual at an exact **`4:3` aspect ratio** (`800 × 600`
        or `1200 × 900`) and compute `0-100` marker coordinates directly from
        the 3D camera projection (`WorldToDisplay()` / `project()`) so rings
        land dead-center on holes and bosses.
    *   Choose camera angles (`-70°` to `-90°` for underside pockets) that never
        occlude a boss behind a skirt wall, and **zoom tightly** onto small
        active sub-boards (`50–75%` frame occupancy) instead of showing a tiny
        board inside a full-enclosure overview.
    *   **Ground motion and tension arrows in transformed CAD geometry**: Derive
        every slide, belt-tension, or adjustment `arrow` from the transformed
        world-frame slot or guide-rail axis in the CAD model, never from verbal
        intent alone. If a slot's world-frame axis deviates by `> 15°` from the
        mechanical line of action (such as a pulley-to-pulley centerline) or
        mating pocket walls/bores block travel, stop guide authoring and report
        the CAD defect instead of drawing a contradictory arrow.
    *   **Unoccluded views & visible marker targets (`G-OCCLUDED-TARGET`)**:
        Every `arrow`, `circle`, or `rect` must terminate on a **visible surface
        of its target part or fastener**—never draw an arrow onto an opaque
        outer wall, rim, or skirt with a caption noting the target is *"hidden
        under"* or *"behind"* it. Use an unoccluded angle, flipped view,
        access-hole inset, or ghosted/cutaway render (`alpha ~0.18–0.25`) so the
        fastener stays directly visible.
    *   **Post-seating driver access for two-stage fasteners**: Fasteners
        started loose in a bench sub-assembly (such as split-clamp pinch screws
        or slotted belt-tension screws) require a verified tool path in the
        **final seated assembly pose**—do not rely on bench-only clearance.
        Check for enclosing rotary skirts, rims, flanges, or boards blocking
        driver entry (and rigid bolts bridging across a clamping slit). Never
        invent angled tool prose (*"ball-end key, angled slightly down"*) when
        solid walls block the driver; stop guide authoring and report the
        ship-in-a-bottle assembly deadlock as a CAD defect.
    *   **Unoccluded views for slots and axially asymmetric parts**: Pair
        slotted adjustment steps with an unoccluded top-down render showing the
        actual slot axis (never rely solely on a ghosted 3/4 view that hides the
        slots). Pair axially asymmetric parts (protruding hard-stop posts,
        single-flanged pulleys or spindles) with a side or exploded profile
        render plus an explicit UP/DOWN orientation cue naming the asymmetric
        feature.
    *   For tightly clustered fasteners in perspective or exploded stacks, use a
        single `arrow` or `rect` marker instead of overlapping `circle` rings
        (`G-MARKER-OVERLAP`), and keep boxes/arrows clear of text labels. When
        framing an angled linear feature in an isometric view (e.g., a 40-pin
        GPIO header or 22-pin edge connector), set `"angle"` (in degrees) on
        `"shape": "rect"` with tight `"w"`/`"h"` bounds (`w * h <= 1600`) so the
        rotated rectangle wraps only the connector (`G-OVERSIZED-RECT`).
    *   **Readable overlays (`G-LABEL-OVERLAP`, `G-LABEL-EDGE`,
        `G-LABEL-CROWDING`)**: Put part names and stack numbers in the image's
        `"labels"` list instead of baking text into the render, so the renderer
        draws each one in an opaque white box with padding and a leader line and
        keeps it 5% inside every frame edge. Point arrows and circles at the
        **part**, never through a label; place the label beside the part on the
        side away from the arrow's approach. Keep labels to 40 characters or
        fewer and move detail into the bullet. If text must be baked into a
        render, apply the same rules and check them in the visual pass.
    *   Use a high-contrast light/mid-slate surface palette (`#E2E8F0` housing,
        `#CBD5E1` / `#94A3B8` / `#B4C6DC` PCBs, muted brass `#D4B475` for
        base-visual standoffs so bright marker overlays stay dominant,
        `ambient >= 0.45`) so foreground mean luminance stays `>= 65/255`
        (`A-LOW-CONTRAST`) and dark `#1F2937` feature edges stay crisp; never
        use dark charcoal/navy PCB fills (`#1E293B`, `#3F3F46`).
    *   Prevent Gouraud/smooth-shading dark diagonal triangles on flat faces
        with counterbored holes by splitting mesh vertices at sharp creases via
        `mesh.compute_normals(cell_normals=False, point_normals=True,
        split_vertices=True, feature_angle=30.0)` before rendering at a `4:3`
        camera projection with `#1F2937` feature edges.
2.  **Lint until clean**: `$RG recolor guide.json` (contrast-first colors), then
    `$RG lint guide.json --strict`.
3.  **Build both deliverables with the rendered audit**:

    ```bash
    $RG build guide.json --html out/guide.html --pdf out/guide.pdf \
      --markdown out/guide.md --audit --strict
    ```

    `--audit` renders the guide in headless Chrome and checks text that touches
    or crosses frame edges, lineup labels wider than their slots, > 3 marker
    colors per visual, overlapping circle markers (`G-MARKER-OVERLAP`), accent
    stripes on rounded boxes, misaligned table columns, and PDF pagination
    (orphaned milestones, stranded step headers). Images are embedded by default
    so the HTML is portable. When `--pdf` is set, the HTML header gets a
    **Download PDF** button that links to the PDF by relative path, so publish
    both files in the same directory (or set `"pdf_url"` in `guide.json`). Fix
    every lint and audit finding before the visual check.

4.  **Do one visual check, then at most one fix cycle.** The lint and audit
    gates already catch layout, color, copy, and pagination defects, so the
    visual check covers only what automation cannot judge. Render the PDF
    (`pdftoppm -png -r 70 out/guide.pdf out/pg`) and look at every page for:

    *   **Marker placement & zoom**: Each marker sits dead-center on the exact
        feature its bullet names (the right screw, boss, row, or connector),
        circles do not overlap (`G-MARKER-OVERLAP`), boxes do not cross over
        diagram text labels, and small sub-boards are zoomed large enough to
        inspect clearly.
    *   **Diagram sense**: Schematic labels use builder names, and each visual
        shows something the bullets need (drop decorative or redundant visuals
        rather than annotating them).
    *   **Copy sense**: Bullets still read naturally after display-name
        substitution and coordinate removal (no dangling "at" or empty
        parentheses, no repeated articles like "three the bearing deck").
    *   **Legibility**: Rings and labels are readable at page size, no arrow tip
        lands on text, and no label touches the frame edge.

    Fix everything found in a single edit pass, rebuild with `--audit --strict`,
    and confirm the fixed pages. If a problem survives that one fix cycle,
    report it to the user with the page image instead of looping.

5.  **Deliver both files together.** Publish the HTML and PDF side by side in
    the output or static web directory and link both: the HTML for on-screen
    use, the PDF for the bench.

## 5. Quality Checklist

*   [ ] `lint --strict` and `build --audit --strict` both pass with 0 warnings.
*   [ ] Every 3D-printed or COTS mechanical part is shown with a **3D render of
    its actual geometry** (`"src"`), never generic 2D SVG circles/boxes or
    unknown `tool_lineup` placeholder shapes (`G-GENERIC-PART-SVG`,
    `G-PLACEHOLDER-SHAPE`).
*   [ ] Multi-part sub-assemblies include both an **Exploded Stack 3D render**
    (coaxial alignment line + numbered `1..N` stack order) and an **Assembled
    In-Context (ghosted) 3D render** (`G-SUBASSEMBLY-SINGLE-IMAGE`).
*   [ ] Step visuals are rendered at `4:3` with camera-projected (`0-100`)
    marker coordinates, unobstructed hole visibility, close-up zoom framing for
    small sub-boards (`50–75%` of frame), and zero overlapping circle markers or
    label collisions (`G-MARKER-OVERLAP`).
*   [ ] Directional slide/tension arrows match transformed world-frame CAD
    slot/rail axes (never drawn from intent over contradicted geometry), slotted
    mounts include an unoccluded top-down view, and axially asymmetric parts
    include a profile view plus explicit UP/DOWN orientation cues.
*   [ ] BOM and step copy separate heat-set inserts from machine screws, include
    power supplies/cables and exact COTS SKUs + lookalike warnings, mark
    optional parts with search queries, distinguish integral printed bosses from
    discrete standoffs, and explain unmarked parallel headers.
*   [ ] Every screw, spacer, standoff, nut, washer, insert, and cable a step
    names has its own `parts` row; printed features are called posts, never
    standoffs (`G-BOM-COVERAGE`, `G-BOM-BUNDLED`, `G-PRINTED-STANDOFF`).
*   [ ] No step has more than 4 action bullets or 3 marker colors; different
    actions with different visuals are separate steps under a shared `"section"`
    (`G-SUBSTEP-LOAD`, `G-VISUAL-GROUPS`).
*   [ ] Upward/underside fasteners show a flipped view with a `view_badge`, the
    screws on their axes, and a direction `arrow`; near-symmetric parts have an
    UP side profile; protrusions are explained; cable and belt routes have a
    `path` marker; no visual shows a part installed later (`G-DIRECTION-VISUAL`,
    `G-ORIENTATION-CUE`, `G-ROUTING-VISUAL`, `G-FUTURE-PARTS`,
    `G-VISUAL-REUSE`).
*   [ ] Overlay labels sit in white padded boxes inside the 5% frame margin, no
    arrow, path, or circle crosses a label, and labels do not overlap
    (`G-LABEL-OVERLAP`, `G-LABEL-EDGE`, `G-LABEL-CROWDING`).
*   [ ] Builder copy has no axis labels, glossary jargon, or design-precision
    decimals, starts actions with a bold verb, names real CAD cutout shapes
    (never calling an open wide slot a hexagon pocket), explains the job and
    later tightening step for every loose/two-stage fastener, and keeps
    synthetic verifier-only spacer parts out of the BOM (`G-AXIS-LABEL`,
    `G-JARGON`, `G-DESIGN-PRECISION`, `G-DEFERRED-TORQUE`).
*   [ ] Every spatial marker lands on a visible surface of its target part or
    fastener (never on an opaque occluding wall), and every two-stage fastener
    has verified driver access in its final seated tightening pose
    (`G-OCCLUDED-TARGET`).
*   [ ] Every spatial bullet color appears on a marker in the same step, in
    contrast-first order, with ≤ 3 colors per visual.
*   [ ] Staging steps use black bullets and at most one neutral box.
*   [ ] Every `⚠` sits above the action it guards.
*   [ ] Fastener counts in bullets match ring counts on the visuals.
*   [ ] No CAD identifiers, coordinates, marker color names, or meta copy in
    builder-facing text or diagram labels.
*   [ ] `teardown` is never used when torque values, consumables, or calibration
    exist.
*   [ ] One visual check passed (marker placement, diagram and copy sense,
    legibility), and both the HTML and PDF were delivered.
