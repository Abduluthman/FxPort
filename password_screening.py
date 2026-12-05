"""Pinned, offline whole-password comparisons; user values are never retained."""
from functools import lru_cache
from pathlib import Path
import hashlib,re,unicodedata

DATA_SHA256='2a149a9cb594c52ef2fb27eacba4fd9e121fc98f31f00c8d14e3d408cb3f479e'
@lru_cache(maxsize=1)
def blocklist():
    try:raw=(Path(__file__).resolve().parent/'data/common-password-sha256.txt').read_bytes()
    except OSError:raise ValueError('Password screening is unavailable; try again later') from None
    if hashlib.sha256(raw).hexdigest()!=DATA_SHA256:raise ValueError('Password screening is unavailable; try again later')
    values=frozenset(raw.decode('ascii').splitlines())
    if len(values)!=96517:raise ValueError('Password screening is unavailable; try again later')
    return values

def common(value):
    normalized=unicodedata.normalize('NFKC',value).casefold()
    if hashlib.sha256(normalized.encode()).hexdigest() in blocklist():return True
    if re.fullmatch(r'(?:fxport|password|qwerty|letmein|welcome|admin|iloveyou)[0-9!@#$%&*._-]*',normalized):return True
    if normalized in {'thisisapassword','123456789012345'}:return True
    if any(normalized==normalized[:size]*(len(normalized)//size) for size in range(1,5) if len(normalized)%size==0):return True
    return any(normalized==(sequence*((len(normalized)//len(sequence))+1))[:len(normalized)] for sequence in ('0123456789','1234567890','9876543210','abcdefghijklmnopqrstuvwxyz','qwertyuiop'))
