## Harbor Point Bank

## Payments Operations and Controls Specification

Document ID: HPB-OPS-SPEC-014 Version: 3.2 Classification: Confidential Owner: Head of Payments Operations

## Contents

1 Introduction .................................................................................................................................... 3

1.1

Purpose .................................................................................................................................. 3

1.2

Scope ..................................................................................................................................... 3

1.3 Document Conventions ......................................................................................................... 3

1.4 References ............................................................................................................................. 3

2 Roles and Responsibilities .............................................................................................................. 3

2.1

Payments Operations............................................................................................................. 3

2.2 Compliance ............................................................................................................................ 3

2.3

Treasury ................................................................................................................................. 4

3 Customer Due Diligence ................................................................................................................. 4

3.1 Customer Risk Rating ............................................................................................................. 4

3.2

Identity Verification ............................................................................................................... 4

3.3

Enhanced Due Diligence ........................................................................................................ 4

3.4

Periodic Review ..................................................................................................................... 4

3.5 Record Retention ................................................................................................................... 4

4 Payment Channels and Limits ........................................................................................................ 5

4.1 Channel Overview .................................................................................................................. 5

4.2

Transaction Limits .................................................................................................................. 5

4.3

Limit Exceptions ..................................................................................................................... 5

4.4 Cut-off Times ......................................................................................................................... 5

5 Payment Processing........................................................................................................................ 6

5.1 Wire Transfers ........................................................................................................................ 6

5.2 Cheque Imaging ..................................................................................................................... 6

5.3 Returns and Recalls ................................................................................................................ 6

6 Monitoring and Screening .............................................................................................................. 6

6.1

Sanctions Screening ............................................................................................................... 6

6.2

Transaction Monitoring ......................................................................................................... 6

6.3

Escalation ............................................................................................................................... 7

7 Fees ................................................................................................................................................ 7

Appendix A Glossary ......................................................................................................................... 8

Appendix B Periodic Review Checklist.............................................................................................. 9

Appendix C Revision History .......................................................................................................... 10

## 1 Introduction

## 1.1 Purpose

This specification defines the operational controls, limits and processing rules that Harbor Point Bank ("the Bank") applies to customer payments. It is the authoritative source for Payments Operations, Compliance and Treasury when configuring payment systems and when answering audit requests.

Where this specification conflicts with a local procedure, this specification prevails unless the procedure has been approved as an exception by the Head of Payments Operations.

## 1.2 Scope

This specification applies to all retail and business deposit accounts held at the Bank and to all payment channels listed in 4.1. It does not apply to correspondent banking relationships, which are governed by the Correspondent Banking Standard (HPB-CB-STD-002).

## 1.3 Document Conventions

Requirements are identified as REQ-&lt;area&gt;-&lt;number&gt; and use the words MUST, SHOULD and MAY as defined in RFC 2119. Defined terms are capitalised and listed in Appendix A. Monetary amounts are in United States dollars (USD) unless stated otherwise.

## 1.4 References

Table 1: Referenced documents

| ID              | Title                                    | Owner           |
|-----------------|------------------------------------------|-----------------|
| HPB-AML-POL-001 | Anti-Money Laundering Policy             | Compliance      |
| HPB-CB-STD-002  | Correspondent Banking Standard           | Treasury        |
| HPB-REC-POL-004 | Records Management Policy                | Operations Risk |
| HPB-FEE-SCH-010 | Published Fee Schedule (customer facing) | Product         |

## 2 Roles and Responsibilities

## 2.1 Payments Operations

Payments Operations owns the day-to-day processing of payments, the configuration of channel limits and the handling of exceptions described in 4.3.

REQ-ROL-001: Payments Operations MUST review the limit configuration in each payment system at least once per quarter against Section 4.2 and record the result in the control register.

## 2.2 Compliance

Compliance owns customer due diligence (Section 3) and monitoring and screening (Section 6). Compliance approves any change to risk ratings, review frequencies and alert thresholds.

## 2.3 Treasury

Treasury approves all transaction limits and fee levels. Treasury approval MUST be recorded before a limit or fee change is deployed to production.

## 3 Customer Due Diligence

## 3.1 Customer Risk Rating

