# Outputs, wiring and the safety boundary

Sources: **[M]** LOGO! manual 04/2011, A5E03556174-01 (0BA6 and 0BA7); **[S]** LOGO! 8 System Manual 06/2023, A5E33039675-AL; **[H]** LOGO!Soft Comfort V8.4 Online Help 06/2023.
Statements marked "design recommendation" are this plugin's engineering practice, not Siemens guidance.

## Relay output data: LOGO! 230RC (0BA6) and DM8 230R

Both devices are in [M] A.2 (pp. 321-323) and A.3 (pp. 324-325). The A.2 table has one column for the 230RC and 230RCo and one for the 0BA7 230RCE; the figures
below are equal in both columns.

| Item | LOGO! 230RC | LOGO! DM8 230R | Source |
|---|---|---|---|
| Supply | 115 to 240 V AC/DC; permitted 85 to 265 V AC, 100 to 253 V DC | same | [M] A.2, p. 321; A.3, p. 324 |
| Digital inputs | 8, not isolated, normal inputs max. 4 Hz | 4, not isolated, max. 4 Hz | [M] A.2, p. 321; A.3, p. 324 |
| Input levels | signal 0 below 40 V AC or 30 V DC; signal 1 above 79 V AC or DC | same | [M] A.2, p. 321 |
| Input delay | 0 to 1: typ. 50 ms (120 V AC), 30 ms (240 V AC), 25 ms (120 V DC), 15 ms (240 V DC); 1 to 0: typ. 65 ms (120 V AC), 105 ms (240 V AC), 95 ms (120 V DC), 125 ms (240 V DC) | same | [M] A.2, p. 322; A.3, p. 325 |
| Outputs | 4 relays, electrically isolated, groups of 1 | 4 relays, isolated, groups of 1 | [M] A.2, p. 322; A.3, p. 325 |
| Continuous current Ith | max. 10 A per relay | max. 5 A per relay | [M] A.2, p. 322; A.3, p. 325 |
| Surge current | max. 30 A | max. 30 A | same |
| Short-circuit protection | power protection B16 (600 A at cos 1, 900 A at cos 0.5 to 0.7); relay protection "if desired" max. 16 A, characteristic B16 | same | [M] A.2, pp. 322-323; A.3, p. 325 |
| Parallel outputs for more current | **not permitted** | **not permitted** | [M] A.2, p. 322; A.3, p. 325 |
| Switching rate | mechanical 10 Hz; ohmic or lamp load 2 Hz; **inductive load 0.5 Hz** | same | [M] A.2, p. 323; A.3, p. 325 |
| Startup | typ. 9 s at power-up on 0BA6 and 0BA7 (A.1 general data; the table does not separate them); typ. 1.6 s on 0BA8; typ. 1.8 s on LOGO! 9 | | [M] A.1, p. 320; [S] A.1; LOGO! 9 manual 04/2026, p. 294 |
| Minimum switching current | not stated in [M]. For 0BA8 [S] gives "Recommended range of application ≥ 100 mA at 12 VAC/VDC" and "keep the minimum switching load of the relay outputs at 100 mA"; for a 0BA6 this is **unverified** | | [S] A.2, p. 347; p. 360 |

### Service life of the relay contacts ([M] A.9, p. 337)

[M] A.9 (p. 337) has a switching-cycle curve for each load type. Read the life from that curve in the manual. No life reading from the curves is reproduced here: the text layer of the page is garbled, and a value read off the image is only approximate. The table holds only the maximum switched currents printed in the legend.
A.9 does not say which module the curves belong to; they sit under the relay-output heading, and applying them to the 5 A relays of the DM8 230R is **unverified**.

| Load type | Maximum switched current (legend, by supply) |
|---|---|
| Ohmic (heating) | 10 A at 12/24 V AC/DC, 115/120 V AC and 230/240 V AC; 0.2 A at 120 V DC; 0.1 A at 240 V DC |
| Inductive, IEC 947-5-1 DC 13 / AC 15 (contactors, solenoid coils, motors) | 2 A at 12/24 V AC/DC; **3 A** at 115/120 V AC and 230/240 V AC; 0.2 A at 120 V DC; 0.1 A at 240 V DC |

