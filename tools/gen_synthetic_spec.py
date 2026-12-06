"""Generate a synthetic banking specification (DOCX + PDF) and the SME ground truth for each change request.

The document is described once as data (`base_model()`). Each change request is a pure transform of that data
(`CR_TRANSFORMS`), so the expected outputs are rendered independently of any amendment engine.
Rendering uses real Microsoft Word via COM, so numbering, REF fields, bookmarks, TOC and nested tables are genuine.

Usage:  python tools/gen_synthetic_spec.py [out_dir]     (default: samples/synthetic)
"""
from __future__ import annotations

import copy
import string
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------- model


@dataclass
class Ref:          # real Word cross-reference: REF field to the heading's bookmark (Ctrl+click works)
    key: str


@dataclass
class Lit:          # literal number typed as plain text, e.g. "see Section 4.3"
    key: str


Seg = str | Ref | Lit


@dataclass
class H:            # numbered heading, level 1..3
    level: int
    text: str
    key: str


@dataclass
class AH:           # appendix heading ("Appendix A: ...")
    text: str
    key: str


@dataclass
class P:
    segs: list[Seg]
    id: str | None = None
    style: str = "Normal"


@dataclass
class NT:           # nested table inside a cell
    rows: list[list[str]]


Cell = str | NT


@dataclass
class T:
    caption: str
    rows: list[list[Cell]]     # first row is the header
    id: str | None = None
    widths: list[float] | None = None


Block = H | AH | P | T


def p(*segs: Seg, id: str | None = None) -> P:
    return P(list(segs), id=id)


