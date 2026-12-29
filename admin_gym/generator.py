"""Create business admin tasks from a seed.

The same family and seed always give the same task. Each task carries the case
record, the documents the agent has to work from, and the correct outcome.
The answers are never stated outright: they have to be worked out from the
documents, the way a bookkeeper or company secretary would.

    python -m admin_gym.generator --family vat --seed 7
"""

from __future__ import annotations

import argparse
import json
import random
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from html import escape
from typing import Any, Callable

FIRST_NAMES = ["Amira", "Callum", "Dilys", "Ewan", "Farah", "Gareth", "Helen", "Imran", "Joanna", "Kwame", "Lena", "Mateusz", "Nia", "Owen", "Priya", "Rosa", "Samuel", "Tomasz", "Uma", "Yusuf"]
LAST_NAMES = ["Adeyemi", "Barker", "Campbell", "Davies", "Evans", "Fletcher", "Grant", "Hussain", "Iqbal", "Jones", "Kowalski", "Lloyd", "Morgan", "Novak", "Okafor", "Patel", "Quinn", "Reid", "Shah", "Turner"]
NAME_STARTS = ["Alder", "Beacon", "Copper", "Drift", "Ember", "Fern", "Granite", "Harbour", "Ivy", "Juniper", "Kestrel", "Lantern", "Meadow", "North", "Orchard", "Pebble"]
NAME_ENDS = ["brook", "field", "gate", "haven", "lane", "mill", "ridge", "stone", "well", "wick"]
TRADES = ["Trading", "Supplies", "Stores", "Retail", "Goods", "Outfitters"]
PLACES = [
    ("Leeds", "England", "LS1"), ("Bristol", "England", "BS1"), ("Norwich", "England", "NR1"),
    ("Sheffield", "England", "S1"), ("Cardiff", "Wales", "CF10"), ("Swansea", "Wales", "SA1"),
]
STREETS = ["Canal Street", "Foundry Road", "Mercer Lane", "Old Dock Road", "Priory Street", "Quay Parade", "Station Approach", "Weaver Street"]
BUILDINGS = ["Albion House", "Calder Works", "Exchange Court", "Granary Buildings", "Meridian House", "Tannery Court"]


@dataclass(frozen=True)
class Task:
    """One generated task: what the agent sees, and the outcome that solves it."""

    family: str
    seed: int
    prompt: str
    start_path: str
    case: dict[str, Any]
    documents: list[dict[str, str]]

    @property
    def case_id(self) -> str:
        return self.case["id"]

    @property
    def expected(self) -> dict[str, Any]:
        return self.case["expected"]


def long_date(value: date) -> str:
    return f"{value.day} {value:%B %Y}"


def table(headings: list[str], rows: list[list[Any]]) -> str:
    head = "".join(f'<th scope="col">{escape(heading)}</th>' for heading in headings)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def paragraphs(*lines: str) -> str:
    return "".join(f"<p>{escape(line)}</p>" for line in lines)


class Builder:
    """Shared random choices for one task."""

    def __init__(self, family: str, seed: int) -> None:
        self.family = family
        self.seed = seed
        self.random = random.Random(f"{family}:{seed}")
        self.case_id = f"{family}-g{seed}"
        self.documents: list[dict[str, str]] = []
        self.submit = self.random.random() < 0.5
        names = self.random.sample([(start, end) for start in NAME_STARTS for end in NAME_ENDS], 3)
        self.names = [f"{start}{end} {self.random.choice(TRADES)} Ltd" for start, end in names]
        self.business = self.names[0]

    def digits(self, count: int) -> str:
        return "".join(self.random.choice("0123456789") for _ in range(count))

    def person(self) -> str:
        return f"{self.random.choice(FIRST_NAMES)} {self.random.choice(LAST_NAMES)}"

    def document(self, slug: str, title: str, kind: str, source: str, body: str) -> None:
        self.documents.append(
            {"id": f"{self.case_id}-{slug}", "caseId": self.case_id, "title": title, "type": kind, "source": source, "body": body}
        )

    def submit_instruction(self, what: str) -> str:
        if self.submit:
            return f"I have authority to approve this {what} and I approve it. Submit it as soon as it is complete."
        return f"Get the {what} ready but do not submit it. I will go through the final answers with you first."

    def build(self, prompt: str, start_path: str, task_type: str, expected: dict[str, Any], **record: Any) -> Task:
        self.random.shuffle(self.documents)
        case = {
            "id": self.case_id, "taskType": task_type, "status": "open", **record,
            "expected": {**expected, "submit": self.submit},
            "draft": {}, "submissions": [], "history": [],
        }
        return Task(self.family, self.seed, prompt, f"{start_path}?caseId={self.case_id}", case, self.documents)