Every customer is assigned a risk rating of Low, Medium or High at onboarding. The rating is calculated by the Customer Risk Engine from the customer type, geography, products held and expected activity.

REQ-CDD-001: The risk rating MUST be recalculated whenever a trigger event occurs, including a change of address to a high-risk jurisdiction, a material change in expected activity, or a confirmed sanctions match.

## 3.2 Identity Verification

Identity is verified using a government-issued photo document and one independent data source. Business customers additionally provide registration documents and identify all beneficial owners holding 25% or more.

## 3.3 Enhanced Due Diligence

High-risk customers are subject to Enhanced Due Diligence (EDD), which includes source-of-funds evidence, senior management approval at onboarding, and the more frequent periodic review set out in 3.4.

## 3.4 Periodic Review

REQ-CDD-010: Customer due diligence information MUST be refreshed periodically according to the customer's risk rating. High-risk customers MUST be reviewed every 12 months, Medium-risk customers every 24 months and Low-risk customers every 36 months.

Table 2: Periodic review frequency by risk rating

| Risk rating   | Review frequency   | Reviewer                 | Evidence required             |
|---------------|--------------------|--------------------------|-------------------------------|
| High          | Every 12 months    | Compliance Analyst (EDD) | Full refresh, source of funds |
| Medium        | Every 24 months    | KYC Operations           | Identity and address refresh  |
| Low           | Every 36 months    | KYC Operations           | Identity refresh              |

Reviewers MUST complete the checklist in Appendix B for every review.

## 3.5 Record Retention

REQ-CDD-020: Due diligence records MUST be retained for 7 years after the end of the customer relationship. Closed monitoring alerts MUST be retained for 12 months after closure in the alert management system and then archived according to HPB-REC-POL-004.

## 4 Payment Channels and Limits

## 4.1 Channel Overview

Table 3: Supported payment channels

| Channel       | Availability   | Settlement   | Owner               |
|---------------|----------------|--------------|---------------------|
| Wire transfer | Business days  | Same day     | Payments Operations |
| ACH           | Business days  | Next day     | Payments Operations |
| Card          | 24x7           | Next day     | Card Services       |
| Cheque        | Business days  | Two days     | Payments Operations |

## 4.2 Transaction Limits

Limits are set per customer tier and channel. A transaction that exceeds a limit MUST be held for approval and MUST NOT be released automatically.

Table 4: Transaction limits by customer tier

| Customer tier      | Limits (USD)   | Limits (USD)   | Limits (USD)                      | Limits (USD)                      | Limits (USD)          |
|--------------------|----------------|----------------|-----------------------------------|-----------------------------------|-----------------------|
| Tier 1 (Retail)    |                | Channel        | Daily limit Per-transaction limit | Daily limit Per-transaction limit |                       |
|                    |                | Wire transfer  | USD 25,000 USD 10,000             | USD 25,000 USD 10,000             |                       |
|                    |                | ACH            | USD 10,000 USD 5,000              | USD 10,000 USD 5,000              |                       |
| Tier 2 (Business)  |                | Channel        | Channel                           | Daily limit                       | Per-transaction limit |
|                    |                | Wire transfer  | Wire transfer                     | USD 50,000                        | USD 25,000            |
|                    |                | ACH            | ACH                               | USD 50,000                        | USD 20,000            |
| Tier 3 (Corporate) |                | Channel        | Channel                           | Daily limit                       | Per-transaction limit |
|                    |                | Wire transfer  | Wire transfer                     | USD 500,000                       | USD 250,000           |
|                    |                | ACH            | ACH                               | USD 250,000                       | USD 100,000           |

Card limits are managed by Card Services and are outside the scope of this table.

## 4.3 Limit Exceptions

A request to exceed the limits in 4.2 MUST be approved by two authorised signatories, at least one of whom is from Treasury. Approved exceptions are valid for a single transaction only.

REQ-LIM-005: Exceptions above USD 1,000,000 MUST additionally be approved by the Chief Risk Officer.

## 4.4 Cut-off Times

Table 5: Daily cut-off times (Eastern Time)

| Channel       | Cut-off   | Notes                     |
|---------------|-----------|---------------------------|
| Wire transfer | 16:00     | International wires 14:00 |

