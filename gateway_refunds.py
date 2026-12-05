"""External refund receipts are separate from wallet credits and reversals."""
from dataclasses import dataclass
from threading import Lock
import requests


@dataclass(frozen=True)
class RefundResult:
    outcome:str
    reference:str
    transaction_reference:str
    amount_minor:int
    currency:str
    provider_id:str|None=None


class FixtureRefundProvider:
    idempotent_create=True
    def __init__(self):self.records={};self.calls=[];self.lock=Lock();self.next_outcome='processed'
    def lookup(self,reference,transaction,amount,currency):
        with self.lock:
            self.calls.append(('lookup',reference))
            return self.records.get(reference,RefundResult('not_found',reference,transaction,amount,currency))
    def create(self,reference,transaction,amount,currency):
        with self.lock:
            self.calls.append(('create',reference))
            if reference not in self.records:self.records[reference]=RefundResult(self.next_outcome,reference,transaction,amount,currency,'fixture-refund-'+reference)
            return self.records[reference]


class PaystackRefundAdapter:
    idempotent_create=True
    def __init__(self,secret_key,transport):self.secret_key=secret_key;self.transport=transport
    def _call(self,method,path,**kwargs):
        try:
            response=self.transport.request(method,'https://api.paystack.co/'+path,headers={'Authorization':'Bearer '+self.secret_key,'Content-Type':'application/json'},timeout=10,allow_redirects=False,**kwargs)
            response.raise_for_status();value=response.json()
            if isinstance(value,dict) and value.get('status') is True:return value.get('data')
        except (requests.RequestException,ValueError):pass
        return None
    def lookup(self,reference,transaction,amount,currency):
        data=self._call('GET','refund',params={'reference':reference})
        if data==[]:return RefundResult('not_found',reference,transaction,amount,currency)
        if not isinstance(data,list) or len(data)!=1 or not isinstance(data[0],dict):return RefundResult('unknown',reference,transaction,amount,currency)
        row=data[0];payment=row.get('transaction')
        if row.get('reference')!=reference or not isinstance(payment,dict) or payment.get('reference')!=transaction or type(row.get('amount')) is not int or row['amount']!=amount or row.get('currency')!=currency or type(row.get('id')) not in (str,int):return RefundResult('unknown',reference,transaction,amount,currency)
        status=row.get('status')
        outcome='processed' if status=='processed' else 'failed' if status=='failed' else 'processing' if status in ('pending','processing','needs-attention') else 'unknown'
        return RefundResult(outcome,reference,transaction,amount,currency,str(row['id']))
    def create(self,reference,transaction,amount,currency):
        # A create response/HTTP 409 is never treated as completed cash movement.
        self._call('POST','refund',json={'transaction':transaction,'amount':amount,'currency':currency,'reference':reference})
        return self.lookup(reference,transaction,amount,currency)
