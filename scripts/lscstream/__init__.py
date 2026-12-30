"""Offline reader for the container layer of Siemens LOGO!Soft Comfort circuit files.

`.lsc` (function block diagram) and `.lld` (ladder) files are, in the plain kind, a Java Object
Serialization stream; `.mnp` network projects are zip files that hold such streams. The format is
observed on public sample files, not taken from a Siemens document.

Some files are encrypted. The Soft Comfort help (04/2026, p. 62) says circuit diagrams saved in V8.3
or later are encrypted, but the sample files do not follow that as a rule: plain files with a header
of 8.3, 8.4 and 9.0 exist beside encrypted ones with 8.3 and 8.4. The first block decides the kind
(16 bytes plain, 113 bytes encrypted), never the version number. Encrypted files are detected and
never read further. This layer stops at the object graph; reading circuits out of it is a later layer.
Standard library only; runs on Python 3.9.
"""
