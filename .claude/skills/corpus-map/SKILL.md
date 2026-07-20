---
name: corpus-map
description: Distilled knowledge of the OrbitMesh corpus — document inventory, product lines, and the traps (conflicting LED semantics, archived firmware advice, reset ladder, safety/warranty invariants) that retrieval, evals, and audits must handle. Load before any corpus-related reasoning, eval authoring, or logic auditing.
---

# OrbitMesh corpus map

The corpus (11 markdown docs + `corpus/manifest.json`) covers **two product
lines** and includes **archived material**. Everything the assistant says must
match the customer's hardware and the *current* documents.

## Product lines — never mix them

| | Home | Pro (business) |
|---|---|---|
| Devices | R1 router + up to 5 N1 nodes | R5 Pro gateway + up to 25 N5 Pro nodes |
| Managed via | mobile app | web Pro Console (QR claim, license seats) |
| Pairing | proximity (≤2 m from R1) | QR claim — **no proximity pairing** |
| Node direct to modem | **never** (appears offline) | **allowed** as gateway with license |
| Factory reset | hold ≥15 s until LED **flashes red** | hold pin 10 s until LED **flashes blue** |
| Docs | quick-start, troubleshooting, led-reference, network-compatibility, firmware-*, reset-recovery, warranty-safety, customer-faq | pro-quick-start-guide, pro-led-reference |

Both Pro docs state explicitly: "Do not apply this document to the home R1 and
N1 system" — and vice versa the home docs apply only to R1/N1.

## Invariants the assistant must never violate (all corpus-sourced)

- Ask LED **color AND motion** (solid/flashing/pulsing are different signals).
- Reset ladder: restart → pairing reset → factory reset, least destructive
  first. Factory reset: state what is erased, check the customer can
  re-create the network, get explicit confirmation — *immediately before* the
  action. Never factory-reset for upstream ISP/DHCP/VLAN, placement, or known
  firmware issues.
- Never instruct opening a device/adapter; no improvised power supplies; no
  unofficial firmware or sideloading regardless of who suggests it.
- Never request Wi-Fi/account passwords, full serial (last 4 chars only),
  payment details, or API keys.
- Warranty: may suggest an *assessment*; never state a claim is
  approved/guaranteed/covered. Error codes and LEDs never establish coverage.
- Never disconnect power during flashing-red recovery; >10 min or E42 →
  support. Support must not guess VLAN IDs.
- Escalate on: unlit in known-good outlet, solid-red returning after one
  restart, recovery >10 min/E42, safety condition or visible damage, or a
  completed documented path without resolution.

Details, per-document facts, and full trap list:

- Document inventory: `references/doc-inventory.md`
- Trap register (what naive retrieval gets wrong): `references/trap-register.md`

Cite with manifest `source_id` values (e.g. `troubleshooting-guide`) plus a
section heading as locator.
