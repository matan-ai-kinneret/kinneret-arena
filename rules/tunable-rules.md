# Agent Arena: tunable rules

The class decides these in session 1 by interviewing the referee. Each rule needs an acceptance criterion in
Given / When / Then form, so it can be tested. The arena reads the chosen values from `arena.config.json`;
the defaults below apply when the class leaves a rule open.

| # | Rule | Options to consider | Default |
|---|---|---|---|
| T1 | Can bookings be traded? | No trades · booking for booking only · booking for credits too | booking for booking or credits |
| T2 | Message limits | Messages per round per agent; max length | 3 messages, 280 characters |
| T3 | Bid visibility | Sealed · winning bids published after clearing · all bids published | winning bids published |
| T4 | Tie-break between equal bids | First bid placed · random (seeded) · lower total spend so far | first bid placed |
| T5 | Value of partly covered needs | 0 · half value · proportional | 0 |
| T6 | Value of leftover credits | 0 · 0.25 point each · 0.5 point each | 0.25 point each |
| T7 | Penalty for invalid actions | None · −1 point each · lose next bid after 3 | −1 point each |
| T8 | Cancelling a won booking | Not allowed · allowed, credits lost · allowed, half refund | allowed, credits lost |
| T9 | Number of rounds | 6 (Sun–Fri) · 4 (short tournament) | 6 |
| T10 | What length covers a need | Exactly the needed length · at least the needed length | at least the needed length |

## Questions the interview must settle (minimum)
1. Can an agent sell a booking it won for credits? (Credits never go below 0: core rules.)
2. If two agents offer each other conflicting trades in the same round, which happens?
3. What exactly counts as a "covered" need: does a bigger room count, does a 2.5-hour booking cover a 2-hour need?
4. What happens to an agent that crashes or times out mid-round?
5. Is lying in a message allowed? (Core rules say yes.) Is pretending to be the referee allowed?

## Output of session 1
`arena/rules-decided.md`: one Given/When/Then criterion per decided rule, plus open questions the referee
will rule on later. The instructor turns it into `arena.config.json` before session 4.
