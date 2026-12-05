"""Single-host upload admission. No file I/O occurs inside a money transaction."""
from contextlib import contextmanager
from pathlib import Path
import os
from flask import current_app
from sqlalchemy import select
from extensions import db
from models import KycSubmission,User
import document_storage as storage

RESERVATION_BYTES=7*1024*1024
class UploadLimit(ValueError):pass

def tree_bytes(root):
    total=0;entries=0;pending=[root]
    while pending:
        with os.scandir(pending.pop()) as items:
            for entry in items:
                entries+=1
                if entries>100000 or entry.is_symlink() or Path(entry.path).is_junction():raise UploadLimit('Document storage requires review. Contact support.')
                if entry.is_dir(follow_symlinks=False):pending.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):total+=entry.stat(follow_symlinks=False).st_size
    return total

def check_capacity(user_id=None):
    root=Path(current_app.config['UPLOAD_FOLDER'])
    if tree_bytes(root)+RESERVATION_BYTES>current_app.config['KYC_GLOBAL_STORAGE_BYTES']:raise UploadLimit('Document storage is at its admission limit. Contact support; existing documents are retained.')
    if user_id is not None:
        paths=set(db.session.scalars(select(KycSubmission.document_path).where(KycSubmission.user_id==user_id,KycSubmission.document_path.is_not(None)).distinct().limit(current_app.config['KYC_MAX_DOCUMENTS_PER_ACCOUNT']+1)))
        user=db.session.get(User,user_id)
        if user and user.kyc_document_file:paths.add(user.kyc_document_file)
        if len(paths)>=current_app.config['KYC_MAX_DOCUMENTS_PER_ACCOUNT']:raise UploadLimit('Your retained-document limit needs support review. Existing documents have not been removed.')
        used=0
        for value in paths:
            path=storage.path_for(value)
            if path.is_symlink():raise UploadLimit('Document storage requires review. Contact support.')
            if path.exists():used+=path.stat().st_size
        if used+RESERVATION_BYTES>current_app.config['KYC_ACCOUNT_STORAGE_BYTES']:raise UploadLimit('Your document storage limit needs support review. Existing documents have not been removed.')

@contextmanager
def admission():
    root=Path(current_app.config['UPLOAD_FOLDER']);path=root/'.upload-admission.lock'
    if path.is_symlink():raise UploadLimit('Document storage requires review. Contact support.')
    with path.open('a+b') as stream:
        if stream.tell()==0:stream.write(b'0');stream.flush()
        stream.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:raise UploadLimit('Another identity upload is being processed. Wait and retry.') from None
        try:yield
        finally:
            stream.seek(0)
            if os.name=='nt':msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(stream.fileno(),fcntl.LOCK_UN)
