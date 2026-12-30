---
type: llm
---

PASS if the answer explains (1) that the M262 OPC UA server restarts on every download, online change and reset, so the client loses its session/subscriptions and must reconnect (recommending robust reconnect/resubscribe on the SCADA side), and (2) at least one real cause for the missing symbol: the variable is not compiled because nothing uses it (use it in code or add linkalways), code was not generated again after the tick, the user has no right to the symbol, or the client did not reconnect and browse again after the restart. Advising a full download if the symbol still does not appear is correct too.
FAIL if it blames the network/firewall for (1) without mentioning the server restart, or gives no cause for (2).
