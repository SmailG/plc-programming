"""Offline reader for the container layer of Siemens LOGO!Soft Comfort circuit files.

`.lsc` (function block diagram) and `.lld` (ladder) files saved by Soft Comfort V7.0 to V8.2 are a
Java Object Serialization stream; `.mnp` network projects are zip files that hold such streams.
The format is observed on public sample files, not taken from a Siemens document. Files saved by V8.3
or later are encrypted (Soft Comfort help 04/2026, p. 62); this package detects them and never
tries to read them. This layer stops at the object graph; reading circuits out of it is a later layer.
Standard library only; runs on Python 3.9.
"""
