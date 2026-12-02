import re

from django.core.exceptions import ValidationError

ALLOWED_CHARS = re.compile(r'^[\d+\s\-()]*$')


def normalize_whatsapp(raw):
    """Return a WhatsApp number as digits with country code (e.g. 966566331262), or '' for blank input.

    Accepts +966 56 633 1262, 00966566331262, (966) 56-633-1262 and Saudi local 056 633 1262.
    Raises ValidationError for letters, other characters, a missing country code or a bad length.
    """
    raw = (raw or '').strip()
    if not raw:
        return ''
    if not ALLOWED_CHARS.match(raw):
        raise ValidationError('Use digits only (a leading +, spaces, dashes and brackets are allowed).')
    digits = re.sub(r'\D', '', raw)
    if digits.startswith('00'):
        digits = digits[2:]
    elif digits.startswith('05') and len(digits) == 10:
        digits = '966' + digits[1:]
    if digits.startswith('0'):
        raise ValidationError('Include the country code, e.g. 966 56 633 1262.')
    if not 8 <= len(digits) <= 15:
        raise ValidationError('The number must have 8 to 15 digits including the country code.')
    return digits
