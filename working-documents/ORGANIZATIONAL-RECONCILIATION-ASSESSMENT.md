# Organizational Reconciliation Assessment Template

## 1. Purpose

This document provides a lightweight, non-normative assessment approach for evaluating organizational reconciliation responsibilities when AI-agent execution outcomes cannot be conclusively established from available telemetry.

It complements technical observability and traceability without introducing additional technical conformance requirements.

## 2. Assessment dimensions

### ORA-1: Reconciliation ownership

Determine whether an identifiable organizational function is responsible for investigating and resolving discrepancies.

Evidence indicators:

- Named responsible function or role.
- Documented incident ownership.
- Defined investigation responsibilities.

### ORA-2: Evidence sufficiency

Determine whether available evidence supports a reliable determination of the execution outcome.

Evidence indicators:

- Available execution and authorization records.
- Independent corroborating evidence.
- Explicit identification of evidence gaps and uncertainty.

### ORA-3: Retry and escalation authority

Determine whether authority to authorize retries, suspend execution, or escalate unresolved outcomes is identifiable.

Evidence indicators:

- Defined retry authorization responsibilities.
- Documented escalation procedures.
- Safeguards against unauthorized repeated execution.

### ORA-4: Closure accountability

Determine whether an identifiable function has authority to formally close the reconciliation process.

Evidence indicators:

- Documented closure responsibilities.
- Independent validation where appropriate.
- Explicit treatment of unresolved uncertainty.

## 3. Assessment outcomes

Each dimension is assessed independently using one of three states:

- **Established:** Sufficient evidence confirms the relevant organizational responsibility.
- **Not established:** Available evidence positively demonstrates that the responsibility is absent.
- **Indeterminate:** Available evidence is insufficient, conflicting, or inconclusive.

An indeterminate assessment must not be interpreted as organizational readiness.

## 4. Application to the approval-wait worked example

### Scenario A: Unconfirmed ticket creation

Technical observability indicates that approval was granted, but ticket creation cannot be conclusively established.

The organizational assessment examines:

- Who owns reconciliation?
- What independent evidence confirms or disputes ticket creation?
- Who authorizes a retry or escalation?
- Who formally closes the investigation?

An unconfirmed execution outcome must not automatically authorize a retry.

### Scenario B: Conflicting approval and denial decisions

Technical observability preserves conflicting authorization decisions.

The organizational assessment examines:

- Who investigates the conflicting decisions?
- Who determines whether further execution is authorized?
- What evidence supports reconciliation?
- Who accepts residual uncertainty and closes the case?

Technical conflict detection and organizational reconciliation remain separate responsibilities.

## 5. Suggested assessment record

The assessment record may include:

- Incident or execution reference.
- Assessment scope.
- Available evidence.
- Responsible organizational function.
- Findings for each assessment dimension.
- Identified evidence gaps.
- Corrective or escalation actions.
- Closure decision and supporting evidence.

## 6. Relationship with technical observability

This assessment does not replace execution traces, authorization records, telemetry, or technical outcome classifications.

It provides a complementary governance perspective addressing who is responsible for acting when technical evidence identifies uncertainty or conflicting outcomes.

The proposed approach is informed by the Human and Organizational Readiness for Trusted Agentic AI (HORA-TAI) perspective and is intended for discussion and independent evaluation.

## 7. Proposed next step

Apply this template to the approval-wait worked example as an optional companion assessment and evaluate whether it improves the attribution of reconciliation responsibilities without increasing technical complexity or delaying adoption.
