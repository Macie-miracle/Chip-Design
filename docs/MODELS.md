# Model import recipes

## Paste a `.model` card (Models and Libraries → Add a SPICE model card)

```
.model MYDIODE D(IS=2e-14 N=1.05 RS=0.5 CJO=2p BV=100)
.model Q2N_GENERIC NPN(IS=1e-14 BF=200 VAF=74)
.model NMOS_LAB NMOS(LEVEL=1 VTO=0.6 KP=120u LAMBDA=0.02)
```

The card is parsed, stored in the project's `models` list with source "User-entered", and becomes
selectable for compatible parts only (D → diode, NPN/PNP → BJT, NMOS/PMOS → MOSFET). Incompatible
assignments are flagged before a run.

## Vendor models

Many vendor SPICE models carry redistribution terms. Paste them into a project rather than into the
built-in library, put the license note in the model description, and do not commit them to this
repository. Subcircuit-based vendor models (`.subckt`) need the subcircuit support planned for 1.x.

## PDKs

Foundry PDK models (BSIM4, BSIM-CMG) are a Phase 3/4 item. They will be referenced by path and
version, never copied into projects, and their hash will be recorded in each run manifest.
