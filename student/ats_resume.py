from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer


def _clean_text(value):
    return str(value or "").strip()


def _safe_url(url):
    url = _clean_text(url)
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def _split_lines(value):
    if isinstance(value, list):
        return [_clean_text(item) for item in value if _clean_text(item)]
    return [_clean_text(line) for line in str(value or "").splitlines() if _clean_text(line)]


def build_ats_resume_pdf(data):
    """
    Generate a clean, single-column, selectable-text ATS-friendly PDF resume using ReportLab.
    Returns raw PDF bytes.
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=40,
        rightMargin=40,
        topMargin=34,
        bottomMargin=34,
        title=f"{_clean_text(data.get('full_name')) or 'Student'} - ATS Resume",
        author=_clean_text(data.get("full_name")) or "Atom LMS",
    )

    base_styles = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "ATSName",
        parent=base_styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#111111"),
        spaceAfter=3,
    )
    contact_style = ParagraphStyle(
        "ATSContact",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#333333"),
        spaceAfter=8,
    )
    section_heading_style = ParagraphStyle(
        "ATSSectionHeading",
        parent=base_styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#111111"),
        spaceBefore=8,
        spaceAfter=2,
    )
    item_title_style = ParagraphStyle(
        "ATSItemTitle",
        parent=base_styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13.5,
        textColor=colors.HexColor("#111111"),
        spaceBefore=3,
        spaceAfter=1,
    )
    item_meta_style = ParagraphStyle(
        "ATSItemMeta",
        parent=base_styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#333333"),
        spaceAfter=2,
    )
    body_style = ParagraphStyle(
        "ATSBody",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=9.8,
        leading=13.5,
        textColor=colors.HexColor("#111111"),
        spaceAfter=3,
    )
    bullet_style = ParagraphStyle(
        "ATSBullet",
        parent=body_style,
        leftIndent=14,
        firstLineIndent=-8,
        spaceAfter=2,
    )

    story = []

    def add_section_header(title):
        story.append(Paragraph(escape(title.upper()), section_heading_style))
        story.append(
            HRFlowable(
                width="100%",
                thickness=0.8,
                color=colors.HexColor("#222222"),
                spaceBefore=0,
                spaceAfter=5,
            )
        )

    # 1. Header (Name + Single-line Contact Info)
    full_name = _clean_text(data.get("full_name")) or "Student Name"
    story.append(Paragraph(escape(full_name), name_style))

    contact_parts = []
    address = _clean_text(data.get("address"))
    phone = _clean_text(data.get("phone"))
    email = _clean_text(data.get("email"))
    linkedin = _safe_url(data.get("linkedin"))
    github = _safe_url(data.get("github"))

    if address:
        contact_parts.append(escape(address))
    if phone:
        contact_parts.append(escape(phone))
    if email:
        safe_email = escape(email)
        contact_parts.append(f'<a href="mailto:{safe_email}" color="#111111">{safe_email}</a>')
    if linkedin:
        safe_li = escape(linkedin)
        contact_parts.append(f'<a href="{safe_li}" color="#111111">LinkedIn: {safe_li}</a>')
    if github:
        safe_gh = escape(github)
        contact_parts.append(f'<a href="{safe_gh}" color="#111111">GitHub: {safe_gh}</a>')

    if contact_parts:
        story.append(Paragraph("  |  ".join(contact_parts), contact_style))

    # 2. Professional Summary
    objective = _clean_text(data.get("objective"))
    if objective:
        add_section_header("Professional Summary")
        story.append(Paragraph(escape(objective), body_style))

    # 3. Skills (Technical + Soft Skills)
    tech_skills = [_clean_text(s) for s in (data.get("technical_skills") or []) if _clean_text(s)]
    soft_skills = [_clean_text(s) for s in (data.get("personal_skills") or []) if _clean_text(s)]
    if tech_skills or soft_skills:
        add_section_header("Skills")
        if tech_skills:
            story.append(
                Paragraph(
                    f"<b>Technical Skills:</b> {escape(', '.join(tech_skills))}",
                    body_style,
                )
            )
        if soft_skills:
            story.append(
                Paragraph(
                    f"<b>Core Competencies:</b> {escape(', '.join(soft_skills))}",
                    body_style,
                )
            )

    # 4. Work Experience
    experiences = data.get("experience") or []
    valid_exp = [
        e for e in experiences
        if isinstance(e, dict) and (_clean_text(e.get("title")) or _clean_text(e.get("company")) or _split_lines(e.get("description")))
    ]
    if valid_exp:
        add_section_header("Work Experience")
        for exp in valid_exp:
            title = _clean_text(exp.get("title"))
            company = _clean_text(exp.get("company"))
            date_range = _clean_text(exp.get("date"))
            header_parts = [p for p in (title, company) if p]
            header_line = " — ".join(header_parts)
            if date_range:
                header_line = f"{header_line} ({date_range})" if header_line else date_range
            if header_line:
                story.append(Paragraph(escape(header_line), item_title_style))
            for line in _split_lines(exp.get("description")):
                story.append(Paragraph(f"• {escape(line)}", bullet_style))

    # 5. Internships
    internships = data.get("internships") or []
    valid_intern = [
        i for i in internships
        if isinstance(i, dict) and (_clean_text(i.get("org")) or _clean_text(i.get("role")) or _split_lines(i.get("desc")))
    ]
    if valid_intern:
        add_section_header("Internships")
        for intern in valid_intern:
            role = _clean_text(intern.get("role"))
            org = _clean_text(intern.get("org"))
            date_range = _clean_text(intern.get("date"))
            header_parts = [p for p in (role, org) if p]
            header_line = " — ".join(header_parts)
            if date_range:
                header_line = f"{header_line} ({date_range})" if header_line else date_range
            if header_line:
                story.append(Paragraph(escape(header_line), item_title_style))
            for line in _split_lines(intern.get("desc")):
                story.append(Paragraph(f"• {escape(line)}", bullet_style))

    # 6. Projects (Single-column ATS format)
    projects = data.get("projects") or []
    valid_projects = [p for p in projects if isinstance(p, dict) and _clean_text(p.get("name"))]
    if valid_projects:
        add_section_header("Projects")
        for prj in valid_projects:
            name = _clean_text(prj.get("name"))
            tech = _clean_text(prj.get("tech"))
            team = _clean_text(prj.get("team"))
            desc = _clean_text(prj.get("desc"))
            title_line = f"{name} | Technologies: {tech}" if tech else name
            story.append(Paragraph(escape(title_line), item_title_style))
            if desc:
                story.append(Paragraph(escape(desc), body_style))
            for role_line in _split_lines(prj.get("roles")):
                story.append(Paragraph(f"• {escape(role_line)}", bullet_style))
            if team:
                story.append(Paragraph(f"<i>Team Size: {escape(team)}</i>", item_meta_style))

    # 7. Education
    education = data.get("education") or []
    valid_edu = [
        ed for ed in education
        if isinstance(ed, dict) and (_clean_text(ed.get("degree")) or _clean_text(ed.get("university")))
    ]
    if valid_edu:
        add_section_header("Education")
        for ed in valid_edu:
            degree = _clean_text(ed.get("degree"))
            field = _clean_text(ed.get("field"))
            uni = _clean_text(ed.get("university"))
            year = _clean_text(ed.get("year"))
            gpa = _clean_text(ed.get("gpa"))

            deg_line = f"{degree} in {field}" if (degree and field) else (degree or field)
            if deg_line:
                story.append(Paragraph(escape(deg_line), item_title_style))
            meta_parts = [p for p in (uni, year, f"GPA / Score: {gpa}" if gpa else "") if p]
            if meta_parts:
                story.append(Paragraph(escape(" | ".join(meta_parts)), body_style))

    # 8. Certifications & Courses
    cert_lines = _split_lines(data.get("certifications"))
    if cert_lines:
        add_section_header("Certifications")
        for line in cert_lines:
            story.append(Paragraph(f"• {escape(line)}", bullet_style))

    # 9. Additional Information (Languages + optional personal details if explicitly requested)
    additional_lines = []
    languages = _clean_text(data.get("languages"))
    if languages:
        additional_lines.append(f"<b>Languages:</b> {escape(languages)}")

    if data.get("include_personal_details"):
        for label, key in (("Date of Birth", "dob"), ("Gender", "gender"), ("Father's Name", "father_name")):
            val = _clean_text(data.get(key))
            if val:
                additional_lines.append(f"<b>{label}:</b> {escape(val)}")

    if additional_lines:
        add_section_header("Additional Information")
        for line in additional_lines:
            story.append(Paragraph(line, body_style))

    # 10. Optional Declaration
    declaration = _clean_text(data.get("declaration"))
    if data.get("include_declaration") and declaration:
        add_section_header("Declaration")
        story.append(Paragraph(escape(declaration), body_style))
        story.append(Spacer(1, 10))
        story.append(Paragraph(f"<b>{escape(full_name)}</b>", body_style))

    doc.build(story)
    return buffer.getvalue()


def _unescape_pdf_literal(raw_bytes):
    """Unescape PDF literal string bytes inside (...) and decode to Python str."""
    out = bytearray()
    i = 0
    n = len(raw_bytes)
    while i < n:
        b = raw_bytes[i]
        if b == 92 and i + 1 < n:  # backslash
            nxt = raw_bytes[i + 1]
            if nxt in (40, 41, 92):  # \( \) \\
                out.append(nxt)
                i += 2
            elif nxt == 110:  # \n
                out.append(10)
                i += 2
            elif nxt == 114:  # \r
                out.append(13)
                i += 2
            elif nxt == 116:  # \t
                out.append(9)
                i += 2
            elif 48 <= nxt <= 55:  # octal \ddd
                oct_digits = bytes([nxt])
                j = i + 2
                while j < n and len(oct_digits) < 3 and 48 <= raw_bytes[j] <= 55:
                    oct_digits += bytes([raw_bytes[j]])
                    j += 1
                out.append(int(oct_digits, 8) & 0xFF)
                i = j
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(b)
            i += 1
    return bytes(out).decode("cp1252", errors="ignore")


def _extract_pdf_literal_segments(block_bytes):
    """Extract all top-level (...) string literals inside a PDF BT...ET block."""
    segments = []
    i = 0
    n = len(block_bytes)
    while i < n:
        if block_bytes[i] == 40:  # '('
            depth = 1
            j = i + 1
            while j < n and depth > 0:
                c = block_bytes[j]
                if c == 92:  # skip escaped byte
                    j += 2
                    continue
                if c == 40:
                    depth += 1
                elif c == 41:
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            if depth == 0:
                segments.append(_unescape_pdf_literal(block_bytes[i + 1:j]))
            i = j + 1
        else:
            i += 1
    return segments


def _extract_reportlab_paragraphs(pdf_bytes):
    """
    Decode compressed ReportLab page streams into ordered (font_tag, font_size, text) paragraphs.
    """
    import base64
    import re
    import zlib

    paragraphs = []
    for match in re.finditer(rb"stream[\r\n]+(.*?)[\r\n]*endstream", pdf_bytes, flags=re.DOTALL):
        stream_data = match.group(1).strip()
        if stream_data.endswith(b"~>"):
            try:
                stream_data = base64.a85decode(stream_data[:-2], adobe=False)
            except ValueError:
                continue
        try:
            content = zlib.decompress(stream_data)
        except zlib.error:
            content = stream_data

        for bt_match in re.finditer(rb"BT\b(.*?)\bET", content, flags=re.DOTALL):
            block = bt_match.group(1)
            font_match = re.search(rb"(/F\d+)\s+(\d+(?:\.\d+)?)\s+Tf", block)
            font_tag = font_match.group(1).decode("ascii", errors="ignore") if font_match else ""
            font_size = float(font_match.group(2)) if font_match else 0.0

            segs = _extract_reportlab_paragraphs_segments(block)
            text = _join_pdf_segments(segs)
            if text:
                paragraphs.append((font_tag, font_size, text))
    return paragraphs


def _extract_reportlab_paragraphs_segments(block):
    return _extract_pdf_literal_segments(block)


def _join_pdf_segments(segs):
    """Join wrapped ReportLab Tj segments without breaking mid-line spans."""
    if not segs:
        return ""
    # Preserve exact concatenation unless segments came from wrapped lines lacking spaces
    out = ""
    for seg in segs:
        if not seg:
            continue
        if not out:
            out = seg
        elif out.endswith((" ", "-", "/", "(")) or seg.startswith((" ", ",", ".", ";", ":", ")", "/")):
            out += seg
        else:
            out += " " + seg
    return out.strip()


def extract_ats_data_from_pdf(pdf_bytes):
    """
    Best-effort parser to reconstruct structured resume form data from an ATS PDF
    previously generated by `build_ats_resume_pdf`, so older resumes without
    stored `resume_data` can still be selected and edited.
    """
    import re

    if not pdf_bytes or not isinstance(pdf_bytes, (bytes, bytearray)):
        return {}

    paragraphs = _extract_reportlab_paragraphs(bytes(pdf_bytes))
    if not paragraphs:
        return {}

    known_sections = {
        "PROFESSIONAL SUMMARY": "objective",
        "SKILLS": "skills",
        "WORK EXPERIENCE": "experience",
        "INTERNSHIPS": "internships",
        "PROJECTS": "projects",
        "EDUCATION": "education",
        "CERTIFICATIONS": "certifications",
        "ADDITIONAL INFORMATION": "additional",
        "DECLARATION": "declaration",
    }

    result = {
        "full_name": "",
        "email": "",
        "phone": "",
        "address": "",
        "linkedin": "",
        "github": "",
        "languages": "",
        "objective": "",
        "personal_skills": [],
        "technical_skills": [],
        "experience": [],
        "internships": [],
        "projects": [],
        "education": [],
        "certifications": "",
        "dob": "",
        "gender": "",
        "father_name": "",
        "declaration": "",
        "include_personal_details": False,
        "include_declaration": False,
    }

    current_section = None
    cert_lines = []
    summary_parts = []
    decl_parts = []
    current_exp = None
    current_intern = None
    current_proj = None
    current_edu = None

    def flush_exp():
        nonlocal current_exp
        if current_exp:
            result["experience"].append(current_exp)
            current_exp = None

    def flush_intern():
        nonlocal current_intern
        if current_intern:
            result["internships"].append(current_intern)
            current_intern = None

    def flush_proj():
        nonlocal current_proj
        if current_proj:
            result["projects"].append(current_proj)
            current_proj = None

    def flush_edu():
        nonlocal current_edu
        if current_edu:
            result["education"].append(current_edu)
            current_edu = None

    for idx, (font_tag, font_size, text) in enumerate(paragraphs):
        upper_text = text.strip().upper()
        if upper_text in known_sections and (abs(font_size - 11.0) < 0.05 or (font_tag == "/F2" and abs(font_size - 11.0) < 0.5)):
            flush_exp()
            flush_intern()
            flush_proj()
            flush_edu()
            current_section = known_sections[upper_text]
            continue

        if current_section is None:
            if not result["full_name"] and (font_size >= 15.0 or idx == 0):
                result["full_name"] = text
                continue
            if abs(font_size - 9.5) < 0.3 or "@" in text or "|" in text:
                for part in [p.strip() for p in text.split("|") if p.strip()]:
                    low = part.lower()
                    if "@" in part and " " not in part:
                        result["email"] = part
                    elif "linkedin.com" in low:
                        result["linkedin"] = part
                    elif "github.com" in low:
                        result["github"] = part
                    elif re.fullmatch(r"[+\d()\s-]{7,20}", part) and sum(c.isdigit() for c in part) >= 7:
                        result["phone"] = part
                    elif not result["address"]:
                        result["address"] = part
            continue

        is_bullet = text.startswith(("•", "\u2022", "- "))
        clean_bullet = text.lstrip("•\u2022 ").strip() if is_bullet else text

        if current_section == "objective":
            summary_parts.append(text)
        elif current_section == "skills":
            if text.startswith("Technical Skills:"):
                raw = text.split(":", 1)[1]
                result["technical_skills"] = [s.strip() for s in raw.split(",") if s.strip()]
            elif text.startswith("Core Competencies:"):
                raw = text.split(":", 1)[1]
                result["personal_skills"] = [s.strip() for s in raw.split(",") if s.strip()]
            elif text.startswith("Languages:"):
                result["languages"] = text.split(":", 1)[1].strip()
        elif current_section == "experience":
            if abs(font_size - 10.0) < 0.05 and font_tag == "/F2" and not is_bullet:
                flush_exp()
                header = text
                date_val = ""
                m_date = re.search(r"\(([^()]+)\)\s*$", header)
                if m_date:
                    date_val = m_date.group(1).strip()
                    header = header[:m_date.start()].strip()
                parts = [p.strip() for p in header.split("—", 1)]
                current_exp = {
                    "title": parts[0] if parts else "",
                    "company": parts[1] if len(parts) > 1 else "",
                    "date": date_val,
                    "description": [],
                }
            elif current_exp and is_bullet:
                current_exp["description"].append(clean_bullet)
        elif current_section == "internships":
            if abs(font_size - 10.0) < 0.05 and font_tag == "/F2" and not is_bullet:
                flush_intern()
                header = text
                date_val = ""
                m_date = re.search(r"\(([^()]+)\)\s*$", header)
                if m_date:
                    date_val = m_date.group(1).strip()
                    header = header[:m_date.start()].strip()
                parts = [p.strip() for p in header.split("—", 1)]
                current_intern = {
                    "role": parts[0] if parts else "",
                    "org": parts[1] if len(parts) > 1 else "",
                    "date": date_val,
                    "desc": [],
                }
            elif current_intern and is_bullet:
                current_intern["desc"].append(clean_bullet)
        elif current_section == "projects":
            if abs(font_size - 10.0) < 0.05 and font_tag == "/F2" and not is_bullet:
                flush_proj()
                if "| Technologies:" in text:
                    name, tech = [p.strip() for p in text.split("| Technologies:", 1)]
                else:
                    name, tech = text.strip(), ""
                current_proj = {"name": name, "tech": tech, "desc": "", "roles": [], "team": ""}
            elif current_proj:
                if is_bullet:
                    current_proj["roles"].append(clean_bullet)
                elif text.startswith("Team Size:"):
                    current_proj["team"] = text.split(":", 1)[1].strip()
                elif not current_proj["desc"]:
                    current_proj["desc"] = text
                else:
                    current_proj["desc"] += " " + text
        elif current_section == "education":
            if abs(font_size - 10.0) < 0.05 and font_tag == "/F2":
                flush_edu()
                if " in " in text:
                    deg, fld = [p.strip() for p in text.split(" in ", 1)]
                else:
                    deg, fld = text.strip(), ""
                current_edu = {"degree": deg, "field": fld, "university": "", "year": "", "gpa": ""}
            else:
                if not current_edu:
                    current_edu = {"degree": "", "field": "", "university": "", "year": "", "gpa": ""}
                for part in [p.strip() for p in text.split("|") if p.strip()]:
                    if part.startswith("GPA / Score:"):
                        current_edu["gpa"] = part.split(":", 1)[1].strip()
                    elif re.fullmatch(r"(?:19|20)\d{2}(?:\s*-\s*(?:19|20)\d{2}|)", part) or (
                        part.isdigit() and len(part) == 4
                    ):
                        current_edu["year"] = part
                    elif not current_edu["university"]:
                        current_edu["university"] = part
        elif current_section == "certifications":
            cert_lines.append(clean_bullet)
        elif current_section == "additional":
            if text.startswith("Languages:"):
                result["languages"] = text.split(":", 1)[1].strip()
            elif text.startswith("Date of Birth:"):
                result["dob"] = text.split(":", 1)[1].strip()
                result["include_personal_details"] = True
            elif text.startswith("Gender:"):
                result["gender"] = text.split(":", 1)[1].strip()
                result["include_personal_details"] = True
            elif text.startswith("Father's Name:"):
                result["father_name"] = text.split(":", 1)[1].strip()
                result["include_personal_details"] = True
        elif current_section == "declaration":
            if text != result["full_name"]:
                decl_parts.append(text)
                result["include_declaration"] = True

    flush_exp()
    flush_intern()
    flush_proj()
    flush_edu()

    if summary_parts:
        result["objective"] = " ".join(summary_parts).strip()
    if cert_lines:
        result["certifications"] = "\n".join(cert_lines)
    if decl_parts:
        result["declaration"] = " ".join(decl_parts).strip()

    has_meaningful_data = any([
        result["full_name"],
        result["email"],
        result["objective"],
        result["education"],
        result["technical_skills"],
        result["experience"],
        result["projects"],
    ])
    return result if has_meaningful_data else {}
