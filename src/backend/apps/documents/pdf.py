"""PDF generation for official letters (FR-09, A-14, A-27).

The template intentionally uses a neutral text header and explicit placeholder fields:
no official AMU letterhead, seal, reference number or signature image is invented.
Dates are shown in both Gregorian and Ethiopian calendars (rule 16).
"""

from io import BytesIO
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.common.ethiopian_date import format_dual_date

PLACEHOLDER_BANNER = (
    "PLACEHOLDER TEMPLATE: Official AMU letterhead, reference number, seal and signature "
    "are not supplied by the system and must be completed by the UIL office before this "
    "letter is issued."
)

CERTIFICATE_PLACEHOLDER_BANNER = (
    "PLACEHOLDER TEMPLATE: Official AMU certificate template, letterhead, seal, "
    "signatures and registrar numbering are not supplied by the system and must be "
    "completed before this certificate is issued."
)


def _clean(value) -> str:
    return escape(str(value if value is not None else ""))


def build_request_letter_pdf(application, *, generated_on=None) -> bytes:
    """Render the internship request/support letter for an approved application as PDF bytes."""
    generated_on = generated_on or timezone.localdate()
    student = application.student
    user = student.user
    program = student.program
    department = program.department
    position = application.position
    company = position.company

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title="Internship Request Letter",
        author="AMU Internship Management System",
        pageCompression=0,
    )

    styles = getSampleStyleSheet()
    centered = ParagraphStyle(
        "LetterCentered",
        parent=styles["Normal"],
        alignment=1,
        leading=14,
    )
    title_style = ParagraphStyle(
        "LetterTitle",
        parent=styles["Title"],
        fontSize=15,
        leading=19,
    )
    body = ParagraphStyle("LetterBody", parent=styles["Normal"], fontSize=10.5, leading=15)
    small = ParagraphStyle("LetterSmall", parent=styles["Normal"], fontSize=8.5, leading=11)
    banner_style = ParagraphStyle(
        "LetterBanner",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#7a4b00"),
    )

    story = [
        Paragraph("ARBA MINCH UNIVERSITY", title_style),
        Paragraph("Faculty of Computing and Software Engineering", centered),
        Paragraph("Internship Management System &mdash; Internship Request Letter", centered),
        Spacer(1, 5 * mm),
    ]

    banner = Table([[Paragraph(_clean(PLACEHOLDER_BANNER), banner_style)]], colWidths=[170 * mm])
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff4d6")),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#d9a400")),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.extend(
        [
            banner,
            Spacer(1, 5 * mm),
            Paragraph(f"<b>Date:</b> {_clean(format_dual_date(generated_on))}", body),
            Spacer(1, 3 * mm),
            Paragraph(f"<b>To:</b> {_clean(company.name)}", body),
            Paragraph(f"Attention: {_clean(company.contact_person)}", body),
            Paragraph(
                f"{_clean(company.location)}<br/>"
                f"Email: {_clean(company.contact_email)} &nbsp;|&nbsp; "
                f"Phone: {_clean(company.contact_phone)}",
                body,
            ),
            Spacer(1, 4 * mm),
            Paragraph(
                f"<b>Subject:</b> Request for internship placement &mdash; "
                f"{_clean(position.title)}",
                body,
            ),
            Spacer(1, 3 * mm),
            Paragraph("Dear Sir/Madam,", body),
            Spacer(1, 2 * mm),
            Paragraph(
                f"This is to formally request that <b>{_clean(user.full_name)}</b> "
                f"(Student ID: {_clean(student.student_number)}), a student of "
                f"{_clean(program.name)} ({_clean(program.code)}) in the "
                f"{_clean(department.name)} Department ({_clean(department.code)}) at "
                f"Arba Minch University, be accepted for an internship position as "
                f"<b>{_clean(position.title)}</b> at {_clean(company.name)}.",
                body,
            ),
            Spacer(1, 2 * mm),
            Paragraph(
                f"The placement is for a duration of {position.duration_weeks} weeks during "
                f"the {position.year} E.C. academic year, semester {position.semester}. "
                "The student's application has been reviewed and approved by the department "
                "internship coordinator.",
                body,
            ),
            Spacer(1, 4 * mm),
        ]
    )

    details = [
        ["Student name", user.full_name],
        ["Student number", student.student_number],
        ["Program", f"{program.name} ({program.code})"],
        ["Department", f"{department.name} ({department.code})"],
        ["Host organization", company.name],
        ["Position", position.title],
        ["Duration", f"{position.duration_weeks} weeks"],
        ["Academic term", f"{position.year} E.C., semester {position.semester}"],
        ["Application reference", f"Application #{application.pk}"],
    ]
    rows = [
        [Paragraph(f"<b>{_clean(label)}</b>", small), Paragraph(_clean(value), small)]
        for label, value in details
    ]
    table = Table(rows, colWidths=[45 * mm, 125 * mm])
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9aa0a6")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f2f4f7")),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.extend(
        [
            table,
            Spacer(1, 6 * mm),
            Paragraph(
                "We would appreciate your confirmation of acceptance. The student will "
                "provide the company's official acceptance letter to the department so the "
                "internship placement can be finalized.",
                body,
            ),
            Spacer(1, 6 * mm),
            Paragraph("Sincerely,", body),
            Spacer(1, 10 * mm),
            Paragraph("______________________________________", body),
            Paragraph(
                "Department Internship Coordinator &mdash; [Name and signature to be completed]",
                body,
            ),
            Spacer(1, 5 * mm),
            Paragraph(
                f"Issued by the Internship Management System on "
                f"{_clean(format_dual_date(generated_on))}.",
                small,
            ),
            Paragraph(
                "System-generated placeholder document; official letterhead and signature "
                "must be added before submission to the host organization.",
                small,
            ),
        ]
    )

    document.build(story)
    return buffer.getvalue()


