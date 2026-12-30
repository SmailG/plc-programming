# Design patterns for LOGO! FBD

Sources: **[M]** LOGO! manual 04/2011, A5E03556174-01 (0BA6 and 0BA7); **[S]** LOGO! 8 System Manual 06/2023, A5E33039675-AL; **[H]** LOGO!Soft Comfort V8.4
Online Help 06/2023. Statements with a citation are facts from those documents. **Everything marked "design recommendation" is engineering practice of this
plugin, not Siemens guidance;** state that when you propose it. The worked example is [../assets/two-speed-motor.logospec](../assets/two-speed-motor.logospec).

## How a LOGO! program runs (facts that shape every pattern)

- A program cycle reads the inputs, processes the whole circuit program and then writes the outputs ([M] App. B, p. 349). The cycle time depends on the program;
  App. B gives a test program that measures it, and the manual lists < 0.1 ms per function ([M] A.1, p. 320).
- A flag's output carries the value of the **previous** cycle and does not change within a cycle ([M] §4.1, p. 140). Feedback through a flag costs one cycle.
- **No recursion:** within one program path an output may not be connected to an upstream input; interconnect a flag or an output instead ([M] §3.5 Rule 2, p. 79; [S] §3.4, p. 71;
  [H] §3.2.1.5, p. 194). A flag at the end of a path is also how a large program is split ([H] §5.6.2.2, p. 452). The validator reports blocks that feed each other as LG006.
- Retentivity is off by default. Hours counter, weekly timer, yearly timer and PI controller are always retentive ([M] §4.3.4, p. 153).
- The retentive memory (REM) is limited to 250 bytes. Separately, the 0BA6/0BA7 manual says LOGO! supports at most one million write cycles and counts every power-off, program download, program creation from the device
  and menu setting as one ([M] §3.9, p. 130). That count is not tied to retentive blocks, and [S] has no such statement, so do not argue for or against `ret=on` from wear alone.
- A power failure can create an extra edge at special functions; the stored data is from the last uninterrupted cycle ([M] §2.3.1, p. 46).
- Startup: M8 is set for the first cycle only ([M] §4.1, p. 139). The device needs typ. 9 s to start up after power is applied on 0BA6 and 0BA7 ([M] A.1, p. 320); typ. 1.6 s on 0BA8 ([S] A.1); typ. 1.8 s on LOGO! 9 (system manual 04/2026, A5E55100103-AA, p. 294). 0BA8 and LOGO! 9 also have a settable power-on delay that adds to it ([S] §3.8.13, p. 104).
  Plan for no output response in that time (inference from the start-up time).
- **Transistor outputs pulse at power-on.** "After switching the power on, the system briefly switches through the outputs" on the 24/24o and 24C/24Co (0BA6, [M] p. 67) and the 24CE/24CEo (0BA8, [S] p. 61; LOGO! 9, its manual p. 58): with an open circuit more than 8 V for up to about 100 ms, under load microseconds.
  The technical data give "signal 1 is sent to the digital outputs for about 50 µs", for the DM8 24 and DM16 24 too ([M] pp. 328-329, [S] pp. 352-353). Do not connect a device that reacts to short pulses (a fast PLC input, a counter, a solid-state relay) without checking it. The manuals say this of transistor outputs only.
- At power return LOGO! goes back to the RUN or STOP state it had; the versions without display ("...o") go to RUN; a program on an inserted card replaces the one in the device ([M] p. 65, [S] p. 60).
- Basic blocks (AND, NAND, OR, NOR) have four inputs, XOR two, NOT one ([M] §4.2, pp. 143-149); chain blocks for more.

## Start, stop and latching

- A latching relay has inputs S and R and **reset wins** when both are 1 ([M] §4.4.23, p. 228). Put every condition that must stop the machine on R.
  For the stop-dominant seal-in principle and normally-closed stop wiring, see [../../iec-61131-3/references/ladder-and-fbd.md](../../iec-61131-3/references/ladder-and-fbd.md).
