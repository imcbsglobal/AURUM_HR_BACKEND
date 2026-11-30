"""Conservative resume parsing: extract text, then suggest profile fields.

Nothing returned here is trusted as verified data. The candidate reviews and
edits every suggestion before it is saved to their profile.
"""
import io
import re
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024
ALLOWED_EXTENSIONS = {'.pdf', '.docx', '.txt'}

SPECIALTY_OPTIONS = (
    'General dentistry', 'Orthodontics', 'Endodontics', 'Periodontics',
    'Prosthodontics', 'Paediatric dentistry', 'Oral & maxillofacial surgery',
    'Other',
)

SPECIALTY_HINTS = {
    'orthodont': 'Orthodontics',
    'orthodontist': 'Orthodontics',
    'endodont': 'Endodontics',
    'root canal specialist': 'Endodontics',
    'periodont': 'Periodontics',
    'gum specialist': 'Periodontics',
    'prosthodont': 'Prosthodontics',
    'prosthetic dentistry': 'Prosthodontics',
    'paediatric': 'Paediatric dentistry',
    'pediatric': 'Paediatric dentistry',
    'pedodont': 'Paediatric dentistry',
    'child dentistry': 'Paediatric dentistry',
    'oral surgery': 'Oral & maxillofacial surgery',
    'maxillofacial': 'Oral & maxillofacial surgery',
    'oral and maxillofacial': 'Oral & maxillofacial surgery',
    'implant': 'Other',
    'cosmetic dentistry': 'Other',
    'aesthetic dentistry': 'Other',
    'restorative dentistry': 'General dentistry',
    'conservative dentistry': 'General dentistry',
    'general dentistry': 'General dentistry',
    'general dental': 'General dentistry',
    'general practice': 'General dentistry',
    'family dentistry': 'General dentistry',
    'dental surgeon': 'General dentistry',
    'dentist': 'General dentistry',
}

SKILL_WORDS = [
    'Orthodontics', 'Endodontics', 'Periodontics', 'Prosthodontics',
    'Paediatric dentistry', 'Oral surgery', 'Implants', 'Crowns', 'Bridges',
    'Root canal', 'Extractions', 'Aligners', 'Whitening', 'Digital dentistry',
    'Patient care', 'Treatment planning', 'Infection control', 'Restorative dentistry',
    'Oral hygiene', 'Sterilization', 'Clinical documentation', 'Counselling',
    'Communication', 'Teamwork', 'Leadership', 'Time management',
    'Problem solving', 'Microsoft Office',
]

CITIES = [
    'Kochi', 'Ernakulam', 'Thiruvananthapuram', 'Kozhikode', 'Thrissur',
    'Kollam', 'Kannur', 'Alappuzha', 'Palakkad', 'Kottayam', 'Mangaluru',
    'Bengaluru', 'Chennai', 'Mumbai', 'Delhi', 'Hyderabad', 'Pune',
    'Coimbatore', 'Mysuru', 'Vijayawada', 'Visakhapatnam', 'Ahmedabad',
    'Jaipur', 'Lucknow', 'Kanpur', 'Nagpur', 'Indore', 'Bhopal',
    'Chandigarh', 'Kolkata',
]

CITY_ALIASES = {
    'cochin': 'Kochi', 'ernakulam': 'Ernakulam',
    'trivandrum': 'Thiruvananthapuram', 'calicut': 'Kozhikode',
    'trichur': 'Thrissur', 'quilon': 'Kollam', 'alleppey': 'Alappuzha',
    'mangalore': 'Mangaluru', 'bangalore': 'Bengaluru', 'madras': 'Chennai',
    'bombay': 'Mumbai', 'calcutta': 'Kolkata', 'mysore': 'Mysuru',
    'vizag': 'Visakhapatnam', 'noida': 'Delhi', 'gurgaon': 'Delhi',
    'gurugram': 'Delhi', 'new delhi': 'Delhi',
}

EMAIL_RE = re.compile(r'\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b', re.I)
PHONE_RE = re.compile(r'(?:\+?91[\s.\-]*)?[6-9][\d\s.\-]{8,18}\d')

