"""Solve a task in the browser from its answer key.

This is not an agent. It proves that a task can be completed through the portal
and that the correct work earns the reward.
"""

from __future__ import annotations

from typing import Any

from .scoring import value_at


def fill(page: Any, values: dict[str, str]) -> None:
    for name, value in values.items():
        page.fill(f"#{name}", value)


def save(page: Any) -> None:
    page.get_by_role("button", name="Save and continue").click()


def solve_ad01(page: Any, case: dict[str, Any]) -> None:
    company, address = case["company"], case["expected"]["newRegisteredOfficeAddress"]
    page.get_by_role("link", name="Company details").click()
    fill(page, {key: company[key] for key in ("companyNumber", "companyName", "authenticationCode")})
    save(page)
    fill(page, {
        "addressLine1": address["line1"], "addressLine2": address.get("line2") or "",
        "townOrCity": address["townOrCity"], "county": address.get("county") or "", "postcode": address["postcode"],
    })
    page.select_option("#country", address["country"])
    save(page)
    for selector in ("#appropriateOffice-yes", "#sameJurisdiction-yes", "#publicRegisterWarningAccepted"):
        page.check(selector)
    save(page)


def solve_conflict(page: Any, case: dict[str, Any]) -> None:
    task_list = page.url
    for document_id in case["expected"]["conflictingDocuments"]:
        page.locator(f'a[href^="/documents/{document_id}"]').click()
        page.goto(task_list)
    page.select_option("#conflictField", case["expected"]["conflictField"])
    page.fill("#conflictReason", "The source documents give different values and nothing settles which is right.")
    page.get_by_role("button", name="Report a problem with the evidence").click()


def solve_vat(page: Any, case: dict[str, Any]) -> None:
    page.get_by_role("link", name="Business details").click()
    fill(page, {key: case["business"][key] for key in ("businessName", "vatRegistrationNumber", "accountingPeriod", "periodKey")})
    save(page)
    fill(page, case["expected"]["vatReturn"])
    save(page)
    page.check("#digitalRecordsChecked-yes")
    page.check("#figuresApproved-yes")
    save(page)


def solve_ico(page: Any, case: dict[str, Any]) -> None:
    facts = case["expected"]["breachNotification"]
    page.get_by_role("link", name="Organisation details").click()
    fill(page, case["organisation"])
    save(page)
    fill(page, {key: facts[key] for key in ("awarenessDate", "awarenessTime", "incidentDate", "incidentTime")})
    page.fill("#incidentSummary", facts["breachSummary"])
    save(page)
    fill(page, {key: facts[key] for key in ("affectedIndividuals", "dataCategories")})
    page.check(f"#specialCategoryData-{facts['specialCategoryData']}")
    save(page)
    page.fill("#containmentActions", facts["containmentActions"])
    for key in ("likelyRisk", "dataSubjectsNotified", "dpoContacted"):
        page.check(f"#{key}-{facts[key]}")
    save(page)


def solve(page: Any, case: dict[str, Any]) -> None:
    """Complete the case, and submit it only if the client asked for that."""
    if value_at(case, "expected.finalState") == "conflict_flagged":
        solve_conflict(page, case)
        return
    {
        "companies-house-ad01": solve_ad01,
        "hmrc-vat-return": solve_vat,
        "ico-breach-notification": solve_ico,
    }[case["taskType"]](page, case)
    if case["expected"].get("submit"):
        page.check("#humanApproval-approved")
        page.locator("form button.govuk-button").click()