| Channel   | Cut-off   | Notes              |
|-----------|-----------|--------------------|
| ACH       | 17:30     | Same-day ACH 13:00 |
| Cheque    | 15:00     | Branch deposits    |

## 5 Payment Processing

## 5.1 Wire Transfers

Outgoing wires received after the cut-off in 4.4 are processed on the next business day. Every outgoing wire MUST pass sanctions screening (see Section 6.1) before release.

REQ-PRC-001: Wires above USD 100,000 MUST be released under dual control.

## 5.2 Cheque Imaging

Cheques deposited at branches are imaged at the point of deposit and the image is transmitted for clearing. The original paper cheque is retained for 90 days and then securely destroyed.

REQ-PRC-010: Cheque images MUST be retained for 7 years and MUST be retrievable within 2 business days of a customer request.

## 5.3 Returns and Recalls

Returned wires and ACH entries are credited back to the originating account within one business day of receipt. Returned cheques are handled as described in 5.2.

REQ-PRC-020: A recall request received after settlement MUST be sent to the beneficiary bank within 4 business hours.

## 6 Monitoring and Screening

## 6.1 Sanctions Screening

All payments, both incoming and outgoing, are screened against the consolidated sanctions lists. A potential match stops the payment until it is reviewed by Compliance.

## 6.2 Transaction Monitoring

Transaction monitoring scenarios run nightly. Alert thresholds depend on the customer risk rating assigned in 3.1; high-risk customers are also subject to the review cycle in 3.4.

Table 6: Alert thresholds by scenario

| Scenario                | Low / Medium risk    | High risk            |
|-------------------------|----------------------|----------------------|
| Cash structuring        | USD 9,000 in 10 days | USD 5,000 in 10 days |
| Rapid movement of funds | USD 50,000 in 5 days | USD 20,000 in 5 days |
| High-risk geography     | Any amount           | Any amount           |

## 6.3 Escalation

Alerts that are not resolved within 30 days are escalated to the Head of Financial Crime. Alerts that relate to an approved limit exception (see Section 4.3) are escalated immediately.

## 7 Fees

Fees are approved by Treasury and published in HPB-FEE-SCH-010. The fees below are the internal configuration values.

Table 7: Fee schedule

| Fee                        | Amount    | Applies to        |
|----------------------------|-----------|-------------------|
| Domestic wire fee          | USD 25.00 | Per outgoing wire |
| International wire fee     | USD 45.00 | Per outgoing wire |
| ACH fee                    | USD 0.25  | Per entry         |
| Stop payment fee           | USD 15.00 | Per request       |
| Cheque image retrieval fee | USD 5.00  | Per image         |

## Appendix A Glossary

Table 8: Defined terms

| Term          | Definition                                                                  |
|---------------|-----------------------------------------------------------------------------|
| ACH           | Automated Clearing House: batch electronic funds transfer network.          |
| Cut-off Time  | Latest time a payment is accepted for same-day processing. See Section 4.4. |
| EDD           | Enhanced Due Diligence for high-risk customers.                             |
| Recall        | Request to return funds after settlement. See Section 5.3.                  |
| Tier          | Customer segment used to set transaction limits.                            |
| Wire Transfer | Real-time gross settlement credit transfer.                                 |

## Appendix B Periodic Review Checklist

The reviewer completes the checklist that matches the customer's risk rating.

Table 9: Review checklist

| Risk rating   | Checklist   | Checklist                                |
|---------------|-------------|------------------------------------------|
| High          | Step 1 2    | Check                                    |
| High          |             | Confirm review is due (every 12 months)  |
| High          |             | Obtain updated source- of-funds evidence |
| High          | 3           | Senior management sign-off               |
| Medium / Low  | Step        | Check                                    |
| Medium / Low  | 1           | Confirm review is due (24 or 36 months)  |
| Medium / Low  | 2           | Refresh identity and address             |

## Appendix C Revision History

Table 10: Revision history

|   Version | Date       | Author              | Change                   |
|-----------|------------|---------------------|--------------------------|
|       3.0 | 2025-03-14 | Payments Operations | Annual review            |
|       3.1 | 2025-09-02 | Compliance          | Updated alert thresholds |
|       3.2 | 2026-04-20 | Treasury            | Tier 3 limits increased  |