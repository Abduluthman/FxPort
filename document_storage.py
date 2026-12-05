"""Bounded, content-validated encrypted storage with legacy-key recovery."""
from io import BytesIO
from pathlib import Path
import hashlib
import os
import uuid
import warnings
from cryptography.fernet import InvalidToken
from flask import current_app
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.generic import IndirectObject, DictionaryObject, ArrayObject

MAX_BYTES=5*1024*1024
MAX_PIXELS=20_000_000


def path_for(value):
    root=Path(current_app.config['UPLOAD_FOLDER']).resolve()
    path=Path(value)
    # A restored snapshot retains immutable original paths. Only an explicit
    # source-root mapping may relocate those references into the new storage.
    if path.is_absolute():
        for source in sorted(current_app.config.get('DOCUMENT_SOURCE_ROOTS', []), key=len, reverse=True):
            original=Path(source).resolve()
            if path.resolve().is_relative_to(original):
                path=root/path.resolve().relative_to(original)
                break
    if not path.is_absolute():
        if path.parts[:2]==('uploads','kyc'):
            path=Path(*path.parts[2:])
        path=root/path
    path=path.resolve()
    if not path.is_relative_to(root):
        raise ValueError('Document path is outside the storage root')
    return path


def validate(raw,extension=None):
    if not raw or len(raw)>MAX_BYTES:
        raise ValueError('Document must be between 1 byte and 5 MiB')
    if raw.startswith(b'%PDF-'):
        if extension not in (None,'pdf'):
            raise ValueError('Document content does not match its extension')
        try:
            reader=PdfReader(BytesIO(raw),strict=True)
            if reader.is_encrypted or not 1<=len(reader.pages)<=20:
                raise ValueError()
            visited=set();budget=[0]
            banned={'/JS','/JavaScript','/OpenAction','/AA','/A','/EF','/Launch','/EmbeddedFiles','/RichMedia','/XFA','/AcroForm'}
            def inspect(value):
                budget[0]+=1
                if budget[0]>20000:
                    raise ValueError()
                if isinstance(value,IndirectObject):
                    key=(value.idnum,value.generation)
                    if key in visited:return
                    visited.add(key);inspect(value.get_object())
                elif isinstance(value,DictionaryObject):
                    if banned.intersection(map(str,value.keys())):
                        raise ValueError()
                    for child in value.values():inspect(child)
                elif isinstance(value,ArrayObject):
                    for child in value:inspect(child)
            inspect(reader.trailer)
            for page in reader.pages:
                if float(page.mediabox.width)<=0 or float(page.mediabox.height)<=0:
                    raise ValueError()
        except Exception:
            raise ValueError('Use a valid, unencrypted PDF without scripts, attachments or forms (maximum 20 pages)') from None
        return raw,'application/pdf','pdf'
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as image:
                fmt=image.format
                if fmt not in ('PNG','JPEG') or image.width*image.height>MAX_PIXELS or getattr(image,'n_frames',1)!=1:
                    raise ValueError()
                image.verify()
            expected={'PNG':{'png'},'JPEG':{'jpg','jpeg'}}[fmt]
            if extension is not None and extension not in expected:
                raise ValueError()
            with Image.open(BytesIO(raw)) as image:
                image.load()
                output=BytesIO()
                image.convert('RGB').save(output,format=fmt)
                clean=output.getvalue()
                if len(clean)>MAX_BYTES:
                    raise ValueError()
    except (ValueError,OSError,UnidentifiedImageError,Image.DecompressionBombError,Image.DecompressionBombWarning):
        raise ValueError('Use a valid PNG/JPEG image or PDF, up to 5 MiB and 20 million image pixels') from None
    return clean,'image/png' if fmt=='PNG' else 'image/jpeg','png' if fmt=='PNG' else 'jpg'


def prepare(upload):
    if upload is None or not upload.filename or any(c in upload.filename for c in ('/','\\',':','\x00')):
        raise ValueError('Choose a document with a safe filename')
    extension=Path(upload.filename).suffix.lower().lstrip('.')
    if extension not in ('pdf','png','jpg','jpeg'):
        raise ValueError('Use a PNG, JPEG or PDF document')
    raw=upload.read(MAX_BYTES+1)
    raw,media,extension=validate(raw,extension)
    return raw,media,hashlib.sha256(raw).hexdigest()


def save(raw):
    # Flat 96-bit opaque names avoid Windows path-length failures in deep roots.
    temporary=path_for('d-'+uuid.uuid4().hex[:24]+'.tmp')
    final=temporary.with_suffix('.enc')
    created=False
    try:
        with temporary.open('xb') as stream:
            created=True
            stream.write(current_app.extensions['kyc_fernet'].encrypt(raw))
            stream.flush();os.fsync(stream.fileno())
        # Exclusive publication: even an identifier collision cannot overwrite
        # a retained encrypted document. The supported target is local storage.
        os.link(temporary,final)
        temporary.unlink()
    except BaseException:
        if created:temporary.unlink(missing_ok=True)
        raise
    return str(final)


def discard(value):
    if not value:return
    path=path_for(value)
    # Only this module's new opaque files may be cleaned up after rollback.
    if not path.name.startswith('d-') or path.suffix!='.enc':
        raise ValueError('Refusing to clean a legacy document')
    path.unlink(missing_ok=True)


def read(value,key_id='legacy'):
    path=path_for(value)
    if not path.is_file():raise FileNotFoundError()
    if path.stat().st_size>MAX_BYTES*2:
        raise ValueError('Encrypted document exceeds supported size')
    key=current_app.extensions['document_keys'].get(key_id)
    if key is None:raise ValueError('Document key requires recovery')
    try:raw=key.decrypt(path.read_bytes())
    except InvalidToken:raise ValueError('Document cannot be decrypted') from None
    return validate(raw)
