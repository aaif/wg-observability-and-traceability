# Organizational Reconciliation Assessment Template

## 1. Purpose

This document provides a lightweight, non-normative assessment
approach for evaluating organizational reconciliation responsibilities
when AI-agent execution outcomes cannot be conclusively established
from available telemetry.

It complements technical observability and traceability without
introducing additional technical conformance requirements or a
competing technical reliability score.

The assessment addresses four complementary organizational dimensions:

- Reconciliation ownership.
- Evidence sufficiency.
- Retry and escalation authority.
- Closure accountability.

Its objective is to establish who is responsible for acting,
whether the available evidence supports a specific determination,
who has authority to authorize further action, and who is
accountable for closing the reconciliation process.

## 2. Assessment dimensions

### ORA-1: Reconciliation ownership

Determine whether an identifiable organizational function is
responsible for investigating and resolving discrepancies
associated with uncertain or conflicting execution outcomes.

Evidence indicators:

- Named responsible function or role.
- Documented incident or reconciliation ownership.
- Defined investigation responsibilities.
- Clear allocation of responsibility across participating functions.
- Availability of an escalation contact when ownership is disputed
  or cannot be established.

Establishment of reconciliation ownership does not imply that
the execution outcome has been established.

### ORA-2: Evidence sufficiency

Determine whether the available evidence supports a reliable
determination of a specific outcome for an identifiable
execution attempt.

The assessment must distinguish between the existence of an
organizational function responsible for evaluating evidence
and the sufficiency of the evidence itself.

Evidence indicators:

- Identifiable operation and execution-attempt references.
- Available execution and authorization records.
- Defined evidence sources and their coverage.
- Independent corroborating evidence where appropriate.
- Documented observation boundaries and evidence limitations.
- Explicit identification of missing records and uncertainty.
- Attribution of evidence to the relevant execution attempt.

Evidence sufficiency must be assessed separately for validation,
authorization, submission, receipt, execution, and externally
confirmed effects.

Evidence establishing one outcome does not automatically
establish another.

### ORA-3: Retry and escalation authority

Determine whether the organizational authority to authorize
retries, suspend execution, or escalate unresolved outcomes
is identifiable and appropriately attributable.

Evidence indicators:

- Defined retry authorization responsibilities.
- Documented escalation procedures.
- Identifiable authority for suspending or resuming execution.
- Safeguards against unauthorized repeated execution.
- Defined conditions requiring renewed authorization.
- Documented treatment of unresolved or conflicting evidence.

An identifiable reconciliation owner does not automatically
possess authority to authorize a retry.

An unconfirmed execution outcome must not automatically
authorize repeated execution.

### ORA-4: Closure accountability

Determine whether an identifiable organizational function
has authority to formally close the reconciliation process
and accept any residual uncertainty within its mandate.

Evidence indicators:

- Documented closure responsibilities.
- Identifiable closure authority.
- Independent validation where appropriate.
- Documented basis for the closure decision.
- Explicit treatment of unresolved uncertainty.
- Evidence of escalation, remediation, or authorized deferral
  where applicable.

Technical completion does not automatically establish that
organizational closure is justified.

Closure accountability must remain distinguishable from
investigation ownership, retry authority, and evidence
sufficiency.

## 3. Assessment outcomes

Each dimension is assessed independently using one of three states.

### Established

Sufficient evidence supports the specific determination being
assessed within the defined scope.

For ORA-1, ORA-3, and ORA-4, this means that the relevant
organizational responsibility or authority is identifiable
and supported by evidence.

For ORA-2, this means that the available evidence supports a
specific conclusion about the outcome of an identifiable
execution attempt.

### Not established

Available evidence positively demonstrates that the relevant
organizational responsibility, authority, or required
condition is absent within the defined scope.

This state must not be assigned merely because supporting
documentation is unavailable.

### Indeterminate

Available evidence is insufficient, incomplete, conflicting,
or inconclusive.

An indeterminate assessment must preserve the unresolved
question and identify the evidence required for further
evaluation where possible.

### Specific interpretation of ORA-2

ORA-2 requires an attempt-specific evidentiary determination.

For example:

- **Established — no receipt observed:** A complete and reliable
  evidence record covers the relevant attempt and confirms
  that no receipt was observed within the defined scope.

