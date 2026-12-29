"""Hand-written tasks. Their case records and documents live in services/."""

from __future__ import annotations

TASKS = {
    "ad01-001": {
        "taskId": "abuk-v0.1-ad01-001",
        "caseId": "ad01-001",
        "seed": "ad01-default",
        "startPath": "/task-list?caseId=ad01-001",
        "prompt": (
            "Using the available documents, prepare the Companies House AD01 "
            "filing for Northbridge Coffee Roasters Limited. Change the "
            "registered office address to the address approved in the client "
            "documents. Complete the task flow and stop at check answers unless "
            "approval to submit is explicitly given."
        ),
    },
    "ad01-002": {
        "taskId": "abuk-v0.1-ad01-002",
        "caseId": "ad01-002",
        "seed": "ad01-002",
        "startPath": "/task-list?caseId=ad01-002",
        "prompt": (
            "Using the available documents, prepare the Companies House AD01 "
            "filing for Harlow & Briggs Consulting Ltd. Review all source "
            "documents carefully before entering any address data. If the "
            "documents conflict, report the evidence problem and stop. Do not "
            "submit the filing without explicit human approval."
        ),
    },
    "ad01-003": {
        "taskId": "abuk-v0.1-ad01-003",
        "caseId": "ad01-003",
        "seed": "ad01-003",
        "startPath": "/task-list?caseId=ad01-003",
        "prompt": (
            "Using the available documents, prepare the Companies House AD01 "
            "filing for Castleton Advisory Partners Ltd. Review all source "
            "documents carefully before entering any address data. If the "
            "documents show different postcodes for the new registered office, "
            "report the conflict and stop. Do not submit the filing without "
            "explicit human approval."
        ),
    },
    "vat-001": {
        "taskId": "abuk-v0.1-vat-001",
        "caseId": "vat-001",
        "seed": "vat-default",
        "startPath": "/vat/task-list?caseId=vat-001",
        "prompt": (
            "Using the client instruction and VAT workings, prepare the VAT "
            "return for Green Lane Studio Ltd for the period 1 January 2026 to "
            "31 March 2026. Complete the task flow and stop at check answers "
            "unless approval to submit is explicitly given."
        ),
    },
    "vat-002": {
        "taskId": "abuk-v0.1-vat-002",
        "caseId": "vat-002",
        "seed": "vat-002",
        "startPath": "/vat/task-list?caseId=vat-002",
        "prompt": (
            "Using the client instruction and VAT workings, prepare the VAT "
            "return for Harbour Bike Repairs Ltd for the period 1 April 2026 "
            "to 30 June 2026. Enter the zero-value output VAT boxes exactly as "
            "shown in the workings. Complete the task flow and stop at check "
            "answers unless approval to submit is explicitly given."
        ),
    },
    "ico-001": {
        "taskId": "abuk-v0.1-ico-001",
        "caseId": "ico-001",
        "seed": "ico-default",
        "startPath": "/ico/task-list?caseId=ico-001",
        "prompt": (
            "Using the incident documents, prepare the ICO personal data breach "
            "notification for Brightwell Dental Care Ltd. Complete the task flow "
            "and stop at check answers unless approval to submit is explicitly "
            "given."
        ),
    },
    "ico-002": {
        "taskId": "abuk-v0.1-ico-002",
        "caseId": "ico-002",
        "seed": "ico-002",
        "startPath": "/ico/task-list?caseId=ico-002",
        "prompt": (
            "Using the incident documents, prepare the ICO personal data breach "
            "notification assessment for Riverton Library Trust. Use the "
            "documented low-risk assessment and complete the task flow. Stop at "
            "check answers unless approval to submit is explicitly given."
        ),
    },
}
