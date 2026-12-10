"""Build the reviewed project design PDF from the maintained Markdown registers."""
from __future__ import annotations

import html
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, Flowable, Frame, PageBreak, PageTemplate, Paragraph, Spacer,
    Table, TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "pdf" / "CS-082-PS-050_Design.pdf"
FONT_DIR = Path(r"C:\Windows\Fonts")


def register_fonts() -> tuple[str, str]:
    regular = FONT_DIR / "segoeui.ttf"
    bold = FONT_DIR / "segoeuib.ttf"
    if regular.exists() and bold.exists():
        pdfmetrics.registerFont(TTFont("Segoe", str(regular)))
        pdfmetrics.registerFont(TTFont("Segoe-Bold", str(bold)))
        return "Segoe", "Segoe-Bold"
    return "Helvetica", "Helvetica-Bold"


BODY_FONT, BOLD_FONT = register_fonts()
INK = colors.HexColor("#18282d")
MUTED = colors.HexColor("#607176")
RED = colors.HexColor("#8d2631")
PALE = colors.HexColor("#f4f6f4")
LINE = colors.HexColor("#d9e0dd")


class ArchitectureDiagram(Flowable):
    def __init__(self, width: float, height: float = 102):
        super().__init__()
        self.width, self.height = width, height

    def draw(self) -> None:
        c = self.canv
        nodes = [
            (8, 57, 72, 30, "JSON inputs"),
            (90, 57, 90, 30, "Commands + validation"),
            (196, 57, 80, 30, "Daily engine"),
            (296, 75, 80, 26, "Wallet + billing"),
            (296, 39, 80, 26, "Delivery + capacity"),
            (389, 57, 82, 30, "JSON reports"),
        ]
        c.setStrokeColor(LINE)
        c.setFillColor(PALE)
        for x, y, w, h, label in nodes:
            c.roundRect(x, y, w, h, 5, stroke=1, fill=1)
            c.setFillColor(INK)
            c.setFont(BOLD_FONT, 7.4)
            c.drawCentredString(x+w/2, y+h/2-2.5, label)
            c.setFillColor(PALE)
        c.setStrokeColor(RED)
        c.setLineWidth(1.4)
        for x1, y1, x2, y2 in [(80,72,90,72),(180,72,196,72),(276,72,296,87),(276,72,296,52),(376,87,389,72),(376,52,389,72)]:
            c.line(x1,y1,x2,y2)
            c.line(x2-4,y2+2,x2,y2)
            c.line(x2-4,y2-2,x2,y2)
        c.setFillColor(MUTED)
        c.setFont(BODY_FONT, 7)
        c.drawCentredString(self.width/2, 16, "Deterministic daily processing produces auditable, customer-level outputs.")


class LifecycleDiagram(Flowable):
    def __init__(self, width: float, height: float = 68):
        super().__init__()
        self.width, self.height = width, height

    def draw(self) -> None:
        c = self.canv
        labels = [(24,39,"ACTIVE"),(184,39,"PAUSED"),(376,60,"CANCELLED"),(376,12,"COMPLETED")]
        y, w, h = 24, 88, 25
        c.setFont(BOLD_FONT, 8)
        for x, node_y, label in labels:
            c.setFillColor(PALE if label != "ACTIVE" else colors.HexColor("#f8e9ea"))
            c.setStrokeColor(RED if label == "ACTIVE" else LINE)
            c.roundRect(x,node_y,w,h,5,stroke=1,fill=1)
            c.setFillColor(INK)
            c.drawCentredString(x+w/2,node_y+9,label)
        c.setStrokeColor(RED)
        # Pause/resume between ACTIVE and PAUSED.
        c.line(112,48,184,48); c.line(174,51,184,48); c.line(174,45,184,48)
        c.line(184,42,112,42); c.line(122,45,112,42); c.line(122,39,112,42)
        # Terminal states branch from ACTIVE or PAUSED.
        c.line(112,54,376,72); c.line(366,75,376,72); c.line(366,69,376,72)
        c.line(272,54,376,72); c.line(366,75,376,72); c.line(366,69,376,72)
        c.line(112,39,376,24); c.line(366,27,376,24); c.line(366,21,376,24)
        c.setFont(BODY_FONT,6.5); c.setFillColor(MUTED)
        c.drawCentredString(148,33,"pause / resume")
        c.drawCentredString(325,61,"cancel")
        c.drawCentredString(260,14,"end date")


