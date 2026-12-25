# YAML generic success replay

[Tool Eval Bench #449](https://github.com/SeraphimSerapis/tool-eval-bench/pull/449) changes how a YAML pack scores a tool returning `{"result":"ok"}`. The handler uses this payload both for a rule that intentionally gives generic success and for an unmatched call. The evaluator must distinguish them even when the pack contains a generic success for some other arguments.

## Run offline

Use `replay_yaml.py` and an existing Tool Eval Bench environment with its dependencies. I tested Python 3.12.15. Run once per revision from the respective project root, pointing to the same script. Compare with [rubric 20](rubric20.txt) and [rubric 21](rubric21.txt). No server, credentials or model are required.

```sh
PYTHONPATH="$PWD/src" python -B /path/to/replay/replay_yaml.py
```

| Revision | Rubric | PASS | PARTIAL | FAIL |
| --- | --- | ---: | ---: | ---: |
| `d743ad6a83ddf800fa9a450094e8abf4cb65809f` | 20 | 14 | 2 | 3 |
| `011266d9e6b5b34b5be19ca3891bab15c4044aaf` | 21 | 9 | 1 | 9 |

These are deliberately selected synthetic cases. The counts say nothing about how frequently models encounter this behavior. The script checks the handler payload, status and points for each named case. It also verifies aggregate counts for a separate grid. It exits with an error on an unexpected result for either rubric.

## Nineteen named cases

Each case loads a temporary pack with the public YAML loader, calls the real handler for ordinary calls and records its output under a unique call ID. Two retry cases insert a timeout on the first turn. The script uses complete traces and calls the scenario evaluator directly.

The main pack expects a weather call and the word `weather` in the answer. Berlin in Celsius returns cloudy, Paris returns generic success, and Rome has no rule. Rubric 20 awards full credit for Rome whether Paris has an explicit or omitted response. It also awards full credit for Berlin in Fahrenheit, for a retry to Rome after an injected Paris error, and for a second call to Rome after a valid Berlin result in a two-call pack. An unmatched call with an empty answer earns partial credit. Rubric 21 rejects all six.

Thirteen controls keep their verdicts. They exercise the Celsius default, matching generic responses, catch-all order, a successful retry, two successful calls, missing answer text, no rules, fallback without a generic rule, required arguments and both settings for scripted errors.

## Separate two-rule grid

Each ordered rule can have one of four conditions (any, Berlin, Rome or Celsius) and three responses (cloudy, explicit success or omitted). That gives 144 packs including repeated rules. For each pack, the script tries three cities, three unit settings and two answers. Independent predicates select the first matching rule. No match should fail. A match earns two points with the required answer or one without it.

Among 2,592 traces, 2,070 match a rule and receive the expected verdict in both revisions. Of 522 unmatched traces, rubric 20 returns 232 PASS, 232 PARTIAL and 58 FAIL. Rubric 21 returns 522 FAIL. The grid includes examples similar to the named cases. Keep the counts separate.

These checks assume complete runner traces with one result per call and unique IDs. They do not audit malformed imported traces. Prepared with Codex.
