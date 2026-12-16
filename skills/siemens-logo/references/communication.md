# Communication

Sources: **[M]** LOGO! manual 04/2011, A5E03556174-01; **[S]** LOGO! 8 System Manual 06/2023, A5E33039675-AL; **[H]** LOGO!Soft Comfort V8.4 Online Help 06/2023.

## LOGO! 0BA6

- **No Ethernet.** Communication is by the communication modules **CM EIB/KNX** and **CM AS Interface** ([M] ch. 1, p. 26; §3.2, p. 73, App. E, p. 363) and by modem for
  the PC link ([H] §1.5, p. 25). The 0BA6 PC link is the PC cable or the USB PC cable ([M] App. E, p. 364); the Soft Comfort transfer through the PC cable is "0BA6 and prior only" ([H] §2.8, p. 81).
- The 0BA6/0BA7 manual does not mention Modbus at all and lists S7 communication as new in 0BA7 ([M] preface, p. 4), so 0BA6 has neither.
- To hand a signal to an S7-1200 or any other controller: a LOGO! relay output as a dry contact into the other controller's digital input (see
  [design-patterns.md](design-patterns.md), [outputs-and-safety.md](outputs-and-safety.md)), or replace the base with a 0BA7/0BA8 Ethernet device. Say which, and ask whether Ethernet is wanted.

## LOGO! 0BA7

- Base modules with E in the name have Ethernet and an SD card slot. S7 communication over 10/100 Mbit/s TCP/IP, up to eight S7 connections to other SIMATIC devices; one connection to a PC
  with Soft Comfort V7.0; PC link is Ethernet only ([M] preface, p. 4).
- Network connectors NI1-NI64, NAI1-NAI32, NQ1-NQ64, NAQ1-NAQ16 are available only when configured in Soft Comfort V7.0 and downloaded ([M] §4.1, p. 141).
- Chapters 5 (UDF) and 6 (data log) are 0BA7 only ([M] contents).

## LOGO! 0BA8 (LOGO! 8)

- Every 0BA8 base module has an Ethernet interface ([S] preface, p. 6). Up to 16 TCP/IP S7 or Modbus connections, of which at most eight can be static ([S] §2.1.1, pp. 32-33).
  Siemens recommends the S7 connection where a device supports both ([S] §2.1.1, p. 33).
- **Modbus TCP, server and client, is new in LOGO! 8.FS4** and not in the original 0BA8 revisions ([S] preface, p. 6). Which of the 0BA8 order numbers is FS4 or later:
  [generations-and-hardware.md](generations-and-hardware.md). Check the device's FS number before promising Modbus.
- Web server: [S] chapter 5; which revisions have it is **unverified**: read [S] chapter 5 first.
- Soft Comfort connection: Ethernet, IP address ([H] §2.8, p. 82).

### Modbus address space (0BA8, as shown in Soft Comfort)

Table from [H] §2.8.1.20 "File -> Properties - Modbus address space", p. 65. Addresses are as printed there (the first coil is "1"): check the client's own numbering convention (zero-based or one-based, 0x/1x/3x/4x prefixes) before using them.

| LOGO! resource | Modbus address | Direction | Unit |
|---|---|---|---|
| I 1 to 24 | discrete input 1 to 24 | R | bit |
| Q 1 to 20 | coil 8193 to 8212 | R/W | bit |
| M 1 to 64 | coil 8257 to 8320 | R/W | bit |
| V 0.0 to 850.7 | coil 1 to 6808 | R/W | bit |
| AI 1 to 8 | input register 1 to 8 | R | word |
| VW 0 to 850 | holding register 1 to 425 | R/W | word |
| AQ 1 to 8 | holding register 513 to 520 | R/W | word |
| AM 1 to 64 | holding register 529 to 592 | R/W | word |

## LOGO! 9

Unverified: no manual in hand. Do not extend the 0BA8 table or connection counts to it. Ask which LOGO! 9 documentation applies.

## Community resources (third-party, not verified by Siemens)

Not Siemens documents and not checked here; read their licences and test on a spare device before relying on them.

- `github.com/brickpool/logo`: an Arduino library, LGPL-3.0 as relayed to this plugin (the repository was not read or checked), that implements the reverse-engineered PG/PC-cable protocol for LOGO! 0BA4, 0BA5 and 0BA6
  (read inputs, outputs and status, run and stop, clock), with the protocol documented in its wiki. It is a possible **read-only monitoring route for a 0BA6, which has no Ethernet**.
  Writing programs or run/stop control through it is an additional risk on a running machine; decide with the user.
- `github.com/Sinclair81/Homebridge-Logo-Platform`: a Homebridge plugin that talks to LOGO! 0BA7 and 0BA8 over the network. It applies only to the networked generations, not to a 0BA6.