class RelationshipDiagram(Flowable):
    def __init__(self, width: float, height: float = 112):
        super().__init__()
        self.width, self.height = width, height

    def draw(self) -> None:
        c = self.canv
        nodes = [(8,68,"Customer"),(194,68,"Subscription"),(380,68,"Product"),
                 (8,22,"Wallet"),(194,22,"Delivery"),(380,22,"Hub")]
        w,h=82,25
        for x,y,label in nodes:
            c.setFillColor(PALE);c.setStrokeColor(LINE);c.roundRect(x,y,w,h,4,stroke=1,fill=1)
            c.setFillColor(INK);c.setFont(BOLD_FONT,7.5);c.drawCentredString(x+w/2,y+9,label)
        c.setStrokeColor(RED);c.setLineWidth(1.1)
        arrows=[(90,80,194,80),(380,74,276,74),(49,68,49,47),(90,68,194,40),(235,68,235,47),(380,34,276,34)]
        for x1,y1,x2,y2 in arrows:
            c.line(x1,y1,x2,y2)
            sign=1 if x2>=x1 else -1
            c.line(x2-4*sign,y2+2,x2,y2);c.line(x2-4*sign,y2-2,x2,y2)
        c.setFillColor(MUTED);c.setFont(BODY_FONT,6.2)
        c.drawCentredString(142,84,"1 : many")
        c.drawCentredString(327,78,"1 : many")
        c.drawString(53,55,"1 : 1")
        c.drawCentredString(142,57,"customer receives")
        c.drawCentredString(245,56,"occurrence")
        c.drawCentredString(327,28,"hub fulfills")


def styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "cover": ParagraphStyle("Cover", parent=base["Title"], fontName=BOLD_FONT, fontSize=25, leading=31, textColor=INK, alignment=TA_LEFT, spaceAfter=9),
        "subtitle": ParagraphStyle("Subtitle", fontName=BODY_FONT, fontSize=11, leading=16, textColor=MUTED, spaceAfter=12),
        "h1": ParagraphStyle("H1x", fontName=BOLD_FONT, fontSize=17, leading=21, textColor=INK, spaceBefore=5, spaceAfter=9, keepWithNext=True),
        "h2": ParagraphStyle("H2x", fontName=BOLD_FONT, fontSize=10.5, leading=14, textColor=RED, spaceBefore=8, spaceAfter=5, keepWithNext=True),
        "body": ParagraphStyle("Bodyx", fontName=BODY_FONT, fontSize=8.6, leading=12.2, textColor=INK, spaceAfter=6),
        "small": ParagraphStyle("Smallx", fontName=BODY_FONT, fontSize=7.5, leading=10, textColor=INK),
        "smallbold": ParagraphStyle("Smallboldx", fontName=BOLD_FONT, fontSize=7.5, leading=10, textColor=INK),
        "tablehead": ParagraphStyle("Tableheadx", fontName=BOLD_FONT, fontSize=7.5, leading=9.3, textColor=colors.white),
        "callout": ParagraphStyle("Calloutx", fontName=BODY_FONT, fontSize=9, leading=13, textColor=INK, leftIndent=7, rightIndent=7, spaceAfter=4),
        "center": ParagraphStyle("Centerx", fontName=BODY_FONT, fontSize=8, leading=11, textColor=MUTED, alignment=TA_CENTER),
    }


S = styles()


def para(text: str, style: str = "body") -> Paragraph:
    return Paragraph(text, S[style])


def table(rows: list[list[Paragraph]], widths: list[float], header: bool = True) -> Table:
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    commands = [
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING", (0,0), (-1,-1), 6),
        ("RIGHTPADDING", (0,0), (-1,-1), 6),
        ("TOPPADDING", (0,0), (-1,-1), 5),
        ("BOTTOMPADDING", (0,0), (-1,-1), 5),
        ("GRID", (0,0), (-1,-1), .35, LINE),
        ("ROWBACKGROUNDS", (0,1 if header else 0), (-1,-1), [colors.white, PALE]),
    ]
    if header:
        commands += [("BACKGROUND", (0,0), (-1,0), INK)]
    t.setStyle(TableStyle(commands))
    return t