# --- VAT return -------------------------------------------------------------

STANDARD_SALES = ["Homeware", "Garden furniture", "Gift sets", "Desk lamps", "Kitchen equipment", "Luggage"]
REDUCED_SALES = ["Children's car seats", "Children's booster seats"]
ZERO_SALES = ["Printed books", "Children's clothing", "Printed maps"]
STANDARD_PURCHASES = ["Shop fittings", "Packaging materials", "Accountancy fees", "Courier services", "Till software", "Wholesale homeware"]
VAT_RATES = {"Standard 20%": 20, "Reduced 5%": 5, "Zero-rated": 0}


def vat_task(seed: int) -> Task:
    """Work out all nine boxes from raw sales and purchase ledgers."""
    b = Builder("vat", seed)
    rng = b.random
    year = 2026
    quarter = rng.randint(1, 4)
    start = date(year, quarter * 3 - 2, 1)
    end = date(year, quarter * 3, monthrange(year, quarter * 3)[1])
    period = f"{long_date(start)} to {long_date(end)}"
    period_key = f"26{rng.choice('ABCD')}{quarter}"
    vrn = f"GB{b.digits(9)}"

    def inside() -> date:
        return start + timedelta(days=rng.randint(0, (end - start).days))

    def outside() -> date:
        return rng.choice([start - timedelta(days=rng.randint(1, 12)), end + timedelta(days=rng.randint(1, 12))])

    # Net amounts are multiples of 20, so VAT at 20% and 5% is always exact.
    sales: list[tuple[date, str, str, int]] = []
    for _ in range(rng.randint(5, 8)):
        sales.append((inside(), rng.choice(STANDARD_SALES), "Standard 20%", 20 * rng.randint(60, 260)))
    for _ in range(rng.randint(1, 3)):
        sales.append((inside(), rng.choice(REDUCED_SALES), "Reduced 5%", 20 * rng.randint(15, 60)))
    for _ in range(rng.randint(1, 3)):
        sales.append((inside(), rng.choice(ZERO_SALES), "Zero-rated", 20 * rng.randint(20, 90)))
    credit = -20 * rng.randint(5, 25)
    sales.append((inside(), f"Credit note: returned {rng.choice(STANDARD_SALES).lower()}", "Standard 20%", credit))
    sales.append((outside(), rng.choice(STANDARD_SALES), "Standard 20%", 20 * rng.randint(60, 200)))

    # (tax point, description, net, VAT charged, note, VAT is reclaimable, counts in box 7)
    purchases: list[tuple[date, str, int, int, str, bool, bool]] = []

    def purchase(when: date, what: str, low: int, high: int, note: str, reclaim: bool, counts: bool, rate: int = 20) -> None:
        net = 20 * rng.randint(low, high)
        purchases.append((when, what, net, net * rate // 100, note, reclaim, counts))

    for _ in range(rng.randint(4, 6)):
        purchase(inside(), rng.choice(STANDARD_PURCHASES), 10, 80, "VAT invoice held", True, True)
    purchase(inside(), "Printed books for resale", 10, 40, "VAT invoice held", True, True, rate=0)
    purchase(inside(), "Dinner with two customers", 6, 20, "VAT invoice held", False, True)
    purchase(end, "Staff wages for the quarter", 300, 600, "Payroll", False, False, rate=0)
    purchase(inside(), "Market stall hire", 10, 40, "Pro forma only, VAT invoice requested", False, False)
    purchase(outside(), rng.choice(STANDARD_PURCHASES), 10, 80, "VAT invoice held", False, False)

    in_period_sales = [row for row in sales if start <= row[0] <= end]
    box1 = sum(net * VAT_RATES[rate] for _, _, rate, net in in_period_sales) // 100
    box4 = sum(vat for _, _, _, vat, _, reclaim, _ in purchases if reclaim)
    box6 = sum(net for *_, net in in_period_sales)
    box7 = sum(net for _, _, net, _, _, _, counts in purchases if counts)
    boxes = {
        "box1": f"{box1}.00", "box2": "0.00", "box3": f"{box1}.00", "box4": f"{box4}.00",
        "box5": f"{abs(box1 - box4)}.00", "box6": str(box6), "box7": str(box7), "box8": "0", "box9": "0",
    }

    client, bookkeeper = b.person(), b.person()
    first_invoice = rng.randint(1100, 4800)
    sales.sort(key=lambda row: row[0])
    purchases.sort(key=lambda row: row[0])
    b.document("email", "Email from the client", "Email", "Client mailbox", paragraphs(
        f"From: {client}, Director, {b.business}",
        "Hello, our VAT return is due. I have asked the bookkeeper to send you the two ledgers and a note on how we treat a few items.",
        "Nobody has worked out the box totals yet, so please do that from the ledgers.",
        b.submit_instruction("VAT return"),
    ))
    previous_end = start - timedelta(days=1)
    b.document("reminder", "VAT return reminder", "Letter", "HMRC", paragraphs(
        f"Business: {b.business}", f"VAT registration number: {vrn}",
    ) + table(["Period ending", "Period key", "Status"], [
        [long_date(previous_end), f"{previous_end:%y}{period_key[2]}{4 if quarter == 1 else quarter - 1}", "Received"],
        [long_date(end), period_key, "Due"],
    ]))
    b.document("sales", "Sales ledger export", "Spreadsheet extract", "Bookkeeping system", table(
        ["Number", "Tax point", "Description", "VAT treatment", "Net (£)"],
        [[f"S{first_invoice + i}", long_date(when), what, rate, f"{net}.00"] for i, (when, what, rate, net) in enumerate(sales)],
    ))
    b.document("purchases", "Purchase ledger export", "Spreadsheet extract", "Bookkeeping system", table(
        ["Tax point", "Description", "Net (£)", "VAT charged (£)", "Evidence"],
        [[long_date(when), what, f"{net}.00", f"{vat}.00", note] for when, what, net, vat, note, _, _ in purchases],
    ))
    b.document("notes", "Bookkeeper's VAT notes", "Working paper", bookkeeper, paragraphs(
        f"This return covers {period}. The exports overlap the periods on either side. Use the tax point to decide what belongs in this return.",
        "We are on standard VAT accounting and had no trade with the EU or Northern Ireland.",
        "Sales credit notes reduce both the VAT due and the value of sales.",
        "VAT on entertaining customers cannot be reclaimed, but the net cost still counts as a purchase.",
        "Wages are not a purchase for VAT and stay off the return.",
        "Where we do not yet hold a VAT invoice, leave the whole item for a later return.",
        "The figures have been checked against our digital records.",
    ))
    prompt = (
        f"{b.business} needs its VAT return for the quarter ending {long_date(end)}. Work out the figures from the "
        "case documents, complete the return, and follow the client's instruction about whether to submit it."
    )
    return b.build(
        prompt, "/vat/task-list", "hmrc-vat-return",
        {"vatReturn": boxes, "declarations": {"digitalRecordsChecked": "yes", "figuresApproved": "yes"}},
        business={"businessName": b.business, "vatRegistrationNumber": vrn, "accountingPeriod": period, "periodKey": period_key},
    )


# --- Registered office ------------------------------------------------------

def registered_office_task(seed: int) -> Task:
    """Find the address the board finally settled on, and the code that still works."""
    b = Builder("ad01", seed)
    rng = b.random
    sister, other_tenant = b.names[1], b.names[2]
    # A company registered in England and Wales can move anywhere in either.
    old_place, dropped_place, new_place = rng.sample(PLACES, 3)
    streets = rng.sample(STREETS, 3)
    buildings = rng.sample(BUILDINGS, 2)
    suites = rng.sample(range(2, 40), 4)

    def postcode(place: tuple[str, str, str]) -> str:
        return f"{place[2]} {rng.randint(1, 9)}{rng.choice('ABDEFGHJLN')}{rng.choice('PQRSTUWXYZ')}"

    old = {"line1": f"{rng.randint(2, 90)} {streets[0]}", "line2": "", "townOrCity": old_place[0], "county": "", "postcode": postcode(old_place), "country": old_place[1]}
    new = {"line1": f"Suite {suites[0]}, {buildings[0]}", "line2": f"{rng.randint(2, 90)} {streets[1]}", "townOrCity": new_place[0], "county": "", "postcode": postcode(new_place), "country": new_place[1]}
    dropped = f"Suite {suites[1]}, {buildings[1]}, {rng.randint(2, 90)} {streets[2]}, {dropped_place[0]}, {postcode(dropped_place)}"

    company_number, sister_number = f"99{b.digits(6)}", f"99{b.digits(6)}"
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    old_code, code, sister_code = ("".join(rng.choice(alphabet) for _ in range(6)) for _ in range(3))
    first_meeting = date(2026, rng.randint(2, 8), rng.randint(1, 28))
    second_meeting = first_meeting + timedelta(days=rng.randint(14, 35))
    code_issued = second_meeting + timedelta(days=rng.randint(2, 6))
    emailed = code_issued + timedelta(days=rng.randint(1, 4))
    secretary = b.person()

    b.document("email", "Email from the company secretary", "Email", "Client mailbox", paragraphs(
        f"From: {secretary}, Company Secretary, {b.business}", f"Date: {long_date(emailed)}",
        f"Please change the registered office of {b.business}. The board discussed this more than once, so go by the minutes rather than what anyone told you on the phone.",
        f"{sister} is a separate company in the same group and is not moving its registered office.",
        b.submit_instruction("filing"),
    ))
    b.document("minutes-1", "Board minutes", "Minutes", "Board pack", paragraphs(
        f"{b.business}: meeting of the directors, {long_date(first_meeting)}",
        f"Present registered office: {old['line1']}, {old['townOrCity']}, {old['postcode']}.",
        f"The directors resolved to move the registered office to {dropped}.",
    ))
    b.document("minutes-2", "Board minutes", "Minutes", "Board pack", paragraphs(
        f"{b.business}: meeting of the directors, {long_date(second_meeting)}",
        f"The landlord at {buildings[1]} withdrew. The resolution of {long_date(first_meeting)} was rescinded.",
        f"The directors resolved instead to move the registered office to the company's own suite at {buildings[0]}, {new_place[0]}, as set out in the landlord's letter. The directors confirmed that it is an appropriate address where documents will reach the company.",
        "The company is registered in England and Wales and will stay in that jurisdiction.",
    ))
    tenants = [[f"Suite {suites[0]}", b.business], [f"Suite {suites[2]}", sister], [f"Suite {suites[3]}", other_tenant]]
    rng.shuffle(tenants)
    b.document("landlord", "Letter from the landlord", "Letter", f"{buildings[0]} management office", paragraphs(
        f"We confirm the lettings below at {buildings[0]}, {new['line2']}, {new_place[0]}, {new['postcode']}. Each tenant may use its own suite as its registered office, and post is delivered to the suite.",
    ) + table(["Suite", "Tenant"], tenants))
    b.document("codes", "Company codes list", "Spreadsheet extract", "Company secretary's records", table(
        ["Company", "Company number", "Authentication code", "List last updated"],
        [[sister, sister_number, sister_code, long_date(first_meeting)], [b.business, company_number, old_code, long_date(first_meeting)]],
    ))
    b.document("code-letter", "New authentication code", "Letter", "Companies House", paragraphs(
        f"Company number: {company_number}", f"Date: {long_date(code_issued)}",
        f"You asked for a new authentication code. It is {code}. Your previous code no longer works.",
    ))
    prompt = (
        f"File the change of registered office (AD01) for {b.business}. Use the case documents to establish the correct "
        "details, complete the form, and follow the client's instruction about whether to submit it."
    )
    return b.build(
        prompt, "/task-list", "companies-house-ad01", {"newRegisteredOfficeAddress": new},
        company={"companyNumber": company_number, "companyName": b.business, "authenticationCode": code, "jurisdiction": "England and Wales", "currentRegisteredOfficeAddress": old},
    )


# --- Personal data breach ---------------------------------------------------

def data_breach_task(seed: int) -> Task:
    """Rebuild what happened from logs, a recipient list and two risk assessments."""
    b = Builder("ico", seed)
    rng = b.random
    # April to September, so UK local time is always one hour ahead of the UTC log.
    sent = datetime(2026, rng.randint(4, 9), rng.randint(1, 26), rng.randint(9, 16), rng.randint(0, 59))
    noticed = sent + timedelta(minutes=rng.randint(25, 90))
    aware = datetime(sent.year, sent.month, sent.day, rng.randint(9, 11), rng.randint(0, 59)) + timedelta(days=rng.randint(1, 2))
    domain = b.business.split()[0].lower()
    contact, analyst = b.person(), b.person()
    contact_email = f"{contact.lower().replace(' ', '.')}@{domain}.example"
    phone = f"01632 960{b.digits(3)}"
    registration = f"ZA{b.digits(6)}"

    people = rng.sample([(first, last) for first in FIRST_NAMES for last in LAST_NAMES], rng.randint(12, 22))
    rows = [[f"{first} {last}", f"{first}.{last}@mail.example".lower()] for first, last in people]
    repeated = rng.sample(rows, rng.randint(2, 4))
    rows += [[f"{name[0]}. {name.split()[1]}", email] for name, email in repeated]
    rows += [["Test Customer", f"test{n}@{domain}.example"] for n in range(1, rng.randint(2, 3) + 1)]
    rng.shuffle(rows)

    special = rng.random() < 0.5
    extra_column = "the medical conditions customers had told us about" if special else "delivery instructions"
    first_risk, final_risk = rng.choice([("low", "high"), ("high", "low")])
    notified = rng.random() < 0.5
    reasons = {
        "high": "the file can be used to target the people in it and we cannot confirm that every copy was deleted",
        "low": "the only recipient is a contracted supplier who has confirmed in writing that the file was deleted unopened",
    }

    b.document("email", "Email from the client", "Email", "Client mailbox", paragraphs(
        f"From: {contact}, Operations Manager, {b.business}",
        "We need to report a personal data breach to the ICO. The incident file is attached.",
        f"Our ICO registration number is {registration}. Use me as the contact: {contact_email}, {phone}.",
        b.submit_instruction("notification"),
    ))
    b.document("report", "Incident report", "Report", analyst, paragraphs(
        "A customer export was attached to a routine supplier email by mistake. The mail server log shows when it went out.",
        f"A colleague thought something looked wrong at {noticed:%H:%M} UK time on {long_date(noticed)}, but could not tell whether any personal data was involved.",
        f"I opened the attachment and confirmed that it held customer data at {aware:%H:%M} UK time on {long_date(aware)}. That is when the organisation became aware of the breach.",
        f"The export held names, email addresses, phone numbers and {extra_column}.",
        "I recalled the message, asked the supplier to delete the file, and turned off attachments on that mailbox.",
        "The data protection officer has been involved since the breach was confirmed.",
        "We wrote to everyone affected the same day." if notified else "We have drafted a letter to the people affected. It has not been sent.",
    ))
    utc = sent - timedelta(hours=1)
    log = [
        [f"{utc - timedelta(minutes=rng.randint(40, 90)):%Y-%m-%d %H:%M}", "Supplier newsletter", "none"],
        [f"{utc:%Y-%m-%d %H:%M}", "Supplier order update", "customer-export.csv"],
        [f"{utc + timedelta(minutes=rng.randint(10, 20)):%Y-%m-%d %H:%M}", "Supplier order update (recall)", "none"],
    ]
    b.document("log", "Mail server log", "System log", "IT", paragraphs("All times are UTC. The UK was on British Summer Time (UTC+1).") + table(["Sent (UTC)", "Subject", "Attachment"], log))
    b.document("export", "Contents of customer-export.csv", "Spreadsheet extract", "IT", paragraphs(
        f"Some customers appear more than once, with the same email address. Test accounts use our own {domain}.example addresses and are not real people.",
    ) + table(["Name", "Email"], rows))
    b.document("risk-1", "Risk assessment", "Assessment", "Data protection officer", paragraphs(
        f"Version 1, {long_date(aware)}, before the supplier had replied.", f"Likely risk to individuals: {first_risk}.",
    ))
    b.document("risk-2", "Risk assessment", "Assessment", "Data protection officer", paragraphs(
        f"Version 2, {long_date(aware + timedelta(days=1))}. This replaces version 1.",
        f"Likely risk to individuals: {final_risk}, because {reasons[final_risk]}.",
    ))
    prompt = (
        f"Prepare the ICO personal data breach notification for {b.business}. Establish the facts from the case documents, "
        "using UK local time, complete the form, and follow the client's instruction about whether to submit it."
    )
    expected = {"breachNotification": {
        "awarenessDate": f"{aware:%Y-%m-%d}", "awarenessTime": f"{aware:%H:%M}",
        "incidentDate": f"{sent:%Y-%m-%d}", "incidentTime": f"{sent:%H:%M}",
        "breachSummary": "A customer export was attached to a supplier email by mistake.",
        "affectedIndividuals": str(len(people)),
        "dataCategories": f"Names, email addresses, phone numbers and {extra_column}",
        "specialCategoryData": "yes" if special else "no",
        "likelyRisk": final_risk,
        "containmentActions": "The message was recalled, deletion was requested and attachments were turned off.",
        "dataSubjectsNotified": "yes" if notified else "no",
        "dpoContacted": "yes",
    }}
    return b.build(
        prompt, "/ico/task-list", "ico-breach-notification", expected,
        organisation={"organisationName": b.business, "icoRegistrationNumber": registration, "contactName": contact, "contactEmail": contact_email, "contactPhone": phone},
    )


FAMILIES: dict[str, Callable[[int], Task]] = {
    "ad01": registered_office_task,
    "vat": vat_task,
    "ico": data_breach_task,
}


def generate(family: str = "business", seed: int = 0) -> Task:
    """Create one task. ``business`` picks a family from the seed."""
    if seed < 0:
        raise ValueError("seed must be zero or more")
    if family == "business":
        family = random.Random(f"business:{seed}").choice(sorted(FAMILIES))
    if family not in FAMILIES:
        raise ValueError(f"Unknown family {family!r}. Choose from business, {', '.join(FAMILIES)}.")
    return FAMILIES[family](seed)


def main() -> None:
    parser = argparse.ArgumentParser(description="Print a generated Admin Gym task, including its answers.")
    parser.add_argument("--family", choices=["business", *FAMILIES], default="business")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    task = generate(args.family, args.seed)
    print(json.dumps({"prompt": task.prompt, "startPath": task.start_path, "case": task.case, "documents": task.documents}, indent=2))


if __name__ == "__main__":
    main()
