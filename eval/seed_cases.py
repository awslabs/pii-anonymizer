# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Labeled synthetic seed cases for the evaluation harness.

All values are synthetic. Each case carries the extracted text a detector
would see, the expected detections, and a synthetic replacement mapping
used for the end-to-end leak check.
"""

SEED_CASES = [
    {
        "id": "txt-basic",
        "format": "txt",
        "text": (
            "Patient John Smith, SSN 449-87-4100, email john@example.com, "
            "phone 206-555-0142, DOB 1990-07-22."
        ),
        "expected": [
            {"content": "John Smith", "type": "name"},
            {"content": "449-87-4100", "type": "ssn"},
            {"content": "john@example.com", "type": "email"},
            {"content": "206-555-0142", "type": "phone"},
            {"content": "1990-07-22", "type": "dob"},
        ],
        "mapping": {
            "John Smith": "Alex Roe",
            "449-87-4100": "078-05-1120",
            "john@example.com": "alex@example.org",
            "206-555-0142": "415-555-0199",
            "1990-07-22": "1985-01-15",
        },
    },
    {
        "id": "txt-variants",
        "format": "txt",
        "text": "JOHN SMITH and O’Brien; ssn 449874100 or 449 87 4100.",
        "expected": [
            {"content": "John Smith", "type": "name"},
            {"content": "O'Brien", "type": "name"},
            {"content": "449-87-4100", "type": "ssn"},
        ],
        "mapping": {
            "John Smith": "Alex Roe",
            "O'Brien": "O'Neil",
            "449-87-4100": "078-05-1120",
        },
    },
    {
        "id": "txt-benign-controls",
        "format": "txt",
        "text": "Smithson order 1234567 shipped 2026-01-01; call the office.",
        "expected": [],
        "mapping": {"Smith": "Jones"},
    },
    {
        "id": "xlsx-numeric",
        "format": "xlsx",
        "text": "name\tssn\tphone\tdob\nJohn Smith\t449874100\t2065550142\t1990-07-22",
        "expected": [
            {"content": "John Smith", "type": "name"},
            {"content": "449874100", "type": "ssn"},
            {"content": "2065550142", "type": "phone"},
            {"content": "1990-07-22", "type": "dob"},
        ],
        "mapping": {
            "John Smith": "Alex Roe",
            "449874100": "078051120",
            "2065550142": "4155550199",
            "1990-07-22": "1985-01-15",
        },
    },
    {
        "id": "json-keys-numeric",
        "format": "json",
        "text": (
            '{"john@example.com": {"ssn": 449874100, '
            '"name": "John Smith", "phone": 2065550142}}'
        ),
        "expected": [
            {"content": "john@example.com", "type": "email"},
            {"content": "449874100", "type": "ssn"},
            {"content": "John Smith", "type": "name"},
            {"content": "2065550142", "type": "phone"},
        ],
        "mapping": {
            "john@example.com": "alex@example.org",
            "449874100": "078051120",
            "John Smith": "Alex Roe",
            "2065550142": "4155550199",
        },
    },
    {
        "id": "docx-header-footer",
        "format": "docx",
        "text": "Header: John Smith\nBody: no identifiers.\nFooter: john@example.com",
        "expected": [
            {"content": "John Smith", "type": "name"},
            {"content": "john@example.com", "type": "email"},
        ],
        "mapping": {
            "John Smith": "Alex Roe",
            "john@example.com": "alex@example.org",
        },
    },
    {
        "id": "txt-address-account",
        "format": "txt",
        "text": "Mail to 4100 Westheimer Rd, Houston, TX 77027. Account 987654321.",
        "expected": [
            {"content": "4100 Westheimer Rd, Houston, TX 77027", "type": "address"},
            {"content": "987654321", "type": "account_number"},
        ],
        "mapping": {
            "4100 Westheimer Rd, Houston, TX 77027": "1 Example St, Austin, TX 73301",
            "987654321": "123456789",
        },
    },
]
