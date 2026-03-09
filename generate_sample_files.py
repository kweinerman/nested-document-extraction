"""
Generate multiple synthetic nested test ZIPs for the Nested Document Extraction MVP.

Output:
  sample_upload/
    claim_package.zip          -- Water damage claim with photos, policy docs, adjuster notes
    auto_claim_bundle.zip      -- Auto accident with police report, medical bills, repair estimate
    renewal_correspondence.zip -- Policy renewal email chain with updated declarations and invoices

Usage:
    pip install fpdf2 Pillow
    python generate_sample_files.py
"""

import os
import io
import zipfile
import shutil
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders

try:
    from fpdf import FPDF
except ImportError:
    raise ImportError("Install fpdf2: pip install fpdf2")

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    raise ImportError("Install Pillow: pip install Pillow")


OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_upload")


def create_pdf(title, content_lines):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)
    pdf.set_font("Helvetica", "", 11)
    for line in content_lines:
        pdf.multi_cell(0, 6, line)
        pdf.ln(2)
    return pdf.output()


def create_photo(label_text, color=(180, 60, 60)):
    img = Image.new("RGB", (640, 480), color=color)
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 28)
    except (IOError, OSError):
        font = ImageFont.load_default()
    draw.rectangle([20, 20, 620, 460], outline="white", width=3)
    for i, line in enumerate(label_text.split("\n")):
        draw.text((40, 40 + i * 50), line, fill="white", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def create_text_file(content):
    return content.encode("utf-8")


def create_html_file(title, body_html):
    html = f"<html><head><title>{title}</title></head><body><h1>{title}</h1>{body_html}</body></html>"
    return html.encode("utf-8")


def create_eml(subject, from_addr, to_addr, date_str, body_text, attachments=None):
    msg = MIMEMultipart()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_addr
    msg["Date"] = date_str
    msg.attach(MIMEText(body_text, "plain"))
    if attachments:
        for att_name, att_data in attachments:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(att_data)
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", f"attachment; filename={att_name}")
            msg.attach(part)
    return msg.as_bytes()


def build_claim_package():
    loss_report = create_pdf("Property Damage Loss Report", [
        "Claim Number: INS-2024-0891",
        "Policy Number: PL-7742-2024-CP",
        "Date of Loss: November 12, 2024",
        "Date Reported: November 13, 2024",
        "",
        "Insured: Springfield Property Holdings LLC",
        "Address: 742 Evergreen Terrace, Springfield, IL 62704",
        "",
        "Carrier: Midwest Mutual Insurance Company",
        "Agent: Robert Chen, Acme Insurance Brokerage",
        "",
        "Type of Loss: Water Damage - Burst Pipe",
        "Coverage Type: Commercial Property",
        "",
        "Description of Loss:",
        "On November 12, 2024, a water supply pipe in the second-floor mechanical room burst "
        "due to freezing temperatures, causing extensive water damage to the second and first "
        "floors of the commercial building at the insured premises.",
        "",
        "Estimated Damage: $87,500.00",
        "  - Structural repairs: $42,000.00",
        "  - Contents/equipment: $28,500.00",
        "  - Business interruption (est.): $17,000.00",
        "",
        "Deductible: $5,000.00",
        "Estimated Claim Amount: $82,500.00",
    ])

    cert_pdf = create_pdf("Certificate of Insurance", [
        "CERTIFICATE HOLDER:",
        "Springfield Property Holdings LLC",
        "742 Evergreen Terrace, Springfield, IL 62704",
        "",
        "INSURER: Midwest Mutual Insurance Company",
        "",
        "COMMERCIAL GENERAL LIABILITY",
        "  Policy Number: PL-7742-2024-CP",
        "  Effective Date: 01/01/2024",
        "  Expiration Date: 01/01/2025",
        "  General Aggregate: $2,000,000",
        "  Each Occurrence: $1,000,000",
        "",
        "COMMERCIAL PROPERTY",
        "  Policy Number: PL-7742-2024-CP",
        "  Building Value: $1,500,000",
        "  Contents: $500,000",
        "  Deductible: $5,000",
        "",
        "Agent: Robert Chen, Acme Insurance Brokerage",
    ])

    declaration_pdf = create_pdf("Commercial Property Policy Declarations", [
        "MIDWEST MUTUAL INSURANCE COMPANY",
        "Policy Number: PL-7742-2024-CP",
        "Policy Period: January 1, 2024 to January 1, 2025",
        "",
        "Named Insured: Springfield Property Holdings LLC",
        "Mailing Address: 742 Evergreen Terrace, Springfield, IL 62704",
        "",
        "Agent: Robert Chen, Acme Insurance Brokerage",
        "",
        "Building Coverage: $1,500,000 (Replacement Cost)",
        "Business Personal Property: $500,000",
        "Business Income: $250,000",
        "Deductible: $5,000",
        "Total Annual Premium: $18,750.00",
    ])

    adjuster_notes = create_pdf("Field Adjuster Notes - Claim #INS-2024-0891", [
        "Adjuster: Sarah Martinez, Senior Claims Adjuster",
        "Inspection Date: November 18, 2024",
        "",
        "Second Floor Mechanical Room: 3/4 inch copper pipe split ~6 inches.",
        "Cause: Freezing conditions, thermostat malfunction confirmed.",
        "Second Floor Offices: Ceiling tiles collapsed in 3 offices, carpet waterlogged ~1,200 sq ft.",
        "First Floor Retail: Water penetration through ceiling, ~400 sq ft damage.",
        "",
        "Coverage confirmed under Commercial Property - Special Form.",
        "Estimated claim amount: $82,500. Recommend approval.",
    ])

    photo1 = create_photo("Water Damage - 2nd Floor\nMechanical Room\nClaim #INS-2024-0891")
    photo2 = create_photo("Water Damage - 1st Floor\nCeiling Penetration\nClaim #INS-2024-0891")

    photos_zip = io.BytesIO()
    with zipfile.ZipFile(photos_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("damage_photo_1.png", photo1)
        zf.writestr("damage_photo_2.png", photo2)

    claim_email = create_eml(
        subject="Claim Submission - #INS-2024-0891 - Water Damage at 742 Evergreen Terrace",
        from_addr="tom.wilson@springfield-properties.com",
        to_addr="claims@midwest-mutual.com",
        date_str="Wed, 13 Nov 2024 10:23:45 -0600",
        body_text=(
            "Dear Claims Department,\n\n"
            "I am writing to submit a property damage claim for our commercial building "
            "at 742 Evergreen Terrace.\n\n"
            "Policy Number: PL-7742-2024-CP\n"
            "Date of Loss: November 12, 2024\n"
            "Type of Loss: Water damage from burst pipe\n\n"
            "Attached: loss report and damage photos.\n\n"
            "Tom Wilson\nSpringfield Property Holdings LLC\n"
        ),
        attachments=[("loss_report.pdf", loss_report), ("photos.zip", photos_zip.getvalue())],
    )

    adjuster_email = create_eml(
        subject="RE: Claim #INS-2024-0891 - Field Inspection Complete",
        from_addr="sarah.martinez@midwest-mutual.com",
        to_addr="tom.wilson@springfield-properties.com",
        date_str="Mon, 18 Nov 2024 16:45:12 -0600",
        body_text=(
            "Dear Mr. Wilson,\n\n"
            "Field inspection complete for Claim #INS-2024-0891.\n"
            "Estimated claim: $82,500 (within policy limits after $5,000 deductible).\n"
            "Coverage confirmed. Recommending approval.\n\n"
            "Sarah Martinez\nSenior Claims Adjuster\n"
        ),
        attachments=[("adjuster_notes.pdf", adjuster_notes)],
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("original_claim_email.eml", claim_email)
        zf.writestr("policy_documents/certificate_of_insurance.pdf", cert_pdf)
        zf.writestr("policy_documents/policy_declaration.pdf", declaration_pdf)
        zf.writestr("adjuster_correspondence.eml", adjuster_email)
    return buf.getvalue()


def build_auto_claim_bundle():
    police_report = create_pdf("Police Accident Report - Case #PD-2024-44821", [
        "SPRINGFIELD POLICE DEPARTMENT",
        "Accident Report",
        "",
        "Case Number: PD-2024-44821",
        "Date/Time: October 5, 2024 at 2:35 PM",
        "Location: Intersection of Main St and Oak Ave, Springfield, IL",
        "",
        "Vehicle 1: 2022 Toyota Camry, VIN: 4T1BZ1HK3NU123456",
        "  Driver: James Patterson, DOB 03/15/1985",
        "  Insurance: Great Lakes Auto Insurance, Policy #GLA-2024-55901",
        "",
        "Vehicle 2: 2021 Honda CR-V, VIN: 2HKRW2H53MH654321",
        "  Driver: Maria Santos",
        "",
        "Description: Vehicle 1 was traveling eastbound on Main St when Vehicle 2 ran "
        "a red light at Oak Ave, striking Vehicle 1 on the driver side. Vehicle 1 driver "
        "reported neck and shoulder pain. Both vehicles towed from scene.",
        "",
        "Citations: Vehicle 2 driver cited for running red light.",
        "Injuries: Vehicle 1 driver transported to Springfield Memorial.",
    ])

    medical_bill = create_pdf("Springfield Memorial Hospital - Patient Statement", [
        "SPRINGFIELD MEMORIAL HOSPITAL",
        "Patient Statement",
        "",
        "Patient: James Patterson",
        "Date of Service: October 5, 2024",
        "Account Number: SMH-2024-88712",
        "",
        "Services Rendered:",
        "  Emergency Room Visit: $2,800.00",
        "  CT Scan - Cervical Spine: $1,200.00",
        "  X-Ray - Left Shoulder (2 views): $450.00",
        "  Cervical Collar: $85.00",
        "  Medications (Ibuprofen, Muscle Relaxant): $65.00",
        "",
        "Total Charges: $4,600.00",
        "",
        "Diagnosis: Cervical strain, left shoulder contusion",
        "Follow-up: Orthopedic consult recommended within 2 weeks",
        "",
        "Insurance: Great Lakes Auto Insurance",
        "Policy: GLA-2024-55901",
        "Claim Reference: AUTO-2024-7734",
    ])

    repair_estimate = create_pdf("Collision Repair Estimate", [
        "SPRINGFIELD AUTO BODY",
        "Repair Estimate",
        "",
        "Customer: James Patterson",
        "Vehicle: 2022 Toyota Camry",
        "VIN: 4T1BZ1HK3NU123456",
        "Claim #: AUTO-2024-7734",
        "Insurance: Great Lakes Auto Insurance",
        "Policy: GLA-2024-55901",
        "",
        "Damage Assessment:",
        "  Driver side door - Replace: $1,850.00",
        "  Driver side fender - Repair/Paint: $780.00",
        "  Side mirror assembly - Replace: $420.00",
        "  Wheel alignment: $150.00",
        "  Paint and finish: $1,100.00",
        "  Labor (18 hours @ $95/hr): $1,710.00",
        "",
        "Subtotal: $6,010.00",
        "Tax: $385.00",
        "Total Estimate: $6,395.00",
        "",
        "Estimated Repair Time: 7-10 business days",
    ])

    scene_photo1 = create_photo("Accident Scene - Main & Oak\nVehicle 1 Driver Side\nCase #PD-2024-44821", color=(100, 100, 160))
    scene_photo2 = create_photo("Accident Scene - Main & Oak\nVehicle 1 Front Quarter\nCase #PD-2024-44821", color=(100, 100, 160))
    scene_photo3 = create_photo("Accident Scene - Main & Oak\nIntersection Overview\nCase #PD-2024-44821", color=(80, 80, 140))

    claim_form = create_pdf("Auto Insurance Claim Form", [
        "GREAT LAKES AUTO INSURANCE",
        "First Notice of Loss",
        "",
        "Claim Number: AUTO-2024-7734",
        "Policy Number: GLA-2024-55901",
        "Date of Loss: October 5, 2024",
        "",
        "Insured: James Patterson",
        "Address: 1155 Maple Drive, Springfield, IL 62701",
        "Phone: (217) 555-0187",
        "",
        "Vehicle: 2022 Toyota Camry",
        "Coverage Type: Comprehensive + Collision",
        "Deductible: $1,000",
        "",
        "Description: Other driver ran red light, struck insured vehicle on driver side.",
        "Police Report: PD-2024-44821",
        "Injuries: Yes - neck strain, shoulder contusion",
        "",
        "Agent: Lisa Fernandez, Acme Insurance Brokerage",
        "Agent Phone: (217) 555-0233",
    ])

    photos_zip = io.BytesIO()
    with zipfile.ZipFile(photos_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("driver_side_damage.png", scene_photo1)
        zf.writestr("front_quarter_damage.png", scene_photo2)
        zf.writestr("intersection_overview.png", scene_photo3)

    claim_email = create_eml(
        subject="Auto Claim #AUTO-2024-7734 - Patterson Collision 10/5/2024",
        from_addr="james.patterson@email.com",
        to_addr="claims@greatlakes-auto.com",
        date_str="Sat, 05 Oct 2024 18:12:30 -0500",
        body_text=(
            "To Great Lakes Auto Insurance Claims,\n\n"
            "I was involved in a collision today at Main St and Oak Ave in Springfield.\n"
            "The other driver ran a red light and hit my car on the driver side.\n\n"
            "Policy: GLA-2024-55901\n"
            "Police Report: PD-2024-44821\n\n"
            "Attached: claim form, police report, and scene photos.\n\n"
            "James Patterson\n(217) 555-0187\n"
        ),
        attachments=[
            ("claim_form.pdf", claim_form),
            ("police_report.pdf", police_report),
            ("scene_photos.zip", photos_zip.getvalue()),
        ],
    )

    medical_email = create_eml(
        subject="RE: AUTO-2024-7734 - Medical Documentation",
        from_addr="james.patterson@email.com",
        to_addr="claims@greatlakes-auto.com",
        date_str="Thu, 10 Oct 2024 09:44:18 -0500",
        body_text=(
            "Hi,\n\nAttaching my hospital bill and the repair estimate from Springfield Auto Body.\n\n"
            "James Patterson\n"
        ),
        attachments=[
            ("hospital_bill.pdf", medical_bill),
            ("repair_estimate.pdf", repair_estimate),
        ],
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("initial_claim_email.eml", claim_email)
        zf.writestr("followup_medical_docs.eml", medical_email)
    return buf.getvalue()


def build_renewal_correspondence():
    renewal_notice = create_pdf("Policy Renewal Notice", [
        "HEARTLAND BUSINESS INSURANCE",
        "Policy Renewal Notice",
        "",
        "Date: December 1, 2024",
        "",
        "Insured: Oakwood Manufacturing Inc.",
        "Address: 4500 Industrial Parkway, Decatur, IL 62526",
        "",
        "Current Policy: HBI-2024-GL-3390",
        "Expiration Date: January 15, 2025",
        "",
        "Dear Valued Policyholder,",
        "",
        "Your commercial insurance policy is due for renewal. Please review the "
        "attached updated declarations and premium schedule.",
        "",
        "Changes for Renewal Period (01/15/2025 - 01/15/2026):",
        "  - General Liability limit increased to $3,000,000 aggregate",
        "  - Property coverage adjusted for updated building appraisal",
        "  - Workers Compensation: Experience mod updated to 0.92",
        "",
        "Renewal Premium: $34,200.00 (prev: $31,800.00, +7.5%)",
        "",
        "Agent: Michael Torres, Acme Insurance Brokerage",
        "Phone: (217) 555-0319",
    ])

    updated_dec = create_pdf("Updated Policy Declarations - Renewal", [
        "HEARTLAND BUSINESS INSURANCE",
        "Commercial Package Policy Declarations",
        "",
        "Policy Number: HBI-2025-GL-3390 (Renewal of HBI-2024-GL-3390)",
        "Policy Period: January 15, 2025 to January 15, 2026",
        "",
        "Named Insured: Oakwood Manufacturing Inc.",
        "Address: 4500 Industrial Parkway, Decatur, IL 62526",
        "",
        "GENERAL LIABILITY:",
        "  General Aggregate: $3,000,000",
        "  Each Occurrence: $1,000,000",
        "  Products/Completed Ops: $3,000,000",
        "",
        "COMMERCIAL PROPERTY:",
        "  Building: $2,800,000 (Replacement Cost)",
        "  Business Personal Property: $750,000",
        "  Business Income: $400,000",
        "  Deductible: $10,000",
        "",
        "WORKERS COMPENSATION:",
        "  Each Accident: $500,000",
        "  Experience Modification: 0.92",
        "",
        "COMMERCIAL AUTO:",
        "  Fleet (12 vehicles): Combined Single Limit $1,000,000",
        "",
        "Total Annual Premium: $34,200.00",
        "",
        "Agent: Michael Torres, Acme Insurance Brokerage",
    ])

    invoice = create_pdf("Premium Invoice", [
        "HEARTLAND BUSINESS INSURANCE",
        "Premium Invoice",
        "",
        "Invoice Number: INV-2025-003390",
        "Invoice Date: December 15, 2024",
        "Due Date: January 10, 2025",
        "",
        "Bill To: Oakwood Manufacturing Inc.",
        "         4500 Industrial Parkway",
        "         Decatur, IL 62526",
        "",
        "Policy: HBI-2025-GL-3390",
        "Period: 01/15/2025 - 01/15/2026",
        "",
        "Line Items:",
        "  Commercial General Liability: $8,400.00",
        "  Commercial Property: $12,600.00",
        "  Workers Compensation: $7,800.00",
        "  Commercial Auto: $5,400.00",
        "",
        "Total Premium: $34,200.00",
        "",
        "Payment Options:",
        "  Pay in full by 01/10/2025: $34,200.00",
        "  Quarterly installments: $8,835.00 x 4 ($1,140 finance charge)",
    ])

    loss_run = create_html_file("Loss Run Report - Oakwood Manufacturing", """
        <h2>Loss Run Summary: HBI-2024-GL-3390</h2>
        <p>Period: 01/15/2024 - 12/01/2024</p>
        <table border="1" cellpadding="5">
            <tr><th>Date</th><th>Claim #</th><th>Type</th><th>Status</th><th>Paid</th><th>Reserved</th></tr>
            <tr><td>03/22/2024</td><td>HBI-CL-4401</td><td>WC - Back Strain</td><td>Closed</td><td>$4,200</td><td>$0</td></tr>
            <tr><td>07/15/2024</td><td>HBI-CL-4489</td><td>GL - Slip/Fall</td><td>Open</td><td>$8,500</td><td>$15,000</td></tr>
            <tr><td>09/30/2024</td><td>HBI-CL-4512</td><td>Auto - Fender Bender</td><td>Closed</td><td>$2,100</td><td>$0</td></tr>
        </table>
        <p><strong>Total Incurred:</strong> $29,800</p>
        <p><strong>Loss Ratio:</strong> 93.7%</p>
    """)

    broker_email = create_eml(
        subject="Oakwood Manufacturing - 2025 Renewal Package",
        from_addr="michael.torres@acme-brokerage.com",
        to_addr="accounting@oakwood-mfg.com",
        date_str="Mon, 02 Dec 2024 08:15:00 -0600",
        body_text=(
            "Good morning,\n\n"
            "Attached is the renewal package for Oakwood Manufacturing's commercial "
            "insurance program. The renewal shows a 7.5% increase driven primarily by "
            "the GL limit increase and updated property appraisal.\n\n"
            "Please review the updated declarations, premium invoice, and loss run.\n"
            "Let me know if you have questions before the 1/10 payment deadline.\n\n"
            "Michael Torres\nAcme Insurance Brokerage\n(217) 555-0319\n"
        ),
        attachments=[
            ("renewal_notice.pdf", renewal_notice),
            ("updated_declarations.pdf", updated_dec),
            ("premium_invoice.pdf", invoice),
            ("loss_run_report.html", loss_run),
        ],
    )

    client_reply = create_eml(
        subject="RE: Oakwood Manufacturing - 2025 Renewal Package",
        from_addr="dthompson@oakwood-mfg.com",
        to_addr="michael.torres@acme-brokerage.com",
        date_str="Tue, 03 Dec 2024 14:22:00 -0600",
        body_text=(
            "Michael,\n\n"
            "Thanks for sending this over. The 7.5% increase is within our budget. "
            "We'll go ahead with the renewal as proposed.\n\n"
            "Can you send the updated certificates to our landlord and our largest "
            "client (Apex Industries) once the policy is bound?\n\n"
            "Thanks,\nDavid Thompson\nCFO, Oakwood Manufacturing Inc.\n"
        ),
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("broker_renewal_email.eml", broker_email)
        zf.writestr("client_reply.eml", client_reply)
    return buf.getvalue()


def main():
    if os.path.exists(OUTPUT_DIR):
        shutil.rmtree(OUTPUT_DIR)
    os.makedirs(OUTPUT_DIR)

    samples = [
        ("claim_package.zip", build_claim_package(),
         "Property damage claim - water damage, photos, adjuster notes"),
        ("auto_claim_bundle.zip", build_auto_claim_bundle(),
         "Auto accident claim - police report, medical bills, repair estimate"),
        ("renewal_correspondence.zip", build_renewal_correspondence(),
         "Policy renewal - broker email, declarations, invoice, loss run"),
    ]

    print("Generated sample files:\n")
    for name, data, desc in samples:
        path = os.path.join(OUTPUT_DIR, name)
        with open(path, "wb") as f:
            f.write(data)
        print(f"  {name} ({len(data):,} bytes)")
        print(f"    {desc}\n")

    print(f"\nAll files in: {OUTPUT_DIR}/")
    print("Upload any or all of these ZIPs to the Streamlit app to demo extraction.")


if __name__ == "__main__":
    main()