def base_model() -> list[Block]:
    m: list[Block] = []
    a = m.append

    # 1 -------------------------------------------------------------
    a(H(1, "Introduction", "s1"))
    a(H(2, "Purpose", "s1_1"))
    a(p("This specification defines the operational controls, limits and processing rules that Harbor Point Bank "
        "(\"the Bank\") applies to customer payments. It is the authoritative source for Payments Operations, "
        "Compliance and Treasury when configuring payment systems and when answering audit requests."))
    a(p("Where this specification conflicts with a local procedure, this specification prevails unless the "
        "procedure has been approved as an exception by the Head of Payments Operations."))
    a(H(2, "Scope", "s1_2"))
    a(p("This specification applies to all retail and business deposit accounts held at the Bank and to all "
        "payment channels listed in ", Ref("s4_1"), ". It does not apply to correspondent banking relationships, "
        "which are governed by the Correspondent Banking Standard (HPB-CB-STD-002)."))
    a(H(2, "Document Conventions", "s1_3"))
    a(p("Requirements are identified as REQ-<area>-<number> and use the words MUST, SHOULD and MAY as defined in "
        "RFC 2119. Defined terms are capitalised and listed in ", Ref("appA"), ". Monetary amounts are in United "
        "States dollars (USD) unless stated otherwise."))
    a(H(2, "References", "s1_4"))
    a(T("Referenced documents", [
        ["ID", "Title", "Owner"],
        ["HPB-AML-POL-001", "Anti-Money Laundering Policy", "Compliance"],
        ["HPB-CB-STD-002", "Correspondent Banking Standard", "Treasury"],
        ["HPB-REC-POL-004", "Records Management Policy", "Operations Risk"],
        ["HPB-FEE-SCH-010", "Published Fee Schedule (customer facing)", "Product"],
    ], widths=[1.6, 3.4, 1.5]))

    # 2 -------------------------------------------------------------
    a(H(1, "Roles and Responsibilities", "s2"))
    a(H(2, "Payments Operations", "s2_1"))
    a(p("Payments Operations owns the day-to-day processing of payments, the configuration of channel limits and "
        "the handling of exceptions described in ", Ref("s4_3"), "."))
    a(p("REQ-ROL-001: Payments Operations MUST review the limit configuration in each payment system at least "
        "once per quarter against Section ", Lit("s4_2"), " and record the result in the control register."))
    a(H(2, "Compliance", "s2_2"))
    a(p("Compliance owns customer due diligence (Section ", Lit("s3"), ") and monitoring and screening (Section ",
        Lit("s6"), "). Compliance approves any change to risk ratings, review frequencies and alert thresholds."))
    a(H(2, "Treasury", "s2_3"))
    a(p("Treasury approves all transaction limits and fee levels. Treasury approval MUST be recorded before a "
        "limit or fee change is deployed to production."))

    # 3 -------------------------------------------------------------
    a(H(1, "Customer Due Diligence", "s3"))
    a(H(2, "Customer Risk Rating", "s3_1"))
    a(p("Every customer is assigned a risk rating of Low, Medium or High at onboarding. The rating is calculated "
        "by the Customer Risk Engine from the customer type, geography, products held and expected activity."))
    a(p("REQ-CDD-001: The risk rating MUST be recalculated whenever a trigger event occurs, including a change of "
        "address to a high-risk jurisdiction, a material change in expected activity, or a confirmed sanctions "
        "match."))
    a(H(2, "Identity Verification", "s3_2"))
    a(p("Identity is verified using a government-issued photo document and one independent data source. Business "
        "customers additionally provide registration documents and identify all beneficial owners holding 25% "
        "or more."))
    a(H(2, "Enhanced Due Diligence", "s3_3"))
    a(p("High-risk customers are subject to Enhanced Due Diligence (EDD), which includes source-of-funds "
        "evidence, senior management approval at onboarding, and the more frequent periodic review set out in ",
        Ref("s3_4"), "."))
    a(H(2, "Periodic Review", "s3_4"))
    a(p("REQ-CDD-010: Customer due diligence information MUST be refreshed periodically according to the "
        "customer's risk rating. High-risk customers MUST be reviewed every 12 months, Medium-risk customers every "
        "24 months and Low-risk customers every 36 months.", id="p_review_freq"))
    a(T("Periodic review frequency by risk rating", [
        ["Risk rating", "Review frequency", "Reviewer", "Evidence required"],
        ["High", "Every 12 months", "Compliance Analyst (EDD)", "Full refresh, source of funds"],
        ["Medium", "Every 24 months", "KYC Operations", "Identity and address refresh"],
        ["Low", "Every 36 months", "KYC Operations", "Identity refresh"],
    ], id="t_review", widths=[1.2, 1.5, 1.9, 1.9]))
    a(p("Reviewers MUST complete the checklist in ", Ref("appB"), " for every review."))
    a(H(2, "Record Retention", "s3_5"))
    a(p("REQ-CDD-020: Due diligence records MUST be retained for 7 years after the end of the customer "
        "relationship. Closed monitoring alerts MUST be retained for 12 months after closure in the alert "
        "management system and then archived according to HPB-REC-POL-004.", id="p_retention"))

    # 4 -------------------------------------------------------------
    a(H(1, "Payment Channels and Limits", "s4"))
    a(H(2, "Channel Overview", "s4_1"))
    a(T("Supported payment channels", [
        ["Channel", "Availability", "Settlement", "Owner"],
        ["Wire transfer", "Business days", "Same day", "Payments Operations"],
        ["ACH", "Business days", "Next day", "Payments Operations"],
        ["Card", "24x7", "Next day", "Card Services"],
        ["Cheque", "Business days", "Two days", "Payments Operations"],
    ], id="t_channels", widths=[1.5, 1.6, 1.4, 2.0]))
    a(H(2, "Transaction Limits", "s4_2"))
    a(p("Limits are set per customer tier and channel. A transaction that exceeds a limit MUST be held for "
        "approval and MUST NOT be released automatically."))
    a(T("Transaction limits by customer tier", [
        ["Customer tier", "Limits (USD)"],
        ["Tier 1 (Retail)", NT([
            ["Channel", "Daily limit", "Per-transaction limit"],
            ["Wire transfer", "USD 25,000", "USD 10,000"],
            ["ACH", "USD 10,000", "USD 5,000"],
        ])],
        ["Tier 2 (Business)", NT([
            ["Channel", "Daily limit", "Per-transaction limit"],
            ["Wire transfer", "USD 50,000", "USD 25,000"],
            ["ACH", "USD 50,000", "USD 20,000"],
        ])],
        ["Tier 3 (Corporate)", NT([
            ["Channel", "Daily limit", "Per-transaction limit"],
            ["Wire transfer", "USD 500,000", "USD 250,000"],
            ["ACH", "USD 250,000", "USD 100,000"],
        ])],
    ], id="t_limits", widths=[1.7, 4.8]))
    a(p("Card limits are managed by Card Services and are outside the scope of this table."))
    a(H(2, "Limit Exceptions", "s4_3"))
    a(p("A request to exceed the limits in ", Ref("s4_2"), " MUST be approved by two authorised signatories, at "
        "least one of whom is from Treasury. Approved exceptions are valid for a single transaction only."))
    a(p("REQ-LIM-005: Exceptions above USD 1,000,000 MUST additionally be approved by the Chief Risk Officer."))
    a(H(2, "Cut-off Times", "s4_4"))
    a(T("Daily cut-off times (Eastern Time)", [
        ["Channel", "Cut-off", "Notes"],
        ["Wire transfer", "16:00", "International wires 14:00"],
        ["ACH", "17:30", "Same-day ACH 13:00"],
        ["Cheque", "15:00", "Branch deposits"],
    ], id="t_cutoff", widths=[1.6, 1.2, 3.7]))

    # 5 -------------------------------------------------------------
    a(H(1, "Payment Processing", "s5"))
    a(H(2, "Wire Transfers", "s5_1"))
    a(p("Outgoing wires received after the cut-off in ", Ref("s4_4"), " are processed on the next business day. "
        "Every outgoing wire MUST pass sanctions screening (see Section ", Lit("s6_1"), ") before release."))
    a(p("REQ-PRC-001: Wires above USD 100,000 MUST be released under dual control."))
    a(H(2, "Cheque Imaging", "s5_2"))
    a(p("Cheques deposited at branches are imaged at the point of deposit and the image is transmitted for "
        "clearing. The original paper cheque is retained for 90 days and then securely destroyed."))
    a(p("REQ-PRC-010: Cheque images MUST be retained for 7 years and MUST be retrievable within 2 business days "
        "of a customer request."))
    a(H(2, "Returns and Recalls", "s5_3"))
    a(p("Returned wires and ACH entries are credited back to the originating account within one business day of "
        "receipt. Returned cheques are handled as described in ", Ref("s5_2"), ".", id="p_returns"))
    a(p("REQ-PRC-020: A recall request received after settlement MUST be sent to the beneficiary bank within "
        "4 business hours."))

    # 6 -------------------------------------------------------------
    a(H(1, "Monitoring and Screening", "s6"))
    a(H(2, "Sanctions Screening", "s6_1"))
    a(p("All payments, both incoming and outgoing, are screened against the consolidated sanctions lists. A "
        "potential match stops the payment until it is reviewed by Compliance."))
    a(H(2, "Transaction Monitoring", "s6_2"))
    a(p("Transaction monitoring scenarios run nightly. Alert thresholds depend on the customer risk rating "
        "assigned in ", Ref("s3_1"), "; high-risk customers are also subject to the review cycle in ",
        Ref("s3_4"), "."))
    a(T("Alert thresholds by scenario", [
        ["Scenario", "Low / Medium risk", "High risk"],
        ["Cash structuring", "USD 9,000 in 10 days", "USD 5,000 in 10 days"],
        ["Rapid movement of funds", "USD 50,000 in 5 days", "USD 20,000 in 5 days"],
        ["High-risk geography", "Any amount", "Any amount"],
    ], id="t_alerts", widths=[2.2, 2.2, 2.1]))
    a(H(2, "Escalation", "s6_3"))
    a(p("Alerts that are not resolved within 30 days are escalated to the Head of Financial Crime. Alerts that "
        "relate to an approved limit exception (see Section ", Lit("s4_3"), ") are escalated immediately."))

    # 7 -------------------------------------------------------------
    a(H(1, "Fees", "s7"))
    a(p("Fees are approved by Treasury and published in HPB-FEE-SCH-010. The fees below are the internal "
        "configuration values."))
    a(T("Fee schedule", [
        ["Fee", "Amount", "Applies to"],
        ["Domestic wire fee", "USD 25.00", "Per outgoing wire"],
        ["International wire fee", "USD 45.00", "Per outgoing wire"],
        ["ACH fee", "USD 0.25", "Per entry"],
        ["Stop payment fee", "USD 15.00", "Per request"],
        ["Cheque image retrieval fee", "USD 5.00", "Per image"],
    ], id="t_fees", widths=[2.6, 1.4, 2.5]))

    # Appendices ----------------------------------------------------
    a(AH("Glossary", "appA"))
    a(T("Defined terms", [
        ["Term", "Definition"],
        ["ACH", "Automated Clearing House: batch electronic funds transfer network."],
        ["Cut-off Time", "Latest time a payment is accepted for same-day processing. See Section " + "{lit:s4_4}" + "."],
        ["EDD", "Enhanced Due Diligence for high-risk customers."],
        ["Recall", "Request to return funds after settlement. See Section " + "{lit:s5_3}" + "."],
        ["Tier", "Customer segment used to set transaction limits."],
        ["Wire Transfer", "Real-time gross settlement credit transfer."],
    ], id="t_glossary", widths=[1.6, 4.9]))
    a(AH("Periodic Review Checklist", "appB"))
    a(p("The reviewer completes the checklist that matches the customer's risk rating."))
    a(T("Review checklist", [
        ["Risk rating", "Checklist"],
        ["High", NT([
            ["Step", "Check"],
            ["1", "Confirm review is due (every 12 months)"],
            ["2", "Obtain updated source-of-funds evidence"],
            ["3", "Senior management sign-off"],
        ])],
        ["Medium / Low", NT([
            ["Step", "Check"],
            ["1", "Confirm review is due (24 or 36 months)"],
            ["2", "Refresh identity and address"],
        ])],
    ], id="t_checklist", widths=[1.5, 5.0]))
    a(AH("Revision History", "appC"))
    a(T("Revision history", [
        ["Version", "Date", "Author", "Change"],
        ["3.0", "2025-03-14", "Payments Operations", "Annual review"],
        ["3.1", "2025-09-02", "Compliance", "Updated alert thresholds"],
        ["3.2", "2026-04-20", "Treasury", "Tier 3 limits increased"],
    ], id="t_history", widths=[0.9, 1.2, 1.9, 2.5]))
    return m


