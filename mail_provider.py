"""Provisional Resend HTTP contract; not factory-enabled before sandbox acceptance."""
import time
from urllib.parse import urlsplit


class ResendMailAdapter:
    """Stable delivery key; stop uncertain replay before the provider's 24h limit."""
    def __init__(self, transport, api_key, sender, public_base_url, recipients):
        self.transport = transport
        self.api_key = api_key
        self.sender = sender
        self.base = public_base_url.rstrip('/')
        self.recipients = frozenset(recipients)
        if not self.recipients or '\n' in sender or '\r' in sender:
            raise ValueError('Reviewed sender and explicit sandbox recipient allowlist required')

    def send(self, message_id, payload):
        queued = payload.get('_queued_at')
        if type(queued) is not int or not 0 <= time.time()-queued < 23*3600:
            raise ValueError('delivery_replay_window_closed')
        if payload.get('recipient') not in self.recipients:
            raise ValueError('recipient_not_approved')
        purpose = payload.get('purpose')
        subjects = {'verify_email':'Verify your FxPort email', 'reset_password':'Reset your FxPort password',
                    'change_email':'Confirm your FxPort email', 'account_closed':'FxPort account update',
                    'account_state':'FxPort account update'}
        subject = subjects.get(purpose, 'FxPort account update')
        link = payload.get('url')
        body = 'There is an update to your FxPort account. Sign in to review it.'
        if link:
            if not isinstance(link, str) or not link.startswith(self.base+'/account#') or urlsplit(self.base).scheme != 'https':
                raise ValueError('invalid_account_link')
            body = subject+'. Use this private link: '+link+'\nIf you did not request this, ignore this email.'
        response = self.transport.post('https://api.resend.com/emails',
            headers={'Authorization':'Bearer '+self.api_key, 'Idempotency-Key':str(message_id)},
            json={'from':self.sender, 'to':[payload['recipient']], 'subject':subject, 'text':body},
            timeout=10, allow_redirects=False)
        # No provider errors or response bodies may reach logs or the browser.
        try:
            data = response.json()
            if response.status_code != 200 or not isinstance(data.get('id'), str) or not data['id']:
                raise ValueError()
        except Exception:
            raise ValueError('delivery_unavailable') from None