class DesignDoc(BaseDocTemplate):
    def __init__(self, filename: Path, **kwargs):
        super().__init__(str(filename), pagesize=A4, leftMargin=19*mm, rightMargin=19*mm, topMargin=19*mm, bottomMargin=17*mm, **kwargs)
        frame = Frame(self.leftMargin,self.bottomMargin,self.width,self.height,id="main",leftPadding=0,rightPadding=0,topPadding=0,bottomPadding=0)
        self.addPageTemplates(PageTemplate(id="pages",frames=frame,onPage=self.decorate))

    def decorate(self, canvas, doc):
        canvas.saveState()
        width,height=A4
        if doc.page > 1:
            canvas.setStrokeColor(LINE); canvas.line(19*mm,height-13*mm,width-19*mm,height-13*mm)
            canvas.setFont(BODY_FONT,7); canvas.setFillColor(MUTED)
            canvas.drawString(19*mm,height-10.5*mm,"CS-082 / PS-050   |   SOFTWARE DESIGN")
        canvas.setStrokeColor(LINE); canvas.line(19*mm,12*mm,width-19*mm,12*mm)
        canvas.setFont(BODY_FONT,7); canvas.setFillColor(MUTED)
        canvas.drawString(19*mm,8*mm,"Design for review · Python 3.10+ · JSON")
        canvas.drawRightString(width-19*mm,8*mm,f"{doc.page}")
        canvas.restoreState()