SECTION_LABELS = (
    r'education|qualification|academic|experience|employment|work\s+history|'
    r'contact|personal|projects|achievements|awards|certification|languages|'
    r'interests|references|declaration|skills?|key\s+skills|core\s+skills|'
    r'technical\s+skills|summary|profile|objective|registration|reg(?:istration)?'
    r'\s*(?:no|number|id)?|mobile|phone|email'
)

STATE_NAMES = (
    r'Kerala|Karnataka|Tamil\s+Nadu|Maharashtra|Andhra\s+Pradesh|Telangana|'
    r'Delhi|NCT|Punjab|Haryana|Gujarat|Rajasthan|West\s+Bengal|Odisha|'
    r'Uttar\s+Pradesh|Uttarakhand|Goa|India'
)

ADDRESS_LINE_RE = re.compile(
    r'(?i)^\s*([A-Z][A-Za-z.\- ]{2,60}?)\s*,\s*(' + STATE_NAMES + r')\b'
)


class ResumeError(Exception):
    """A resume that cannot be read or is not allowed."""

    def __init__(self, message, code='invalid_resume'):
        super().__init__(message)
        self.message = message
        self.code = code


def extract_text(uploaded):
    """Return plain text from an uploaded PDF, DOCX or TXT file."""
    extension = Path(uploaded.name or '').suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ResumeError('Upload a PDF, DOCX or TXT resume.', 'unsupported_file')
    if uploaded.size > MAX_BYTES:
        raise ResumeError('That resume is larger than 5 MB.', 'file_too_large')

    raw = uploaded.read()
    if extension == '.pdf':
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw))
        text = '\n'.join((page.extract_text() or '') for page in reader.pages[:12])
    elif extension == '.docx':
        from docx import Document

        document = Document(io.BytesIO(raw))
        parts = [paragraph.text for paragraph in document.paragraphs]
        parts.extend(cell.text for table in document.tables for row in table.rows for cell in row.cells)
        text = '\n'.join(parts)
    else:
        text = raw.decode('utf-8', 'ignore')

    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text).strip()
    if len(text) < 40:
        raise ResumeError(
            'We could not read enough text from that file. Use a text-based PDF or DOCX.',
            'empty_resume',
        )
    return text


def _labelled(text, labels):
    pattern = r'(?im)^\s*(?:' + '|'.join(labels) + r')\s*[:\-]\s*(.+)$'
    match = re.search(pattern, text)
    return match.group(1).strip(' ,\t') if match else ''


def _section(text, labels, limit=3):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    pattern = re.compile(r'(?i)^\s*(?:' + '|'.join(labels) + r')\b\s*[:\-–]?\s*(.*)$')
    boundary = re.compile(r'(?i)^\s*(?:' + SECTION_LABELS + r')\b')
    for index, line in enumerate(lines):
        match = pattern.match(line)
        if not match:
            continue
        chosen = []
        inline = match.group(1).strip(' ,\t:-–')
        if len(inline) > 2:
            chosen.append(inline)
        for candidate in lines[index + 1:index + 1 + limit]:
            if not candidate or len(candidate) > 220 or boundary.match(candidate):
                break
            chosen.append(candidate)
        if chosen:
            return ' '.join(chosen[:limit])[:600]
    return ''


def _find_phone(text):
    for match in PHONE_RE.finditer(text):
        digits = re.sub(r'\D', '', match.group(0))
        if len(digits) == 10 and digits[0] in '6789':
            return digits
        if len(digits) == 12 and digits.startswith('91') and digits[2] in '6789':
            return digits[2:]
    return ''


