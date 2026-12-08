"""Australian validators shared by several apps."""

import re

from django.core.exceptions import ValidationError

ABN_WEIGHTS = (10, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19)


def normalise_abn(value: str) -> str:
    """ "51 824 753 556", "51-824-753-556" or "51.824.753.556" -> "51824753556".
    People copy ABNs from invoices and the ABN Lookup site in all these shapes."""
    return re.sub(r"[\s.\-]", "", value)


def validate_abn(value: str) -> None:
    """Checks an Australian Business Number using the ATO checksum.

    Subtract 1 from the first digit, multiply each digit by its weight, and the total
    must divide evenly by 89. Stored as 11 digits with no spaces.
    """
    if not re.fullmatch(r"\d{11}", value):
        raise ValidationError("An ABN is 11 digits.")
    digits = [int(d) for d in value]
    digits[0] -= 1
    if sum(d * w for d, w in zip(digits, ABN_WEIGHTS, strict=True)) % 89 != 0:
        raise ValidationError(
            "That isn't a valid ABN: one of the digits may be wrong. "
            "You can check it at abr.business.gov.au."
        )


def validate_postcode(value: str) -> None:
    if not re.fullmatch(r"\d{4}", value):
        raise ValidationError("An Australian postcode is 4 digits.")


def validate_au_phone(value: str) -> None:
    """Loose check: 8 to 12 digits once spaces, brackets, dashes and a leading + are removed."""
    digits = re.sub(r"[\s()\-]", "", value).removeprefix("+")
    if not re.fullmatch(r"\d{8,12}", digits):
        raise ValidationError("Enter a phone number, e.g. 02 9123 4567 or 0412 345 678.")