# ------------------------------------------------------------- change requests (SME ground truth)

def _find(m: list[Block], pred) -> int:
    hits = [i for i, b in enumerate(m) if pred(b)]
    assert len(hits) == 1, f"expected one match, got {len(hits)}"
    return hits[0]


def _by_id(m, id_):
    return m[_find(m, lambda b: getattr(b, "id", None) == id_)]


def _by_key(m, key):
    return _find(m, lambda b: isinstance(b, (H, AH)) and b.key == key)


def _end_of_section(m, key) -> int:
    """Index just after the last block of the section that starts at heading `key`."""
    i = _by_key(m, key)
    lvl = m[i].level if isinstance(m[i], H) else 1
    j = i + 1
    while j < len(m) and not ((isinstance(m[j], H) and m[j].level <= lvl) or isinstance(m[j], AH)):
        j += 1
    return j


def cr01(m):
    nested: NT = _by_id(m, "t_limits").rows[2][1]
    assert nested.rows[1][0] == "Wire transfer" and nested.rows[1][1] == "USD 50,000"
    nested.rows[1][1] = "USD 75,000"


def cr02(m):
    at = _end_of_section(m, "s4_2")
    m[at:at] = [
        H(2, "Real-Time Payments", "s4_rtp"),
        p("Real-Time Payments (RTP) are credit transfers that settle within seconds, 24 hours a day, 7 days a "
          "week, through the RTP network. RTP payments are irrevocable once settled."),
        p("REQ-LIM-003: RTP payments MUST NOT exceed USD 10,000 per transaction for Tier 1 and Tier 2 customers. "
          "RTP is not available to Tier 3 customers."),
    ]
    _by_id(m, "t_channels").rows.append(["Real-Time Payments", "24x7", "Instant", "Payments Operations"])
    _by_id(m, "t_history").rows.append(["3.3", "2026-12-01", "Payments Operations", "Added Real-Time Payments"])