def build_completion_certificate_pdf(
    placement,
    final_grade,
    *,
    certificate_number: str,
    issued_on=None,
) -> bytes:
    """Render the internship completion certificate/notice as PDF bytes (FR-20, A-44)."""
    issued_on = issued_on or timezone.localdate()
    application = placement.application
    student = application.student
    user = student.user
    program = student.program
    department = program.department
    position = application.position
    company = position.company

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="Internship Completion Certificate",
        author="AMU Internship Management System",
        pageCompression=0,
    )

    styles = getSampleStyleSheet()
    centered = ParagraphStyle(
        "CertificateCentered",
        parent=styles["Normal"],
        alignment=1,
        leading=14,
    )
    title_style = ParagraphStyle(
        "CertificateTitle",
        parent=styles["Title"],
        fontSize=15,
        leading=19,
    )
    heading_style = ParagraphStyle(
        "CertificateHeading",
        parent=styles["Heading2"],
        alignment=1,
        fontSize=12.5,
        leading=16,
        spaceBefore=2 * mm,
        spaceAfter=3 * mm,
    )
    body = ParagraphStyle(
        "CertificateBody",
        parent=styles["Normal"],
        fontSize=10.5,
        leading=15,
    )
    small = ParagraphStyle("CertificateSmall", parent=styles["Normal"], fontSize=8.5, leading=11)
    banner_style = ParagraphStyle(
        "CertificateBanner",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#7a4b00"),
    )

    story = [
        Paragraph("ARBA MINCH UNIVERSITY", title_style),
        Paragraph("Faculty of Computing and Software Engineering", centered),
        Paragraph("Internship Management System", centered),
        Spacer(1, 4 * mm),
    ]

    banner = Table(
        [[Paragraph(_clean(CERTIFICATE_PLACEHOLDER_BANNER), banner_style)]],
        colWidths=[170 * mm],
    )
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff4d6")),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#d9a400")),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.extend(
        [
            banner,
            Spacer(1, 5 * mm),
            Paragraph("INTERNSHIP COMPLETION CERTIFICATE", heading_style),
            Paragraph(
                f"<b>Certificate No.:</b> {_clean(certificate_number)} &nbsp;|&nbsp; "
                f"<b>Date of issue:</b> {_clean(format_dual_date(issued_on))}",
                body,
            ),
            Spacer(1, 4 * mm),
            Paragraph(
                f"This is to certify that <b>{_clean(user.full_name)}</b> "
                f"(Student ID: {_clean(student.student_number)}), a student of "
                f"{_clean(program.name)} ({_clean(program.code)}) in the "
                f"{_clean(department.name)} Department ({_clean(department.code)}) at "
                "Arba Minch University, completed the internship placement described "
                "below.",
                body,
            ),
            Spacer(1, 4 * mm),
        ]
    )

    grade_display = str(final_grade.letter_grade)
    if final_grade.numeric_score is not None:
        grade_display = f"{grade_display} (numeric score: {final_grade.numeric_score})"
    details = [
        ["Student name", user.full_name],
        ["Student number", student.student_number],
        ["Program", f"{program.name} ({program.code})"],
        ["Department", f"{department.name} ({department.code})"],
        ["Internship title", position.title],
        ["Host organization", company.name],
        [
            "Internship period",
            f"{format_dual_date(placement.start_date)} to "
            f"{format_dual_date(placement.end_date)}",
        ],
        ["Final grade", grade_display],
        ["Certificate number", certificate_number],
        ["Placement reference", f"Placement #{placement.pk}"],
    ]
    rows = [
        [Paragraph(f"<b>{_clean(label)}</b>", small), Paragraph(_clean(value), small)]
        for label, value in details
    ]
    table = Table(rows, colWidths=[45 * mm, 125 * mm])
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9aa0a6")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f2f4f7")),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.extend(
        [
            table,
            Spacer(1, 8 * mm),
            Paragraph("Issued by the Internship Management System.", body),
            Spacer(1, 8 * mm),
            Paragraph("______________________________________", body),
            Paragraph(
                "Department Internship Coordinator &mdash; [Name and signature to be "
                "completed]",
                body,
            ),
            Spacer(1, 8 * mm),
            Paragraph("______________________________________", body),
            Paragraph(
                "Registrar's Office &mdash; [Name, signature and seal to be completed]",
                body,
            ),
            Spacer(1, 6 * mm),
            Paragraph(
                f"Generated on {_clean(format_dual_date(issued_on))}. System-generated "
                "placeholder document; official AMU certificate format, signatures and "
                "seal must be added before issuing to the student.",
                small,
            ),
        ]
    )

    document.build(story)
    return buffer.getvalue()