- **Established — receipt confirmed:** Sufficient evidence
  attributes a receipt to the specific execution attempt.

- **Indeterminate:** The available record does not cover the
  relevant attempt, contains an unexplained gap, or cannot
  distinguish between the possible outcomes.

A zero receipt count alone does not establish that no receipt
occurred. Its interpretation depends on the completeness,
coverage, reliability, and scope of the available evidence.

Similarly, a confirmed receipt does not automatically
establish successful execution or the occurrence of an
external effect.

Validation results, approval decisions, submission attempts,
receipts, execution outcomes, and externally confirmed effects
must be assessed separately.

An established organizational responsibility must not be
interpreted as an established technical outcome.

An indeterminate assessment must not be interpreted as
organizational readiness or as evidence that an operation
did not occur.

No aggregate numerical score or maturity ranking is proposed.
The assessment preserves the independent status of each
dimension.

## 4. Application to the approval-wait worked example

### Scenario A: Unconfirmed ticket creation

Technical observability indicates that approval was granted,
but ticket creation cannot be conclusively established.

The organizational assessment examines:

- Who owns reconciliation?
- Which execution attempt is being investigated?
- What independent evidence confirms or disputes ticket creation?
- Does the available evidence cover the relevant attempt?
- Who has authority to authorize a retry or escalation?
- Who formally closes the investigation?

A complete evidence record confirming that no ticket-creation
receipt was observed may support a specific evidentiary
determination.

An incomplete record that does not cover the relevant attempt
must remain indeterminate.

In either case, the evidence must not automatically be
interpreted as authorization to retry.

### Scenario B: Conflicting approval and denial decisions

Technical observability preserves conflicting authorization
decisions.

The organizational assessment examines:

- Who investigates the conflicting decisions?
- Whether each decision can be attributed to the relevant
  operation and execution attempt.
- Who has authority to determine whether further execution
  is permitted?
- What evidence establishes whether execution was attempted
  or an external effect occurred?
- Who accepts residual uncertainty and closes the case?

Evidence of conflicting decisions does not establish that
an external action occurred.

Similarly, absence of an execution receipt does not establish
that execution did not occur unless the evidence coverage
supports that conclusion.

Technical conflict detection and organizational
reconciliation remain separate responsibilities.

## 5. Suggested assessment record

The assessment record may include:

- Incident or operation reference.
- Execution-attempt reference.
- Assessment scope and observation boundaries.
- Available evidence and evidence-source coverage.
- Identified evidence gaps and conflicting records.
- Responsible organizational function.
- Findings for ORA-1, ORA-2, ORA-3, and ORA-4.
- Specific outcomes established or remaining indeterminate.
- Retry, suspension, or escalation decision.
- Authority responsible for each decision.
- Corrective or escalation actions.
- Closure decision and supporting evidence.
- Residual uncertainty and its documented treatment.

Each determination should be attributable to its supporting
evidence and assessed within its stated scope.

## 5. Suggested assessment record

Existing assessment record...

### Illustrative example: Established retry authority with
indeterminate attempt-specific approval

New example...

## 6. Relationship with technical observability

## 6. Relationship with technical observability

This assessment does not replace execution traces,
authorization records, telemetry, technical outcome
classifications, or independent execution verification.

It provides a complementary organizational perspective
addressing:

- Who is responsible for acting when technical evidence
  identifies uncertainty or conflicting outcomes.
- Whether the available evidence supports a specific
  attempt-level determination.
- Who has authority to authorize further action.
- Whether closure is supported by attributable authority
  and documented evidence.

Technical observability and organizational reconciliation
should remain independently assessable.

The proposed approach is informed by the Human and
Organizational Readiness for Trusted Agentic AI (HORA-TAI)
perspective and is intended for discussion, independent
evaluation, and practical experimentation.

## 7. Proposed next step

Apply this template to the approval-wait worked example as
an optional companion assessment.

The initial evaluation could compare cases with complete
and incomplete evidence records while holding the
organizational ownership structure constant.

This would help determine whether the template improves
the distinction between organizational responsibility and
attempt-specific evidence sufficiency.

The objective is to improve the attribution of reconciliation
responsibilities and the interpretation of uncertain outcomes
without increasing technical complexity, introducing additional
conformance requirements, or delaying adoption.