def cr03(m):
    fees = _by_id(m, "t_fees").rows
    i = [r[0] for r in fees].index("Domestic wire fee")
    fees.insert(i + 1, ["Instant payment fee", "USD 0.50", "Per transaction"])
    glos = _by_id(m, "t_glossary").rows
    j = [r[0] for r in glos].index("Recall")
    glos.insert(j, ["Instant Payment", "A credit transfer settled within seconds, available 24x7."])


def cr04(m):
    para = _by_id(m, "p_review_freq")
    para.segs = [s.replace("reviewed every 12 months", "reviewed every 6 months") if isinstance(s, str) else s
                 for s in para.segs]
    _by_id(m, "t_review").rows[1][1] = "Every 6 months"
    chk: NT = _by_id(m, "t_checklist").rows[1][1]
    chk.rows[1][1] = "Confirm review is due (every 6 months)"


def cr05(m):
    i = _by_key(m, "s5_2")
    del m[i:_end_of_section(m, "s5_2")]
    _by_id(m, "p_returns").segs = [
        "Returned wires and ACH entries are credited back to the originating account within one business day of "
        "receipt."]
    fees = _by_id(m, "t_fees").rows
    fees[:] = [r for r in fees if r[0] != "Cheque image retrieval fee"]


CR_TRANSFORMS = {"CR-01": cr01, "CR-02": cr02, "CR-03": cr03, "CR-04": cr04, "CR-05": cr05}


