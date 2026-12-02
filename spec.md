# Beam Designer

## Implementation
- Desktop application written in Python 3.
- Use the standard-library Tkinter toolkit for the graphical user interface.
- Package no external UI framework or web runtime.
- Use a single-window, native desktop layout with Tkinter widgets and
  canvas-based rendering for the beam and diagrams.
- Keep calculations and table/configuration data separate from the Tkinter
  presentation code so the application remains testable.

## Purpose
An educational beam screening tool for engineers and students. The user
sets up a beam, applies loads, and selects a steel or lumber section. The
app updates shear, moment, and deflection diagrams and simple pass/fail
checks as inputs change.

## Inputs
- Support: simply supported or cantilever fixed at the left end.
- Span: 4 to 40 ft.
- Section: one of the steel W-shapes or Douglas Fir-Larch No. 2 sizes in
  the professor-provided tables, or custom-entered section properties.
- Point loads: magnitude in kips and position in ft.
- Uniform loads: magnitude in kips/ft and start/end positions in ft;
  loads are clipped to the beam span.
- Loads are downward-positive. Point loads can be dragged along the beam
  and snap to 0.25 ft.
- Deflection limit: L/240 or L/360, default L/360.
- Self-weight is ignored.

## Calculations
- Reactions, shear, and moment from statics
- Deflection by integrating moment over EI with the support boundary
  conditions.
- Bending stress: `fb = |Mmax| * 12 / Sx`, compared with the fixed
  reference `Fb` supplied for the selected table.
- Deflection compared with the selected L/240 or L/360 limit.
- Recommend the lightest passing steel section by weight (ties use larger
  Ix), or the first passing lumber size in the table.
- Use the professor-provided E, I, S, Fb, and steel weight values.

These are simplified educational screening checks. They are not full
AISC 360 or NDS design calculations and do not implement ASD or LRFD.

## Outputs
- The beam with its loads, and the three diagrams
- Pass or fail for bending and deflection
- Support reactions and fixed-end moment where applicable
- Hover readout for shear, moment, and deflection along the span
- Lightest passing section suggestion

## CSV export
- An Export CSV button writes x, shear, moment, and deflection values along
  the beam with unit-bearing column headers for Excel.
- Include stations every 0.25 ft and exact point-load positions and uniform
  load boundaries.

## Calculation sheet
- A Calculation sheet button exports a PDF containing the beam drawing,
  shear, moment, and deflection diagrams, and bending and deflection checks.
- List support, span, material, section properties, deflection limit, and all
  applied loads at the top of the PDF.

## Design files
- A File menu provides Open and Save actions for JSON design files.
- Save and reload support type, span, material and selected section (including
  custom section properties), deflection limit, and point/uniform loads.

## Look and feel
Clean and professional, with an example beam loaded when it opens.
Inputs are on the left and diagrams/checks on the right, with a stacked
layout on narrow screens.

## Validation
1. Simply supported, 20 ft, W12x26, uniform load 1 kip/ft: maximum
   moment 50.0 kip-ft; maximum deflection 0.609 in.
2. Simply supported, 20 ft, W12x26, point load 10 k at 5 ft: reactions
   7.5 k (left) and 2.5 k (right); maximum moment 37.5 kip-ft at 5 ft;
   `fb = 13.47 ksi`; maximum deflection 0.340 in at 8.82 ft.
3. Cantilever, 10 ft, W12x26, point load 5 k at the free end: reaction
   5 k and fixed-end moment 50 kip-ft; maximum deflection 0.487 in at
   the free end (`PL^3/3EI`); L/360 = 0.333 in, so deflection fails.
4. Simply supported, 12 ft, 2x10 joist, uniform load 0.05 kip/ft:
   maximum moment 0.90 kip-ft; `fb = 0.505 ksi`; maximum deflection
   0.147 in; both checks pass.

## Out of scope
Self-weight, shear stress, lateral-torsional buckling, load combinations,
continuous beams.