def _find_location(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    location = _labelled(text, [
        r'location', r'city', r'current\s+location', r'based\s+in', r'residence',
    ])
    if not location:
        for line in lines:
            match = ADDRESS_LINE_RE.match(line)
            if match and not re.search(
                r'(?i)college|university|hospital|institute|dental|clinic|society|council',
                match.group(1),
            ):
                location = match.group(1)
                break
    if not location:
        for alias, canonical in CITY_ALIASES.items():
            if re.search(r'\b' + re.escape(alias) + r'\b', text, re.I):
                location = canonical
                break
    if not location:
        location = next(
            (city for city in CITIES if re.search(r'\b' + re.escape(city) + r'\b', text, re.I)),
            '',
        )
    return normalize_city(location)


def normalize_city(value):
    cleaned = re.sub(r'\s+', ' ', (value or '').strip(' ,.\t'))[:120]
    key = cleaned.lower()
    if key in CITY_ALIASES:
        return CITY_ALIASES[key]
    return next((city for city in CITIES if city.lower() == key), cleaned)


def normalize_specialty(text):
    lowered = (text or '').lower()
    for option in SPECIALTY_OPTIONS:
        if option != 'Other' and re.search(r'\b' + re.escape(option.lower()) + r'\b', lowered):
            return option
    for hint, label in SPECIALTY_HINTS.items():
        if hint in lowered:
            return label
    if re.search(r'\b(dentist|dental|bds|mds)\b', lowered):
        return 'General dentistry'
    return ''


def _find_summary(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    boundary = re.compile(r'(?i)^\s*(?:' + SECTION_LABELS + r'|profile|summary|objective)\b')
    for line in lines[:12]:
        if (len(line.split()) >= 8
                and not boundary.match(line)
                and not EMAIL_RE.search(line)
                and not re.search(r'\d{5,}', line)
                and not re.fullmatch(r"[A-Z][A-Za-z.'\- ]{2,60}", line)):
            return line[:600]
    return ''


def parse_resume(text, user=None):
    """Return {suggestions, found} from resume text."""
    suggestions = {}
    found = []

    def put(key, value):
        if value:
            suggestions[key] = value
            found.append(key)

    email_match = EMAIL_RE.search(text)
    put('email', email_match.group(0).lower() if email_match else '')

    put('phone', _find_phone(text))

    name = _labelled(text, [r'full\s*name', r'name'])
    if not name:
        for line in [line.strip() for line in text.splitlines() if line.strip()][:8]:
            if (re.fullmatch(r"[A-Z][A-Za-z.'\- ]{2,60}", line)
                    and not any(word in line.lower() for word in
                                ('resume', 'curriculum', 'vitae', 'profile', 'summary',
                                 'education', 'experience', 'dental', 'doctor'))):
                name = line
                break
    if not name and user is not None:
        name = user.get_full_name() or getattr(user, 'display_name', '')
    put('full_name', name)

    lowered = text.lower()
    put('specialty', normalize_specialty(text))

    registration = _labelled(text, [r'reg(?:istration)?(?:\s*(?:no|number|id))?', r'council\s*(?:no|id)'])
    if not registration:
        match = re.search(
            r'(?i)\breg(?:istration)?\b[^A-Za-z0-9]{0,12}([A-Z0-9][A-Z0-9/\-]{3,})', text
        )
        registration = match.group(1) if match else ''
    put('registration_number', registration[:60])

    experience = re.search(
        r'(?i)\b(\d{1,2})\s*\+?\s*(?:years?|yrs?)\s*(?:of\s*)?(?:experience|exp)\b', text
    )
    if experience and 0 <= int(experience.group(1)) <= 50:
        put('experience_years', int(experience.group(1)))

    education_lines = [
        re.sub(r'(?i)^\s*(?:education|qualification|academic)[^:\n]*[:\-]\s*', '', line.strip())
        for line in text.splitlines()
        if re.search(r'(?i)\b(BDS|MDS|DDS|DMD|dental|university|college|institute|diploma)\b', line)
        and len(line.strip()) <= 200
    ][:5]
    put('education', '\n'.join(line for line in education_lines if line))

    skills = _section(text, [
        r'skills?', r'key\s+skills', r'core\s+skills', r'technical\s+skills',
        r'skills\s*&\s*abilities', r'areas\s+of\s+expertise',
        r'key\s+competencies', r'competencies',
    ], limit=2)
    if not skills:
        skills = ', '.join(word for word in SKILL_WORDS if word.lower() in lowered)
    put('skills', skills[:500])

    put('location', _find_location(text))
    put('summary', _section(text, [
        r'professional\s+summary', r'career\s+summary', r'professional\s+profile',
        r'summary', r'profile', r'career\s+objective', r'objective', r'about\s+me',
    ], limit=2) or _find_summary(text))

    return {'suggestions': suggestions, 'found': found}