Design recommendation: size a contactor coil against the **AC-15 curve and the 3 A limit at 230 V**, not the 10 A thermal rating. The coil's inrush current is in the
contactor's data sheet, not in the LOGO! manuals. Estimate switching cycles per day against the curve to get the life. Plugin practice, not a Siemens statement: do not switch a motor directly with a LOGO! relay output.

## Wiring rules from the manual

- DM8 230R and DM16 230R must run from the same supply type (AC or DC) as the 230 V base, and the supply must be on the **same phase** ([M] §2.3.1, p. 46).
- Inputs of a 230RC (and of a DM16 230R) are in two groups of four (I1-I4, I5-I8); inputs within a group must be on the same phase, groups may differ.
  **All four inputs of a DM8 230R must be on the same phase** ([M] §2.3.3, p. 49).
- A switch with a glow lamp, or a two-wire proximity switch, passes leakage current that a 230 V input can read as 1; the manual shows the remedy ([M] §2.3.3, p. 50).
- A relay output may be protected by a circuit breaker of at most 16 A, characteristic B16 (the manual says "if desired"/"if required") ([M] A.2, p. 323; §2.3.4, p. 56).
- Parallel outputs for more current are not permitted (table above).
- Design recommendation: put an RC element or varistor across contactor coils on a LOGO! relay output. The sections of [M] read here give no coil-suppression rule; take the
  values from the contactor maker.

## Safety boundary

**No Siemens document in hand gives LOGO! a SIL or PL rating, and the manual's safety section is generic; treat LOGO! as a standard controller and keep every safety function hardwired.**
The manual's own section "Safety of electronic control equipment" ([M] chapter 2 introduction, pp. 30-31) says that for equipment with a safety function the measures
depend on the hazard, that beyond a certain degree of hazard the basic measures are not sufficient and additional safety measures are needed, that where a failure can cause damage or injury special
measures and system-specific regulations apply, and that complete functional and safety testing is required before commissioning. A search of [M], [S] and [H] finds no SIL or performance-level rating
(IEC 61508, ISO 13849, EN 62061) for LOGO!. Say this plainly to the user.

Rules for any spec, design recommendations unless cited:

- **The emergency stop is wired, not programmed.** It opens the supply to the motor contactors through safety-rated devices (an e-stop contactor or safety relay of the required category),
  independent of LOGO!. Never take a stop, guard or limit that protects people from a LOGO! input, block or output. An over-travel limit switch of a hoist or similar is such a limit:
  wire it into the contactor circuit, outside LOGO!, in addition to the operational limits the program reads.
- LOGO! may read an **auxiliary contact of the safety contactor** as a status input, to light a lamp or report to another system. It must not release or defeat the stop.
  In the example, I7 is such a feedback, used for a lamp and as a no-restart gate (if LOGO! reads I7 as 0, the commands drop within the input's 1-to-0 delay, typ. 65 to 125 ms by voltage on 0BA6/0BA7 and 45 to 75 ms on a 0BA8 230RCE, plus one program cycle after the contactor opens, and nothing restarts after it is reset until a button is pressed afresh;
  [design-patterns.md](design-patterns.md)). An opening too short for LOGO! to read leaves the commands on while a button is held; the sources give no minimum open time.
  Because of this, that gate is a convenience of the program, not part of the stop chain: the stop itself is the hardwired contactor chain.
- A normal stop button in a LOGO! program is a process function. If a stop is also protective, say so and move it out of LOGO!.
- A hold-to-run design stores no run state (see [design-patterns.md](design-patterns.md)); with the armed latch of the example a button still held when power returns to LOGO! does not restart the motor, provided LOGO! reads the button less than the arming delay (B17, 0.5 s) after it reads the contactor as closed; the sources give no start-up input timing (unverified), so test it. A button still held when the safety contactor returns does not restart it only if LOGO! read the opening.
- Before commissioning, test the function and the foreseeable faults, including power loss and power return ([M] pp. 30-31).
- If the machine needs a safety function, it needs a separate safety controller or safety relay. Do not offer a LOGO! program as that function, and do not call a spec "safe".