# ------------------------------------------------------------- numbering (for literal references)

def numbering(m: list[Block]) -> dict[str, str]:
    out, c, app = {}, [0, 0, 0], 0
    for b in m:
        if isinstance(b, H):
            c[b.level - 1] += 1
            for k in range(b.level, 3):
                c[k] = 0
            out[b.key] = ".".join(str(x) for x in c[: b.level])
        elif isinstance(b, AH):
            out[b.key] = "Appendix " + string.ascii_uppercase[app]
            app += 1
    return out


# ------------------------------------------------------------- Word rendering

WD_STYLE_NORMAL, WD_STYLE_CAPTION = -1, -35
WD_STYLE_HEADING = {1: -2, 2: -3, 3: -4}
WD_FIELD_EMPTY, WD_FIELD_PAGE = -1, 33
WD_FORMAT_DOCX, WD_EXPORT_PDF = 16, 17
TITLE = "Payments Operations and Controls Specification"
DOC_ID = "HPB-OPS-SPEC-014"


class Renderer:
    def __init__(self, word, model: list[Block], version: str):
        self.w, self.m, self.version = word, model, version
        self.num = numbering(model)
        self.doc = word.Documents.Add()
        self.doc.Bookmarks.ShowHidden = True

    # -- low level
    def _end(self):
        e = self.doc.Content.End - 1
        return self.doc.Range(e, e)

    def _new_para(self, style):
        last = self.doc.Paragraphs.Last
        if last.Range.Text != "\r":
            self.doc.Content.InsertParagraphAfter()
            last = self.doc.Paragraphs.Last
        last.Style = style
        return last

    def _write(self, segs):
        for s in segs:
            if isinstance(s, Ref):
                self.doc.Fields.Add(self._end(), WD_FIELD_EMPTY, f"REF {bm(s.key)} \\w \\h", False)
            elif isinstance(s, Lit):
                self._end().InsertAfter(self.num[s.key])
            else:
                self._end().InsertAfter(self._expand(s))

    def _expand(self, s: str) -> str:
        for k, v in self.num.items():
            s = s.replace("{lit:" + k + "}", v)
        return s

    # -- setup
    def setup(self):
        d = self.doc
        d.PageSetup.TopMargin = d.PageSetup.BottomMargin = 72
        d.PageSetup.LeftMargin = d.PageSetup.RightMargin = 72
        normal = d.Styles(WD_STYLE_NORMAL)
        normal.Font.Name, normal.Font.Size = "Calibri", 11
        normal.ParagraphFormat.SpaceAfter = 6
        lt = d.ListTemplates.Add(True)
        for lvl_no, fmt in ((1, "%1"), (2, "%1.%2"), (3, "%1.%2.%3")):
            lvl = lt.ListLevels(lvl_no)
            lvl.NumberFormat, lvl.NumberStyle, lvl.StartAt = fmt, 0, 1
            lvl.TrailingCharacter, lvl.NumberPosition = 0, 0
            lvl.TextPosition = lvl.TabPosition = 36 + 9 * (lvl_no - 1)
            lvl.ResetOnHigher = lvl_no - 1
            hs = d.Styles(WD_STYLE_HEADING[lvl_no])
            lvl.LinkedStyle = hs.NameLocal
            hs.Font.Name, hs.Font.Color = "Calibri", 0x5A3A1F
        app = d.Styles.Add("Appendix Heading", 1)
        app.BaseStyle = d.Styles(WD_STYLE_NORMAL).NameLocal
        app.Font.Name, app.Font.Size, app.Font.Bold, app.Font.Color = "Calibri", 16, True, 0x5A3A1F
        app.ParagraphFormat.OutlineLevel = 1
        app.ParagraphFormat.PageBreakBefore = True
        app.ParagraphFormat.SpaceBefore, app.ParagraphFormat.SpaceAfter = 12, 6
        app.ParagraphFormat.KeepWithNext = True
        alt = d.ListTemplates.Add(False)
        al = alt.ListLevels(1)
        al.NumberFormat, al.NumberStyle, al.StartAt, al.TrailingCharacter = "Appendix %1", 3, 1, 0  # 0 = tab
        al.NumberPosition, al.TextPosition = 0, 90
        al.TabPosition = 90
        al.LinkedStyle = "Appendix Heading"

        sec = d.Sections(1)
        sec.Headers(1).Range.Text = f"Harbor Point Bank  |  {DOC_ID}  |  {TITLE}  |  v{self.version}"
        sec.Headers(1).Range.Font.Size = 8
        f = sec.Footers(1).Range
        f.Text = "CONFIDENTIAL - Internal use only        Page X"
        f.Font.Size = 8
        f = sec.Footers(1).Range
        x = f.Characters(len("CONFIDENTIAL - Internal use only        Page X"))
        assert x.Text == "X"
        d.Fields.Add(x, WD_FIELD_PAGE, "", False)   # replaces the X placeholder

    def title_page(self):
        t = self._new_para(WD_STYLE_NORMAL)
        self._write(["Harbor Point Bank"])
        t.Range.Font.Size, t.Range.Font.Bold = 14, True
        t = self._new_para(WD_STYLE_NORMAL)
        self._write([TITLE])
        t.Range.Font.Size, t.Range.Font.Bold = 24, True
        for line in (f"Document ID: {DOC_ID}", f"Version: {self.version}",
                     "Classification: Confidential", "Owner: Head of Payments Operations"):
            self._new_para(WD_STYLE_NORMAL)
            self._write([line])
        t = self._new_para(WD_STYLE_NORMAL)
        self._write(["Contents"])
        t.Range.Font.Size, t.Range.Font.Bold = 14, True
        t.Format.PageBreakBefore = True
        toc_p = self._new_para(WD_STYLE_NORMAL)
        self.doc.TablesOfContents.Add(toc_p.Range, True, 1, 3, False, "", True, True,
                                      "Appendix Heading,1", True, True, False)
        brk = self._new_para(WD_STYLE_NORMAL)
        brk.Format.PageBreakBefore = True

    # -- blocks
    def heading(self, b: H | AH):
        style = self.doc.Styles(WD_STYLE_HEADING[b.level]) if isinstance(b, H) else "Appendix Heading"
        para = self._new_para(style)
        self._write([b.text])
        r = para.Range
        r.MoveEnd(1, -1)
        self.doc.Bookmarks.Add(bm(b.key), r)

    def paragraph(self, b: P):
        self._new_para(WD_STYLE_NORMAL)
        self._write(b.segs)

    def table(self, b: T):
        cap = self._new_para(WD_STYLE_CAPTION)
        self._write(["Table "])
        self.doc.Fields.Add(self._end(), WD_FIELD_EMPTY, "SEQ Table \\* ARABIC", False)
        self._write([": " + b.caption])
        cap.Format.KeepWithNext = True
        anchor = self._new_para(WD_STYLE_NORMAL)
        ncols = len(b.rows[0])
        t = self.doc.Tables.Add(anchor.Range, len(b.rows), ncols)
        style_table(t, b.widths)
        for ri, row in enumerate(b.rows, 1):
            for ci, cell in enumerate(row, 1):
                c = t.Cell(ri, ci)
                if isinstance(cell, NT):
                    nt = c.Tables.Add(c.Range, len(cell.rows), len(cell.rows[0]))
                    while nt.Rows.Count < len(cell.rows):  # Word creates nested tables with 1 row
                        nt.Rows.Add()
                    style_table(nt, None)
                    for nri, nrow in enumerate(cell.rows, 1):
                        for nci, txt in enumerate(nrow, 1):
                            nt.Cell(nri, nci).Range.Text = txt
                    nt.Rows(1).Range.Font.Bold = True
                else:
                    c.Range.Text = self._expand(cell)
        t.Rows(1).Range.Font.Bold = True
        t.Rows(1).HeadingFormat = True
        t.Rows(1).Shading.BackgroundPatternColor = 0xEFE6DC

    def render(self):
        self.setup()
        self.title_page()
        for b in self.m:
            if isinstance(b, (H, AH)):
                self.heading(b)
            elif isinstance(b, P):
                self.paragraph(b)
            elif isinstance(b, T):
                self.table(b)
        self.doc.Fields.Update()
        self.doc.TablesOfContents(1).Update()
        self.doc.Fields.Update()
        return self.doc


