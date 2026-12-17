# Communication

Sources: **[M]** LOGO! manual 04/2011, A5E03556174-01; **[S]** LOGO! 8 System Manual 06/2023, A5E33039675-AL; **[H]** LOGO!Soft Comfort V8.4 Online Help 06/2023; **[M9]** LOGO! 9 System Manual 04/2026, A5E55100103-AA.

## LOGO! 0BA6

- **No Ethernet.** Communication is by the communication modules **CM EIB/KNX** and **CM AS Interface** ([M] ch. 1, p. 26; §3.2, p. 73, App. E, p. 363) and by modem for
  the PC link ([H] §1.5, p. 25). The 0BA6 PC link is the PC cable or the USB PC cable ([M] App. E, p. 364); the Soft Comfort transfer through the PC cable is "0BA6 and prior only" ([H] §2.8, p. 81).
- The 0BA6/0BA7 manual does not mention Modbus at all and lists S7 communication as new in 0BA7 ([M] preface, p. 4), so 0BA6 has neither.
- To hand a signal to an S7-1200 or any other controller: a LOGO! relay output as a dry contact into the other controller's digital input (see
  [design-patterns.md](design-patterns.md), [outputs-and-safety.md](outputs-and-safety.md)), or replace the base with a 0BA7/0BA8 Ethernet device. Say which, and ask whether Ethernet is wanted.
  A LOGO! 8 base also needs LOGO! 8 expansion modules: "LOGO! 8 device series are incompatible with any previous device series" ([S] preface, p. 8), and the DM8 230R `6ED1055-1FB00-0BA2` listed in the 2023 Soft Comfort help works only with LOGO! 8
  ([S] §2.1.4, p. 37; [H] p. 443; the 0BA6 version is -0BA1, [M] App. E, p. 363). A replacement DM8 230R bought today may be the -0BA2: check the suffix.

## LOGO! 0BA7

- Both 0BA7 base modules (12/24RCE and 230RCE; no other 0BA7 base is listed in [M] preface, p. 4, versions table, ch. 1, p. 24, or App. E, p. 363) have Ethernet and an SD card slot. S7 communication over 10/100 Mbit/s TCP/IP,
  up to eight S7 connections to other SIMATIC devices; one connection to a PC with Soft Comfort V7.0; PC link is Ethernet only ([M] preface, p. 4).
- Network connectors NI1-NI64, NAI1-NAI32, NQ1-NQ64, NAQ1-NAQ16 are available only when configured in Soft Comfort V7.0 and downloaded ([M] preface, p. 5; table note, p. 72).
- Chapters 5 (UDF) and 6 (data log) are 0BA7 only ([M] contents).

## LOGO! 0BA8 (LOGO! 8)

- Every 0BA8 base module has an Ethernet interface ([S] preface, p. 6). Up to 16 TCP/IP S7 or Modbus connections, of which at most eight can be static ([S] §2.1.1, pp. 32-33).
  Siemens recommends the S7 connection where a device supports both ([S] §2.1.1, p. 33).
- **Modbus TCP, server and client, is new in LOGO! 8.FS4** and not in the original 0BA8 revisions ([S] preface, p. 6). Which of the 0BA8 order numbers is FS4 or later:
  [generations-and-hardware.md](generations-and-hardware.md). Check the device's FS number before promising Modbus.
- **Web server** is built into every 0BA8 base module ([S] preface, p. 7, and chapter 5, p. 258).
- **LOGO! 8.3 and later add cloud IoT connections** (AWS through MQTT, [S] preface, p. 5; from 8.4 also Azure, Alibaba and a general MQTT broker connection, [S] preface, p. 4; detail in chapter 6). The revision-by-revision detail is in [S] chapter 6: read it
  before promising a cloud link, and ask for the device's FS number.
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

On 0BA7 and later the digital and analog flags are also among the data a base module shares with S7/Modbus by VM address (27 digital and 16 analog flags on 0BA7, [H] §2.8.5.44, pp. 169-171). That text gives no read or write direction, so whether an S7 partner can write a flag is **unverified**; the validator treats an unwritten `M` or `AM` as a warning on 0BA7 and 0BA8 for that reason ([circuit-spec-format.md](circuit-spec-format.md)).

## LOGO! 9

The LOGO! 9 System Manual 04/2026 ([M9]) is in hand; its limits, flags and network connectors are in [generations-and-hardware.md](generations-and-hardware.md), LOGO! 9. Network connectors: NI1-NI512, NAI1-NAI128, NFAI1-NFAI16, NQ1-NQ480, NAQ1-NAQ128, NFAQ1-NFAQ16, configured in Soft Comfort ([M9] p. 130); "You can configure the LOGO! 9 network only from LOGO!Soft Comfort V9.0 or later versions" ([M9] p. 89). Its Modbus and S7 address tables were not read: do not extend the 0BA8 table above to it.

## Community resources (third-party, not verified by Siemens)

Not Siemens documents and not checked here; read their licences and test on a spare device before relying on them.

- `github.com/brickpool/logo`: an Arduino library, LGPL-3.0 as relayed to this plugin (the repository was not read or checked), that implements the reverse-engineered PG/PC-cable protocol for LOGO! 0BA4, 0BA5 and 0BA6
  (read inputs, outputs and status, run and stop, clock), with the protocol documented in its wiki. It is a possible **read-only monitoring route for a 0BA6, which has no Ethernet**.
  Writing programs or run/stop control through it is an additional risk on a running machine; decide with the user.
- `github.com/Sinclair81/Homebridge-Logo-Platform`: a Homebridge plugin that talks to LOGO! 0BA7 and 0BA8 over the network. It applies only to the networked generations, not to a 0BA6.
