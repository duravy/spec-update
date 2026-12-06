<!-- pdf:base font="Calibri 11pt" -->

<a id="p1"></a>
<!-- p1 -->

## Harbor Point Bank

# Payments Operations and Controls Specification

### Document ID: HPB-OPS-SPEC-014

### Version: 3.2

### Classification: Confidential

### Owner: Head of Payments Operations

<a id="p2"></a>
<!-- p2 -->

# Contents

[Introduction .................................................................................................................................... 3](#p3)

1

[1.1 Purpose .................................................................................................................................. 3](#p3) [1.2 Scope ..................................................................................................................................... 3](#p3) [1.3](#p3)

Document Conventions ......................................................................................................... 3

[1.4](#p3)

References ............................................................................................................................. 3

[2 Roles and Responsibilities .............................................................................................................. 3](#p3)

[2.1 Payments Operations............................................................................................................. 3](#p3) [2.2 Compliance ............................................................................................................................ 3](#p3) [2.3 Treasury ................................................................................................................................. 4](#p4)

[3 Customer Due Diligence ................................................................................................................. 4](#p4)

[3.1 Customer Risk Rating ............................................................................................................. 4](#p4) [3.2 Identity Verification ............................................................................................................... 4](#p4) [3.3 Enhanced Due Diligence ........................................................................................................ 4](#p4) [3.4](#p4)

Periodic Review ..................................................................................................................... 4

[3.5](#p4)

Record Retention ................................................................................................................... 4

[4 Payment Channels and Limits ........................................................................................................ 5](#p5)

[4.1](#p5)

Channel Overview .................................................................................................................. 5

[4.2](#p5)

Transaction Limits .................................................................................................................. 5

[4.3 Limit Exceptions ..................................................................................................................... 5](#p5) [4.4](#p5)

Cut-off Times ......................................................................................................................... 5

[5 Payment Processing........................................................................................................................ 6](#p6)

[5.1](#p6)

Wire Transfers ........................................................................................................................ 6

[5.2 Cheque Imaging ..................................................................................................................... 6](#p6) [5.3](#p6)

Returns and Recalls ................................................................................................................ 6

[6 Monitoring and Screening .............................................................................................................. 6](#p6)

[6.1 Sanctions Screening ............................................................................................................... 6](#p6) [6.2 Transaction Monitoring ......................................................................................................... 6](#p6) [6.3](#p7)

Escalation ............................................................................................................................... 7

[7 Fees ................................................................................................................................................ 7](#p7) [Appendix A Glossary ......................................................................................................................... 8](#p8) [Appendix B Periodic Review Checklist.............................................................................................. 9](#p9) [Appendix C Revision History .......................................................................................................... 10](#p10)

<a id="p3"></a>
<!-- p3 -->

# <span style="color:#1f3a5a">1 Introduction</span>

## <span style="color:#1f3a5a">1.1 Purpose</span>

This specification defines the operational controls, limits and processing rules that Harbor Point Bank ("the Bank") applies to customer payments. It is the authoritative source for Payments Operations, Compliance and Treasury when configuring payment systems and when answering audit requests. Where this specification conflicts with a local procedure, this specification prevails unless the procedure has been approved as an exception by the Head of Payments Operations.

## <span style="color:#1f3a5a">1.2 Scope</span>

This specification applies to all retail and business deposit accounts held at the Bank and to all payment channels listed in [4.1](#p5). It does not apply to correspondent banking relationships, which are governed by the Correspondent Banking Standard (HPB-CB-STD-002).

## <span style="color:#1f3a5a">1.3 Document Conventions</span>

Requirements are identified as REQ-&lt;area>-&lt;number> and use the words MUST, SHOULD and MAY as defined in RFC 2119. Defined terms are capitalised and listed in [Appendix A](#p8). Monetary amounts are in United States dollars (USD) unless stated otherwise.

## <span style="color:#1f3a5a">1.4 References</span>

| ID | Title | Owner |
| --- | --- | --- |
| HPB-AML-POL-001 | Anti-Money Laundering Policy | Compliance |
| HPB-CB-STD-002 | Correspondent Banking Standard | Treasury |
| HPB-REC-POL-004 | Records Management Policy | Operations Risk |
| HPB-FEE-SCH-010 | Published Fee Schedule (customer facing) | Product |
<!-- pdf:table p3.t0 rows="5" cols="3" -->

<span style="color:#44546a">*Table 1: Referenced documents*</span>

# <span style="color:#1f3a5a">2 Roles and Responsibilities</span>

## <span style="color:#1f3a5a">2.1 Payments Operations</span>

Payments Operations owns the day-to-day processing of payments, the configuration of channel limits and the handling of exceptions described in [4.3](#p5).

REQ-ROL-001: Payments Operations MUST review the limit configuration in each payment system at least once per quarter against Section 4.2 and record the result in the control register.

## <span style="color:#1f3a5a">2.2 Compliance</span>

Compliance owns customer due diligence (Section 3) and monitoring and screening (Section 6). Compliance approves any change to risk ratings, review frequencies and alert thresholds.

<a id="p4"></a>
<!-- p4 -->

## <span style="color:#1f3a5a">2.3 Treasury</span>

Treasury approves all transaction limits and fee levels. Treasury approval MUST be recorded before a limit or fee change is deployed to production.

# <span style="color:#1f3a5a">3 Customer Due Diligence</span>

## <span style="color:#1f3a5a">3.1 Customer Risk Rating</span>

Every customer is assigned a risk rating of Low, Medium or High at onboarding. The rating is calculated by the Customer Risk Engine from the customer type, geography, products held and expected activity.

REQ-CDD-001: The risk rating MUST be recalculated whenever a trigger event occurs, including a change of address to a high-risk jurisdiction, a material change in expected activity, or a confirmed sanctions match.

## <span style="color:#1f3a5a">3.2 Identity Verification</span>

Identity is verified using a government-issued photo document and one independent data source. Business customers additionally provide registration documents and identify all beneficial owners holding 25% or more.

## <span style="color:#1f3a5a">3.3 Enhanced Due Diligence</span>

High-risk customers are subject to Enhanced Due Diligence (EDD), which includes source-of-funds evidence, senior management approval at onboarding, and the more frequent periodic review set out in 3.4.

## <span style="color:#1f3a5a">3.4 Periodic Review</span>

REQ-CDD-010: Customer due diligence information MUST be refreshed periodically according to the customer's risk rating. High-risk customers MUST be reviewed every 12 months, Medium-risk customers every 24 months and Low-risk customers every 36 months.

| Risk rating | Review frequency | Reviewer | Evidence required |
| --- | --- | --- | --- |
| High | Every 12 months | Compliance Analyst (EDD) | Full refresh, source of funds |
| Medium | Every 24 months | KYC Operations | Identity and address refresh |
| Low | Every 36 months | KYC Operations | Identity refresh |
<!-- pdf:table p4.t0 rows="4" cols="4" -->

<span style="color:#44546a">*Table 2: Periodic review frequency by risk rating*</span>

Reviewers MUST complete the checklist in [Appendix B](#p9) for every review.

## <span style="color:#1f3a5a">3.5 Record Retention</span>

REQ-CDD-020: Due diligence records MUST be retained for 7 years after the end of the customer relationship. Closed monitoring alerts MUST be retained for 12 months after closure in the alert management system and then archived according to HPB-REC-POL-004.

<a id="p5"></a>
<!-- p5 -->

# <span style="color:#1f3a5a">4 Payment Channels and Limits</span>

## <span style="color:#1f3a5a">4.1 Channel Overview</span>

| Channel | Availability | Settlement | Owner |
| --- | --- | --- | --- |
| Wire transfer | Business days | Same day | Payments Operations |
| ACH | Business days | Next day | Payments Operations |
| Card | 24x7 | Next day | Card Services |
| Cheque | Business days | Two days | Payments Operations |
<!-- pdf:table p5.t0 rows="5" cols="4" -->

<span style="color:#44546a">*Table 3: Supported payment channels*</span>

## <span style="color:#1f3a5a">4.2 Transaction Limits</span>

Limits are set per customer tier and channel. A transaction that exceeds a limit MUST be held for approval and MUST NOT be released automatically.

| Customer tier | Limits (USD) |  |  |
| --- | --- | --- | --- |
| Tier 1 (Retail) | Channel Wire transfer ACH | Daily limit USD 25,000 USD 10,000 | Per-transaction limit USD 10,000 USD 5,000 |
| Tier 2 (Business) | Channel Wire transfer ACH | Daily limit USD 50,000 USD 50,000 | Per-transaction limit USD 25,000 USD 20,000 |
| Tier 3 (Corporate) | Channel Wire transfer ACH | Daily limit USD 500,000 USD 250,000 | Per-transaction limit USD 250,000 USD 100,000 |
<!-- pdf:table p5.t1 rows="4" cols="4" -->

<span style="color:#44546a">*Table 4: Transaction limits by customer tier*</span>

Card limits are managed by Card Services and are outside the scope of this table.

## <span style="color:#1f3a5a">4.3 Limit Exceptions</span>

A request to exceed the limits in 4.2 MUST be approved by two authorised signatories, at least one of whom is from Treasury. Approved exceptions are valid for a single transaction only. REQ-LIM-005: Exceptions above USD 1,000,000 MUST additionally be approved by the Chief Risk Officer.

## <span style="color:#1f3a5a">4.4 Cut-off Times</span>

| Channel | Cut-off | Notes |
| --- | --- | --- |
| Wire transfer | 16:00 | International wires 14:00 |
<!-- pdf:table p5.t2 rows="2" cols="3" -->

<span style="color:#44546a">*Table 5: Daily cut-off times (Eastern Time)*</span>

<a id="p6"></a>
<!-- p6 -->

| Channel | Cut-off | Notes |
| --- | --- | --- |
| ACH | 17:30 | Same-day ACH 13:00 |
| Cheque | 15:00 | Branch deposits |
<!-- pdf:table p6.t0 rows="3" cols="3" -->

# <span style="color:#1f3a5a">5 Payment Processing</span>

## <span style="color:#1f3a5a">5.1 Wire Transfers</span>

Outgoing wires received after the cut-off in [4.4](#p5) are processed on the next business day. Every outgoing wire MUST pass sanctions screening (see Section 6.1) before release. REQ-PRC-001: Wires above USD 100,000 MUST be released under dual control.

## <span style="color:#1f3a5a">5.2 Cheque Imaging</span>

Cheques deposited at branches are imaged at the point of deposit and the image is transmitted for clearing. The original paper cheque is retained for 90 days and then securely destroyed. REQ-PRC-010: Cheque images MUST be retained for 7 years and MUST be retrievable within 2 business days of a customer request.

## <span style="color:#1f3a5a">5.3 Returns and Recalls</span>

Returned wires and ACH entries are credited back to the originating account within one business day of receipt. Returned cheques are handled as described in 5.2.

REQ-PRC-020: A recall request received after settlement MUST be sent to the beneficiary bank within 4 business hours.

# <span style="color:#1f3a5a">6 Monitoring and Screening</span>

## <span style="color:#1f3a5a">6.1 Sanctions Screening</span>

All payments, both incoming and outgoing, are screened against the consolidated sanctions lists. A potential match stops the payment until it is reviewed by Compliance.

## <span style="color:#1f3a5a">6.2 Transaction Monitoring</span>

Transaction monitoring scenarios run nightly. Alert thresholds depend on the customer risk rating assigned in [3.1](#p4); high-risk customers are also subject to the review cycle in [3.4](#p4).

| Scenario | Low / Medium risk | High risk |
| --- | --- | --- |
| Cash structuring | USD 9,000 in 10 days | USD 5,000 in 10 days |
| Rapid movement of funds | USD 50,000 in 5 days | USD 20,000 in 5 days |
| High-risk geography | Any amount | Any amount |
<!-- pdf:table p6.t1 rows="4" cols="3" -->

<span style="color:#44546a">*Table 6: Alert thresholds by scenario*</span>

<a id="p7"></a>
<!-- p7 -->

## <span style="color:#1f3a5a">6.3 Escalation</span>

Alerts that are not resolved within 30 days are escalated to the Head of Financial Crime. Alerts that relate to an approved limit exception (see Section 4.3) are escalated immediately.

# <span style="color:#1f3a5a">7 Fees</span>

Fees are approved by Treasury and published in HPB-FEE-SCH-010. The fees below are the internal configuration values.

| Fee | Amount | Applies to |
| --- | --- | --- |
| Domestic wire fee | USD 25.00 | Per outgoing wire |
| International wire fee | USD 45.00 | Per outgoing wire |
| ACH fee | USD 0.25 | Per entry |
| Stop payment fee | USD 15.00 | Per request |
| Cheque image retrieval fee | USD 5.00 | Per image |
<!-- pdf:table p7.t0 rows="6" cols="3" -->

<span style="color:#44546a">*Table 7: Fee schedule*</span>

<a id="p8"></a>
<!-- p8 -->

# <span style="color:#1f3a5a">Appendix A Glossary</span>

<table>
<tr><td></td><td>Term</td><td></td><td></td><td colspan="2">Definition</td><td></td></tr>
<tr><td></td><td colspan="2">ACH</td><td colspan="4">Automated Clearing House: batch electronic funds transfer network.</td></tr>
<tr><td></td><td colspan="2">Cut-off Time</td><td colspan="4">Latest time a payment is accepted for same-day processing. See Section 4.4.</td></tr>
<tr><td></td><td colspan="2">EDD</td><td colspan="4">Enhanced Due Diligence for high-risk customers.</td></tr>
<tr><td></td><td colspan="2">Recall</td><td colspan="4">Request to return funds after settlement. See Section 5.3.</td></tr>
<tr><td></td><td colspan="2">Tier</td><td colspan="4">Customer segment used to set transaction limits.</td></tr>
<tr><td colspan="2">Wire Transfer</td><td colspan="2">Real-time gross settlement credit transfer.</td></tr>
</table>
<!-- pdf:table p8.t0 rows="7" cols="6" format="html" -->

<span style="color:#44546a">*Table 8: Defined terms*</span>

<a id="p9"></a>
<!-- p9 -->

# <span style="color:#1f3a5a">Appendix B Periodic Review Checklist</span>

The reviewer completes the checklist that matches the customer's risk rating.

<span style="color:#44546a">*Table 9: Review checklist*</span>

Risk rating

Checklist

High

| Step | Check |
| --- | --- |
| 1 | Confirm review is due (every 12 months) |
| 2 | Obtain updated source-of-funds evidence |
| 3 | Senior management sign-off |
<!-- pdf:table p9.t0 rows="4" cols="2" -->

Medium / Low

| Step | Check |
| --- | --- |
| 1 | Confirm review is due (24 or 36 months) |
| 2 | Refresh identity and address |
<!-- pdf:table p9.t1 rows="3" cols="2" -->

<a id="p10"></a>
<!-- p10 -->

# <span style="color:#1f3a5a">Appendix C Revision History</span>

<table>
<tr><td>Version</td><td>Date</td><td></td><td>Author</td><td></td><td></td><td>Change</td><td></td></tr>
<tr><td>3.0</td><td>2025-03-14</td><td colspan="3">Payments Operations</td><td colspan="3">Annual review</td></tr>
<tr><td>3.1</td><td>2025-09-02</td><td colspan="3">Compliance</td><td colspan="3">Updated alert thresholds</td></tr>
<tr><td>3.2</td><td>2026-04-20</td><td colspan="3">Treasury</td><td colspan="3">Tier 3 limits increased</td></tr>
</table>
<!-- pdf:table p10.t0 rows="4" cols="8" format="html" -->

<span style="color:#44546a">*Table 10: Revision history*</span>
