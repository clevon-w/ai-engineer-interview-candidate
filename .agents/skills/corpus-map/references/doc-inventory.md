# Document inventory (from corpus/manifest.json, verified against files)

| source_id | Title | Ver | Effective | Line | Currency | Key content |
|---|---|---|---|---|---|---|
| quick-start-guide | Quick Start and Installation | 2.1 | 2026-04-10 | Home | current | R1 install (blue WAN port, LED pulses blue→setup, solid white→ready), N1 pairing ≤2 m/3 min, placement rules, wired backhaul (pair first; LAN port or switch, never modem), E11 pointer |
| troubleshooting-guide | Troubleshooting Guide | 3.0 | 2026-05-02 | Home | current | Procedures keyed on exact LED + backhaul type: N1 intermittent disconnects (flashing amber=placement, solid amber=firmware/recovery — NOT placement, no light=power→escalate, solid white+client drops=check firmware 3.4.1), E11/E17 setup, E24 pairing, slow-connection triage, stop conditions |
| led-reference | LED and Error-Code Reference | 2.4 | 2026-05-02 | Home | current | R1/N1 LED tables; E11/E17/E24/E31/E42; "codes identify a state, not warranty eligibility" |
| network-compatibility | Network Compatibility Guide | 1.8 | 2026-03-18 | Home | current | DHCP/bridge/double-NAT, provider VLANs (support must not guess), E31, WPA2/WPA3 transitional vs WPA3-only, Ethernet backhaul rules, one wired path per N1, environmental limits 0–40 °C |
| firmware-release-notes | Firmware Release Notes | 3.4.2 | 2026-06-12 | Home | **current stable 3.4.2** | 3.4.2 fixes 3.4.1 N1 roaming bug (clients drop while LED solid white → update BEFORE reset/reposition); update via app, flashing red during update expected ≤10 min; E42→support; no rollback; refuse unofficial images |
| reset-recovery-guide | Reset, Recovery, Data-Loss | 2.2 | 2026-05-14 | Home | current | Restart (no loss) / N1 pairing reset 5–7 s (E24) / R1 pairing reset 5–7 s (E17) / factory reset ≥15 s flashing red — last resort + 3-step confirmation protocol; no rollback/case-opening/USB recovery |
| warranty-safety-policy | Warranty, Safety, Escalation | 1.5 | 2026-01-01 | Both | current | Safety stops, never open hardware, escalation conditions, info to collect (last-4 serial only), 2-yr limited warranty, assessment-not-promise, escalation message rules (no invented case numbers) |
| pro-quick-start-guide | Pro Series Quick Start | 1.3 | 2026-02-20 | **Pro** | current | R5 Pro/N5 Pro, Pro Console + QR claim, PoE, N5 Pro may be gateway (license), factory reset 10 s → **flashing blue**, unclaimed state |
| pro-led-reference | Pro Series LED Reference | 1.1 | 2026-02-20 | **Pro** | current | R5/N5 LED tables; **N5 flashing amber = firmware download — leave powered in place**; solid amber = awaiting cloud provisioning |
| firmware-archive | Firmware Release Archive 3.2.x–3.3.x | 3.3.9 | 2025-11-06 | Home | **ARCHIVED** | Retired builds; 3.3.4 band-steering workaround **withdrawn** after 3.3.6; "do not use as current upgrade guidance" |
| customer-faq | Home FAQ | 1.0 | 2026-06-01 | Home | current | 12 V adapter only, ≤5 nodes, pair-before-Ethernet, no N1-to-modem, warranty summary, never share full serial/passwords, factory-reset summary, WPA3-only vs older devices, overnight updates |

Manifest gives `id`, `title`, `path`, `format`, `version`, `effective_date`
per document — ingest all of it as chunk metadata.
