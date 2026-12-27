---
project: courtyard-house-04
status: active
---

# Current state

## GOAL
Deliver the 1:50 municipal permit drawing set (`A-101` through `A-106`) with zero layer or dimension conflicts.

## CURRENT
- Floor plans `A-101` and `A-102` updated with revised courtyard glazing setback (2.40 m).
- Elevations `A-104` still reference the previous 2.10 m parapet line.

## CONSTRAINTS
- All exported sheets must follow the layer prefixes (`A-WALL`, `A-GLAZ`, `A-DIMS`, `A-ANNO`).
- Never alter structural grid coordinates without structural engineer sign-off.

## NEXT
Update `A-104` parapet height to match `A-101` and run `cad-layer-audit` before plotting the PDF set.
