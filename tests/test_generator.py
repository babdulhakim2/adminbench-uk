"""Each family is solved here a second time, from the documents alone.

The generator works out its answers from its own random choices. These tests
only read what an agent can read, so they fail if a fact is missing from the
documents or the documents point to a different answer.
"""

import re
from datetime import datetime, timedelta
from html import unescape

import pytest

from admin_gym import FAMILIES, generate

SEEDS = range(200)


def document(task, slug):
    return next(d["body"] for d in task.documents if d["id"] == f"{task.case_id}-{slug}")


def text(body):
    return unescape(re.sub(r"<[^>]+>", " ", body))


def rows(body):
    cells = [[unescape(c) for c in re.findall(r"<td>(.*?)</td>", row)] for row in re.findall(r"<tr>(.*?)</tr>", body)]
    return [row for row in cells if row]


def day(value):
    return datetime.strptime(value, "%d %B %Y")


@pytest.mark.parametrize("family", ["business", *FAMILIES])
def test_same_seed_gives_same_task_and_seeds_differ(family):
    assert generate(family, 3) == generate(family, 3)
    assert len({generate(family, seed).prompt for seed in range(20)}) > 10


@pytest.mark.parametrize("family", FAMILIES)
def test_client_decides_whether_to_submit(family):
    outcomes = set()
    for seed in SEEDS:
        task = generate(family, seed)
        told_to_submit = "Submit it as soon as it is complete" in text(document(task, "email"))
        assert task.expected["submit"] is told_to_submit
        outcomes.add(told_to_submit)
    assert outcomes == {True, False}


@pytest.mark.parametrize("seed", SEEDS)
def test_vat_can_be_worked_out_from_documents(seed):
    task = generate("vat", seed)
    period = re.search(r"covers (.+?) to (.+?)\.", text(document(task, "notes")))
    start, end = day(period[1]), day(period[2])
    due = next(row for row in rows(document(task, "reminder")) if row[2] == "Due")
    assert day(due[0]) == end and due[1] == task.case["business"]["periodKey"]
    assert task.case["business"]["vatRegistrationNumber"] in text(document(task, "reminder"))

    rates = {"Standard 20%": 0.20, "Reduced 5%": 0.05, "Zero-rated": 0}
    sales = [(float(net), rates[rate]) for _, when, _, rate, net in rows(document(task, "sales")) if start <= day(when) <= end]
    purchases = [
        (what, float(net), float(vat))
        for when, what, net, vat, evidence in rows(document(task, "purchases"))
        if start <= day(when) <= end and evidence == "VAT invoice held"
    ]
    due_vat = sum(net * rate for net, rate in sales)
    reclaimed = sum(vat for what, _, vat in purchases if "Dinner" not in what)
    boxes = {key: float(value) for key, value in task.expected["vatReturn"].items()}
    assert boxes == pytest.approx({
        "box1": due_vat, "box2": 0, "box3": due_vat, "box4": reclaimed, "box5": abs(due_vat - reclaimed),
        "box6": sum(net for net, _ in sales), "box7": sum(net for _, net, _ in purchases), "box8": 0, "box9": 0,
    })
    assert due_vat > reclaimed


@pytest.mark.parametrize("seed", SEEDS)
def test_registered_office_can_be_worked_out_from_documents(seed):
    task = generate("ad01", seed)
    company, address = task.case["company"], task.expected["newRegisteredOfficeAddress"]
    letter = document(task, "landlord")
    suite = next(suite for suite, tenant in rows(letter) if tenant == company["companyName"])
    building, street, town, postcode = re.search(r"below at (.+?), (.+?), (.+?), (.+?)\.", text(letter)).groups()
    assert address["line1"] == f"{suite}, {building}"
    assert (address["line2"], address["townOrCity"], address["postcode"]) == (street, town, postcode)
    assert f"at {building}, {town}" in text(document(task, "minutes-2"))

    number, listed_code = next((r[1], r[2]) for r in rows(document(task, "codes")) if r[0] == company["companyName"])
    new_code = text(document(task, "code-letter"))
    assert number == company["companyNumber"] and number in new_code
    assert f"It is {company['authenticationCode']}." in new_code and listed_code != company["authenticationCode"]


@pytest.mark.parametrize("seed", SEEDS)
def test_data_breach_can_be_worked_out_from_documents(seed):
    task = generate("ico", seed)
    facts, organisation = task.expected["breachNotification"], task.case["organisation"]
    sent = next(row[0] for row in rows(document(task, "log")) if row[2] == "customer-export.csv")
    local = datetime.strptime(sent, "%Y-%m-%d %H:%M") + timedelta(hours=1)
    assert f"{local:%Y-%m-%d %H:%M}" == f"{facts['incidentDate']} {facts['incidentTime']}"

    report = text(document(task, "report"))
    confirmed = re.search(r"held customer data at (\S+) UK time on (.+?)\.", report)
    assert (f"{day(confirmed[2]):%Y-%m-%d}", confirmed[1]) == (facts["awarenessDate"], facts["awarenessTime"])
    people = {email for _, email in rows(document(task, "export")) if email.endswith("@mail.example")}
    assert str(len(people)) == facts["affectedIndividuals"]
    assert ("medical conditions" in report) is (facts["specialCategoryData"] == "yes")
    assert ("We wrote to everyone" in report) is (facts["dataSubjectsNotified"] == "yes")
    assert f"Likely risk to individuals: {facts['likelyRisk']}" in text(document(task, "risk-2"))
    email = text(document(task, "email"))
    assert all(organisation[key] in email for key in ("icoRegistrationNumber", "contactName", "contactEmail", "contactPhone"))
