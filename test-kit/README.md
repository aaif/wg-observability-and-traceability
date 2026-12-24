# Trace-model test kit

This kit holds sample records, expected answers and a runner for the checks in [issue #42](https://github.com/aaif/wg-observability-and-traceability/issues/42). Each case is an OTLP/JSON trace export plus the answer a correct reader derives from it. Any OTel tooling can read the records, and no new runtime or backend is needed. Every check here is deterministic; live integration tests belong in a separately labeled job.

## Run it

```sh
pip install -r test-kit/requirements.txt
python3 test-kit/run.py                              # every case answers as expected
python3 test-kit/run.py --reader naive --expect-fail # a reader that trusts the producer fails
python3 test-kit/generate.py --check                 # the fixtures match a rebuild from the seed
python3 test-kit/test_attribute_values.py            # double and array attributes decode; other kinds are refused
python3 test-kit/test_discovery.py                   # a new wrong case is found; a misplaced fixture is refused
python3 test-kit/test_interrupted_pair.py            # the interrupted pair differs only by the release, in any order
```

## Cases

The records follow the support workflow in the execution plan. The agent proposes creating a ticket as action P1, and the action executes. An independently instrumented test service records the creation and signs a receipt. [mapping.md](mapping.md) declares the R1, R5 and R6 link methods used by these records. [crosswalk.md](crosswalk.md) maps the evidence grades in these cases onto the E0-E4 ladder in issue #37 and the Agent Action Capsule fields.

| Case | What a correct reader answers |
| --- | --- |
| effects-receipt-delivered-twice | The same receipt arrives twice, and the reader reports one confirmed ticket by correlation. This case does not ask for a signature verdict. |
| effects-receipt-missing | No receipt arrives, so the effect is unconfirmed, which is different from "not created". |
| effects-ticket-id-changed | One receipt names `T-2088`. A count or receipt ID alone cannot answer the ticket-ID question. |
| effects-action-id-reused-in-another-scope | Both tenants reuse action `P1` and receipt `R-9`. Only the receipt in the queried tenant confirms its ticket. |
| evidence-grade-pair-verifies | The service receipt correlates to the action, and its signature verifies against the service's key. |
| evidence-grade-pair-fails | The service receipt still correlates to the action, but its signature fails. Correlation does not turn that signature into verified evidence. |
| interrupted-cancel-acknowledged | The caller's cancellation is acknowledged, but the worker controller records no release, so the slot's release is unconfirmed. |
| interrupted-slot-released | The same records plus the controller's release of slot `W-3` and job `J-2` acquiring it, all out of order. The release is confirmed and `J-2` reused the slot. |

The two evidence-grade cases, `evidence-grade-pair-verifies` and `evidence-grade-pair-fails`, are the fixture pair from section 3.3 of the MCP boundary deep dive. A consumer does not report a property it has not re-derived from the record and from the external party that property names. Both records carry the agent's own claim that the effect was externally verified. A reader that repeats that claim cannot tell them apart. The expected answer keeps effect correlation and `receipt_signature_verified` separate.

The interrupted pair asks whether a cancelled job gave its worker slot back. Girish P Mallya raised it in PR #57. In both cases the agent starts job `J-1` for action P1, cancels it and records `cancel.status=acknowledged`, and an independently instrumented worker controller records `J-1` acquiring slot `W-3`. Only `interrupted-slot-released` adds the controller's release of `W-3` and job `J-2` acquiring it. "The caller acknowledged the cancellation" and "the slot was released" are two facts: the first is the caller's record, the second the controller's. A reader that merges them reports a cleanup nobody recorded. The released case lists its blocks and spans out of time order, so the order cannot carry the answer; `test_interrupted_pair.py` checks every ordering of both cases.

## Which document each answer follows

Each case carries `basis.json`, which names its checks and their source, so a reader can decide whether a case is in scope without opening `expected.json`. The effects cases follow [issue #42](https://github.com/aaif/wg-observability-and-traceability/issues/42) and section 6 of the shared contract draft (#51, v0.7-draft). The evidence-grade pair also checks signatures under section 3.3 of the MCP boundary deep dive (#32). A reader built only to v0.7 can answer effect correlation in the pair, but not signature validity. The runner refuses to run a case with no usable `basis.json`.

`evaluation_context` in `basis.json` supplies the action, service and tenant to query. The runner derives its answer before opening `expected.json`; expected fields never select the query. In the interrupted pair, `cancellation` and `slot_release` follow the same section 6: the slot release is an external effect the controller observes, and a missing release is unknown, not a release. `slot_reused_by` and its timing rule are a kit rule beyond v0.7. The reader compares two start times from the same controller and reports another job's acquire as reuse only when it starts strictly after the release (the earliest one, if the release arrives twice). Without an observed release, an observed later acquire is not reported as reuse. An acquire that overlaps `J-1`'s hold is not reported as a conflict; that is a known limit of the kit. The scope case follows identity rule 4 of the same contract. Its `tenant.id` resource attribute is a fixture choice for the scope representation the draft leaves open.

## Signing input

The test service signs five receipt fields: `action_id`, `created_at`, `receipt_id`, `service` and `ticket_id`. Each comes from the receipt span attribute of the same name with the `receipt.` prefix removed, except `receipt_id`, which comes from `receipt.id`. The signing input is those five fields serialized as one JSON object with the keys in ascending order, no whitespace between tokens, and ASCII escapes for any non-ASCII character, encoded as UTF-8. For receipt R-7 in `evidence-grade-pair-verifies` the input is these 126 bytes:

```
{"action_id":"P1","created_at":"2026-09-21T15:00:00Z","receipt_id":"R-7","service":"test-ticket-service","ticket_id":"T-1042"}
```

The signature is Ed25519 over those bytes, carried in `receipt.signature` as standard base64 with padding. The verification key is `trust/test-ticket-service.pub.pem`, a PEM-encoded SubjectPublicKeyInfo holding a raw 32-byte Ed25519 public key. In `evidence-grade-pair-fails` the service signed `"ticket_id":"T-9999"` while the span reports `T-1042`, so the signature does not verify against the input the span describes.

## Readers

The reference reader joins the service receipts to the action using mapping.md, then checks signatures only where `basis.json` asks for it. For the interrupted pair it reports the caller's acknowledgment and the controller's release separately. The naive reader counts receipt spans and repeats the agent's claim. CI requires the naive reader to fail each case listed as discriminating in run.py, because a case it passes separates nothing.

### Current qualification

The current kit has eight known-answer cases. The reference reader matches every expected action, effect and ticket answer, including the distinction between an unknown ticket list (`null`) and an empty list (`[]`). The naive reader fails every declared discriminating case. Fixture regeneration checks that the recorded inputs and answers match their source. Run every check in the commands above.

The valid and invalid signature cases remain separate from effect correlation. Both receipts correlate, while only one signature verifies under the synthetic service key. That signature does not authenticate tenant metadata or establish a real target effect. The reused-action case checks tenant scope; the changed-ticket case checks the exact ticket ID.

These checks exercise the declared R1/R5/R6 mapping with known expectations. They do not establish blind evaluation, complete relationship coverage or production behavior. Runtime exports and relationship cases remain open for Task 7. WG acceptance and hosted CI execution are separate from local qualification.

## Fixtures

The generate.py script rebuilds each fixture from a published seed, and the key it derives signs synthetic receipts only. Ed25519 signatures are deterministic, so a rebuild is byte-identical, and CI checks that. Attribute names are illustrative fixture identities, not proposed OTel attribute names.

## Contributing a case

Copy `TEMPLATE/mapping.md` to `contributions/<name>/mapping.md` and fill it in. That directory holds mappings only. Put each executable example (`records.otlp.json`, `expected.json`, `basis.json`) in `cases/<name>-<case>/` and check it with `python3 test-kit/run.py`; the runner discovers every directory under `cases/`, and it refuses to run if a fixture file sits under `contributions/`. `python3 test-kit/test_discovery.py` shows both behaviours: a newly added wrong case is discovered and fails, and a misplaced fixture is refused. Cases for continuity, calls and retries, and approvals follow the shared contract in [issue #41](https://github.com/aaif/wg-observability-and-traceability/issues/41). The effects cases need only the effect and its receipt; the interrupted pair needs only the cancellation record and the controller's slot records.
