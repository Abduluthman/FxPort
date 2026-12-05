"""Shared account/identity policies, independent of browser fields."""
from datetime import date
import re
from payment_values import EXPONENTS

COUNTRIES={'NG','US','GB','CA','DE','FR','IN'}
DOCUMENT_TYPES={'passport','national_id','drivers_license'}


def email(value):
    if not isinstance(value,str):
        raise ValueError('A valid email is required')
    value=value.strip().casefold()
    if len(value)>120 or not re.fullmatch(r'[A-Za-z0-9.!#$%&\x27*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,63}',value) or '..' in value:
        raise ValueError('A valid email is required')
    return value


def password(value):
    from password_screening import common
    if not isinstance(value,str) or not 15<=len(value)<=128 or common(value):
        raise ValueError('Use a password of 15 to 128 characters that is not a common password')
    return value


def name(value,optional=False):
    if optional and value in (None,''):
        return None
    if not isinstance(value,str):
        raise ValueError('A valid name is required')
    value=' '.join(value.split())
    if not value or len(value)>50 or not all(c.isalpha() or c in " '-." for c in value) or not any(c.isalpha() for c in value):
        raise ValueError('Names must contain letters and be at most 50 characters')
    return value


def identity(data,*,complete=True):
    result={}
    for field in ('first_name','middle_name','last_name'):
        if complete or field in data:
            result[field]=name(data.get(field),optional=field=='middle_name')
    if complete or 'country' in data:
        value=data.get('country')
        if not isinstance(value,str) or value not in COUNTRIES:
            raise ValueError('Choose a supported country')
        result['country']=value
    if complete or 'dob' in data:
        try:
            value=date.fromisoformat(data.get('dob',''))
            today=date.today()
            age=today.year-value.year-((today.month,today.day)<(value.month,value.day))
            if not 18<=age<=120:
                raise ValueError()
        except (ValueError,TypeError):
            raise ValueError('Use a valid birth date; accounts are for adults aged 18 or older') from None
        result['dob']=value.isoformat()
    if complete or 'phone' in data:
        value=data.get('phone')
        if not isinstance(value,str) or not re.fullmatch(r'\+[1-9][0-9]{7,14}',value):
            raise ValueError('Use an international phone number, including + and country code')
        result['phone']=value
    if complete or 'kyc_document_type' in data:
        value=data.get('kyc_document_type')
        if not isinstance(value,str) or value not in DOCUMENT_TYPES:
            raise ValueError('Choose passport, national_id or drivers_license')
        result['kyc_document_type']=value
    return result


def currency(value):
    if not isinstance(value,str) or value not in EXPONENTS:
        raise ValueError('Unsupported display currency')
    return value