- Design recommendation: wire every stop, limit and set-down contact normally closed and read `1 = healthy`, so a broken wire stops the machine. The input is then the
  *allowed* condition and is used as it is, as the example does for the limit switches I4 and I5 and the set-down switch I9; invert with `!` only where the logic wants the opposite (the example's `!B6` and `!I3`).
- Design recommendation: for manual motion prefer **hold-to-run** (the output follows the button) over a latch. Nothing is stored, so nothing restarts by itself after a power
  loss, but a button still held when power or the safety contactor returns runs the motor at once: see the armed latch below. If a latch is needed, keep it non-retentive and make the first-cycle behaviour explicit with M8.
- Design recommendation: a latch that sets from a level (not an edge) restarts if the button is still held when power returns. Use `AND_EDGE` for set conditions
  that must be fresh, and confirm the exact behaviour in the Soft Comfort simulation.

## Safety contactor feedback and no restart

Design recommendation (the usual rule that resetting a stop circuit must not restart the machine is in IEC 60204-1, which is not among the sources here: unverified). LOGO! is not in the emergency-stop chain; it
reads the safety contactor's auxiliary contact (I7 in the example) as status. Use that status for three things only: a lamp, a report to another system, and a gate that keeps the program from running while LOGO! reads the contactor as open and from
restarting on its own once LOGO! has read the contactor opening and the contactor closes again.

- Gate every run command with the status (`AND` with I7), so the commands drop once the input reads the contactor as open and a status output such as RUNNING follows. That takes the input's
  1-to-0 delay (0BA6/0BA7: typ. 65 to 125 ms by voltage, [M] A.2, p. 322; 0BA8 230RCE: typ. 45 to 75 ms, [S] A.2, p. 347) plus one program cycle, not zero time.
- Hold-to-run alone is not enough: a button still held when the contactor is reset would run the motor at once. Add an **armed** latching relay: set when both buttons have been released and the contactor closed for a short on-delay (0.5 s in the example),
  reset by the contactor opening (reset wins), non-retentive, and AND it into the command path. After a reset that LOGO! reads, nothing runs until the button is released and pressed again. The worked example's B12 to B17 do this; the same holds after a power return, because the latch starts cleared. The on-delay matters there: if LOGO! reads the contactor as closed before it reads the held button, the button looks released, and without the delay the latch arms and the motor starts. It covers a difference shorter than `T`; the sources give no start-up input timing (unverified), so test power return with a button held.
- The gate is a convenience and a status function. The safety function is the hardwired contactor chain.

## Two-speed contactors and direction

Design recommendation, used in the example:

- Fast and slow contactors must never be energised together, and neither pair of direction contactors either. Build the interlock into the program **and** keep a
  mechanical or wired interlock in the contactor circuit; the program alone is not a protection against a welded contact.
- Add a changeover **dead time**: an off-delay, fed from a flag copy of the command (no direct recursion, above), on each command (the output stays on for `T` after the command drops, [M] §4.4.2, p. 164) and a block that blocks
  the opposite command while that hold-off runs. `T` must exceed the contactor drop-out time; read it from the contactor's data sheet (not in the LOGO! manuals).
- Block a second simultaneous direction request with an `XOR` of the two buttons, so pressing both does nothing.
- Roll-over case (the example): hold UP, then press DOWN while still holding UP: both buttons give `XOR` 0 and the motor stops. Release UP and DOWN runs as soon as the up hold-off has run out (`T` after the up contactor dropped). That is hold-to-run following the button still held, not a restart: the armed latch was never reset, because the safety contactor stayed closed. If the machine must stay stopped until both buttons are released, the program has to change (design recommendation); ask.
- What the dead time guarantees: after one contactor drops, its opposite cannot pull in for `T` (0.5 s in the example). It does **not** cap how often one contactor switches: taps in the same direction are
  unlimited, and an up, down, up reversal separates two pull-ins of the same contactor by 2 x `T` (1 s) plus the time the other direction was on.
- The switching rate is a separate limit, of the relay output: at most 0.5 Hz with an inductive load, a 2 s period ([M] A.2, p. 323). That is a rating of the output, and the program does not enforce it.
  If hold-to-run taps can exceed it, add a minimum off-time on the command (design recommendation) and ask how often the machine is actually tapped.
- How many switching cycles per day the output relay lasts is read from its life curve, not from the switching rate: [outputs-and-safety.md](outputs-and-safety.md) § Service life of the relay contacts.
- **Brake during a speed change.** With the hold-offs of the example the direction contactor stays held while neither speed contactor is closed for the dead time (0.5 s), so the motor has no torque for that
  time. If the brake coil is released by the direction contactor alone, the load can run during the gap. Design recommendation: ask how the brake is controlled, and either release the brake only through a contact of the
  speed contactors (fast or slow closed) so it closes in the gap, or make a speed change a stop and restart (drop the direction command, let the brake close, then restart). Test it on the machine with the load
  at a safe height.

## Limit switches and set-down

- Limit and set-down contacts open the **allowed** condition for that direction only; they must not block the opposite direction.
- With hold-to-run, a contact that closes again while the button is still held (a bouncing limit switch, a slack rope that tightens) starts that direction again: the armed latch is not reset, and the example has no minimum off-time for this.
  If the machine must wait for a fresh press, or the contact can chatter, add a latch per direction that the contact resets and the released button sets (design recommendation). Do not reset the common armed latch from it: that would block the opposite direction too.
- Design recommendation: an end-of-travel limit switch is a process stop, not a safety device; an over-travel switch wired into the contactor circuit is separate
  (see [outputs-and-safety.md](outputs-and-safety.md)).
- Which contact is normally closed, and what "set down" means for the mechanism, is a site fact. Ask the user rather than assume.

## Dry-contact handshake with another controller

- The 230 V inputs of a 230RC are slow: delay 15 to 50 ms on 0 to 1 (AC 30 to 50, DC 15 to 25) and 65 to 125 ms on 1 to 0 (AC 65 to 105, DC 95 to 125) depending on voltage, maximum input frequency 4 Hz ([M] A.2, pp. 321-322). Do not
  use them to count or to time fast pulses.
- Design recommendation: let the sender hold the request until the receiver acknowledges, rather than relying on a short pulse. Use `AND_EDGE` or a `PULSE_RELAY` for
  "one action per request", a latching relay for "request seen", and let the acknowledge reset it. Debounce in the slower side's input filter, not in LOGO!.
- A LOGO! relay output is an isolated contact (230RC: isolated, one output per group, [M] A.2, p. 322), so it can be a dry contact into another controller's digital
  input. The 0BA6/0BA7 manual gives no minimum switching current. The nearest Siemens statement is for 0BA8: "Recommended range of application ≥ 100 mA at 12 VAC/VDC" ([S] A.2, p. 347, and the other relay tables of appendix A) and "keep the minimum switching load of the relay outputs at 100 mA" ([S] p. 360). For a 0BA6 that is **unverified**, so whether a low-level input of the other controller is within it is a question for the user.
- LOGO! 0BA6 has no Ethernet; see [communication.md](communication.md).

## Retentive or not after power loss

- Default is not retentive. Decide per block: a counter or hours counter that must survive power loss is retentive, motion state is not.
- Budget: REM bytes per block are in [functions.md](functions.md); 250 in total. Remember the write-cycle limit above.
- Design recommendation: write the choice and its reason in the spec comment next to `ret=`.

## Block economy

- A block costs bytes and counts toward the 200-block limit on 0BA6. Costs are in [functions.md](functions.md); the validator sums them. A NOT block costs 4 bytes on 0BA6
  and 8 on 0BA7 and 0BA8, but individual inputs of basic and special functions can be inverted ([M] §4.2, p. 142; §4.4, p. 156), and the memory table lists no byte cost for an inversion. That an inversion is
  free is **unverified**: prefer `!` over a NOT block, and compare the totals with Determine LOGO!.
- One XOR, one AND with several inputs and shared hold-offs usually beat repeating logic per output. Share a block's output between consumers.
- Soft Comfort can convert FBD to LAD, which can raise the block count ([H] §2.7.3.6, pp. 45-46). Keep the master program in FBD.
- Compare the real figure with Soft Comfort's Tools, Determine LOGO! (F2); it is the authority ([H] §5.6.2.2, pp. 451-452).