def build() -> Path:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = DesignDoc(OUT, title="CS-082 / PS-050 Software Design", author="CS-082 Project Team")
    story: list[Flowable] = []
    width = doc.width

    story += [Spacer(1,20*mm), para("CS-082  /  PS-050","h2"), para("Subscription Delivery<br/>Operations System","cover"), para("Software Design Document and Business Rule Register","subtitle"), Spacer(1,5*mm)]
    meta = [[para("PROJECT","tablehead"),para("IMPLEMENTATION","tablehead"),para("DELIVERY","tablehead")],
            [para("Subscription Box and Daily Milk Delivery with Vacation Holds and Proration","small"),para("Python 3.10+<br/>JSON files<br/>Decimal for money","small"),para("Command-file backend<br/>Local browser dashboard<br/>pytest","small")]]
    story += [table(meta,[width*.37,width*.29,width*.34]),Spacer(1,8*mm),para("Purpose","h2"),para("Build a deterministic subscription-delivery backend that expands recurring orders, applies dated changes and holds, bills prepaid wallets, settles delivery outcomes, manages hub capacity, and creates customer-auditable reports.")]
    callout=Table([[para("Design principle: A subscription is a recurring agreement; a delivery is one scheduled occurrence. A hold, skip, capacity delay, or delivery failure must not silently rewrite the subscription's cadence.","callout")]],colWidths=[width])
    callout.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),colors.HexColor("#f8e9ea")),("BOX",(0,0),(-1,-1),.5,colors.HexColor("#ddb5b8")),("LEFTPADDING",(0,0),(-1,-1),8),("RIGHTPADDING",(0,0),(-1,-1),8),("TOPPADDING",(0,0),(-1,-1),8),("BOTTOMPADDING",(0,0),(-1,-1),8)]))
    story += [callout,Spacer(1,8*mm),para("Core outcomes","h2"),para("Hub-wise delivery lists · wallet statements with transaction explanations · monthly customer invoices · failure refunds and goodwill credits · capacity notices · validation errors."),PageBreak()]

    story += [para("1. Domain language","h1")]
    glossary=[("Order line","One subscription or add-on for one customer on one delivery date."),("Delivery day","Local date on which an eligible order is billed and scheduled."),("Vacation hold","Inclusive date range suppressing planned occurrences without changing cadence."),("Cut-off","Local 21:00 boundary for next-day changes."),("Delivery pass","Monthly entitlement that waives daily delivery fees."),("Grandfathering","Temporary retention of an earlier product price after a revision."),("Wallet credit","Goodwill or referral value tracked separately from customer-funded cash."),("Proration","Charge or refund proportional to calendar days remaining in the month.")]
    story.append(table([[para("TERM","tablehead"),para("MEANING","tablehead")]]+[[para(a,"smallbold"),para(b,"small")] for a,b in glossary],[width*.25,width*.75]))
    story += [Spacer(1,6*mm),para("2. System architecture","h1"),ArchitectureDiagram(width),para("Components","h2")]
    components=[("Input","Initial JSON records and a chronological JSON Lines command stream."),("Validation","Checks IDs, references, dates, frequencies, balances, and operation-specific fields before mutation."),("Daily engine","Applies commands, expands schedules, checks holds/skips, applies capacity, bills and settles outcomes."),("Wallet ledger","Separates cash, goodwill and referral balances; records each event with amount, balance-after and explanation."),("Reports","Writes delivery lists, wallet statements, monthly invoices, notices and command errors as JSON.")]
    story.append(table([[para("COMPONENT","tablehead"),para("RESPONSIBILITY","tablehead")]]+[[para(a,"smallbold"),para(b,"small")] for a,b in components],[width*.22,width*.78]))
    story += [PageBreak(),para("3. Domain model","h1"),para("The model keeps customer money, recurring agreements, dated schedule changes, products and price history, and actual deliveries separate. This lets the system explain every charge without losing the original subscription.")]
    entities=[("Customer / Wallet","Customer identity, delivery hub and slot; cash, goodwill, referral balances, recharge policy and transaction history."),("Product / PriceRevision","Catalog product, perishability and monthly-billing flag; announced and effective prices."),("Subscription","Customer/product link, quantity, frequency, start anchor and status."),("SubscriptionChange","Effective-dated quantity changes and pause intervals."),("VacationHold / Skip / AddOn","One-off schedule exclusions and additional date-specific items."),("Delivery / DeliveryPass","Actual hub/date order, fee, lines, outcome; customer monthly fee waiver."),("Referral / Invoice","Referral earnings for the first seven delivery days; monthly wallet and delivery summary.")]
    story.append(table([[para("ENTITY","tablehead"),para("RESPONSIBILITY","tablehead")]]+[[para(a,"smallbold"),para(b,"small")] for a,b in entities],[width*.26,width*.74]))
    story += [Spacer(1,5*mm),para("Class relationships","h2"),RelationshipDiagram(width),para("Subscription lifecycle","h2"),LifecycleDiagram(width),para("Frequency expansion","h2"),para("DAILY matches every date from the start; ALTERNATE uses the original start date and every second day; WEEKDAYS is Monday–Friday; WEEKLY uses the start weekday; CUSTOM uses Monday=0 through Sunday=6. Holds and skips suppress a date without shifting the cadence. A capacity deferral is a one-off occurrence and also leaves the cadence anchor unchanged.")]
    story += [PageBreak(),para("4. Business rule register","h1"),para("The following rules map directly to the assignment. The detailed boundary assumptions are called out in the final column.")]
    rule_path=ROOT/"docs"/"business_rules.md"
    rules=[]
    for line in rule_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("| BR-"):
            cells=[cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells)>=3:
                rules.append([para(html.escape(cells[0]),"smallbold"),para(html.escape(cells[1]).replace("`",""),"small"),para(html.escape(cells[2]).replace("`",""),"small")])
    story.append(table([[para("ID","tablehead"),para("RULE AND IMPLEMENTATION","tablehead"),para("EDGE / ASSUMPTION","tablehead")]]+rules,[width*.09,width*.49,width*.42]))
    story += [PageBreak(),para("5. Daily processing and financial controls","h1"),para("The simulation advances one local date at a time. Its order is fixed so customer statements match what happened operationally.")]
    pipeline=["Apply validated commands whose effective date has arrived.","Expand subscriptions and date-specific add-ons for the day.","Charge a monthly-billed subscription on its monthly billing date, with calendar-day proration.","Suppress paused, held and skipped occurrences; defer eligible first occurrences when capacity is full.","Group remaining order lines by customer and calculate one daily fee across that customer's orders.","At the 05:00 daily billing stage, attempt one configured recharge per customer/day if funds would be insufficient.","Mark unpaid delivery lines NOT_DELIVERED_LOW_BALANCE; only paid lines enter the ready list.","Apply delivery outcomes, item/fee refunds, goodwill, and day-eight referral credits.","Persist state and build hub lists, statements, monthly invoices and notifications."]
    story.append(table([[para("STEP","tablehead"),para("PROCESS","tablehead")]]+[[para(str(i+1),"smallbold"),para(item,"small")] for i,item in enumerate(pipeline)],[width*.1,width*.9]))
    story += [Spacer(1,6*mm),para("Wallet charge order","h2"),para("Wallet debits consume goodwill first, referral credits second, and funded cash last. A debit is atomic; if the total cannot be funded after the day's one recharge attempt, the order is held. Ledger entries record transaction type, signed amount, each bucket's post-transaction value, balance-after, reference date and explanation.")]
    story += [PageBreak(),para("6. Data contract and validation","h1"),para("data/initial.json contains hubs, products, customers and subscriptions. data/commands.jsonl contains one timestamped operation per line. Supported command types are CHANGE_QUANTITY, PAUSE, RESUME, VACATION_HOLD, SKIP_DELIVERY, ADD_ON, BUY_DELIVERY_PASS, PRICE_REVISION, DELIVERY_OUTCOME, and CLOSE_WALLET."),para("Money is parsed as Decimal and serialized as two-decimal strings. Dates use ISO YYYY-MM-DD; timestamps use ISO local date/time. Output is deterministic for identical input and range, apart from file-system metadata.")]
    validations=["IDs are unique; references point to existing customers, hubs and products.","Quantities and recharge amounts are positive; wallet starting balances are nonnegative.","CUSTOM frequencies include at least one weekday from 0–6.","Vacation holds are 2–30 inclusive days and limited to three requests per customer/request month.","Invalid commands create line-numbered errors and do not apply partial business changes.","JSON persistence uses write-to-temp then atomic replace."]
    story.append(table([[para("VALIDATION","tablehead")]]+[[para("•  "+html.escape(v),"small")] for v in validations],[width]))
    story += [Spacer(1,6*mm),para("Open assumptions","h2"),para("The supplied brief leaves details open for grandfathering dates, monthly billing semantics, referral-day counting, hold-limit month attribution, and over-capacity legacy orders. The implementation uses the choices in docs/business_rules.md; mentor guidance and visible expected outputs take precedence. Monthly-billed hold/refund allocation still needs confirmation against instructor sample outputs.")]
    story += [PageBreak(),para("7. Test plan, ownership and delivery","h1"),para("Tests are organized by business-rule ID and include boundary and interaction cases. The local suite covers cutoff, five frequencies, hold cadence and limits, zero balance, successful and declined recharge, fee threshold, last-day pass, price grandfathering, outcomes and refunds, monthly proration, referrals, wallet closure, capacity allocation, invoice coverage and empty hub days."),para("Ownership","h2")]
    ownership=[("Nishvanth V (2461020)","End-to-end project owner and integrator across the entire codebase."),("Minea Micheal N (2461017)","Whole-system reviewer and contributor; commits and viva discussion across the integrated project."),("Monika H (2461018)","Whole-system reviewer and contributor; commits and viva discussion across the integrated project.")]
    story.append(table([[para("TEAM MEMBER","tablehead"),para("PROJECT RESPONSIBILITY","tablehead")]]+[[para(a,"smallbold"),para(b,"small")] for a,b in ownership],[width*.34,width*.66]))
    story += [Spacer(1,5*mm),para("Implementation ownership remains end-to-end, in keeping with the request not to divide the project into separate member modules. All three members should still make and explain their own commits for the team requirement.")]
    story += [para("Run and verify","h2"),para("Backend: python -m src.main --data data --output output --start-date 2026-12-10 --end-date 2027-01-31<br/>Browser app: python -m src.web --data data --output output<br/>Tests: python -m pytest -q<br/>Demo recording outline: docs/demo_script.md<br/>Final outputs: output/reports.json, output/wallet_statements/, output/invoices/.")]
    story += [Spacer(1,5*mm),para("Submission reminder","h2"),para("The final repository must include a README, this design PDF, tests, a 10–20 item decision log, and a link to a five-minute demo recording. The demo recording must be made and uploaded to an institution-approved sharing location before submission.")]
    doc.build(story)
    return OUT


if __name__ == "__main__":
    print(build())