def style_table(t, widths):
    t.Borders.Enable = True
    t.Range.Font.Size = 9.5
    t.Range.ParagraphFormat.SpaceAfter = 2
    t.TopPadding = t.BottomPadding = 2
    if widths:
        for i, w in enumerate(widths, 1):
            t.Columns(i).PreferredWidthType = 3  # points
            t.Columns(i).PreferredWidth = w * 72


def bm(key: str) -> str:
    return "_Ref_" + key


def render_to(word, model, version: str, stem: Path):
    doc = Renderer(word, model, version).render()
    stem.parent.mkdir(parents=True, exist_ok=True)
    doc.SaveAs2(f"{stem}.docx", WD_FORMAT_DOCX)
    doc.ExportAsFixedFormat(f"{stem}.pdf", WD_EXPORT_PDF, False, 0, 0, 1, 1, 0, True, True, 1)
    doc.Close(False)


def main():
    import win32com.client
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "samples/synthetic").resolve()
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        render_to(word, base_model(), "3.2", out / "base" / "HPB-OPS-SPEC-014_v3.2")
        for cr, fn in CR_TRANSFORMS.items():
            m = copy.deepcopy(base_model())
            fn(m)
            render_to(word, m, "3.2", out / "expected" / f"{cr}_expected")
            print("rendered", cr)
    finally:
        word.Quit()


if __name__ == "__main__":
    main()
