"""Provider contract. Real transport is never selected by the default factory."""
from dataclasses import dataclass
import re
from threading import Lock
import requests


@dataclass(frozen=True)
class Result:
    outcome:str
    client_reference:str
    order_id:str|None=None
    profile_id:str|None=None
    activation:dict|None=None
    cost_units:int|None=None
    cost_currency:str='USD'
    cost_exponent:int=4
    code:str|None=None


def activation_payload(value):
    if not isinstance(value,dict):raise ValueError('Activation unavailable')
    lpa=value.get('lpa')
    if not isinstance(lpa,str) or not re.fullmatch(r'LPA:1\$[A-Za-z0-9.-]{1,253}\$[A-Za-z0-9_+/.=-]{1,256}',lpa):raise ValueError('Invalid activation payload')
    _,address,code=lpa.split('$')
    if '.' not in address or '..' in address:raise ValueError('Invalid SM-DP+ address')
    iccid=value.get('iccid')
    if not isinstance(iccid,str) or not re.fullmatch(r'[0-9]{18,22}',iccid):raise ValueError('Invalid ICCID')
    return {'lpa':lpa,'smdp_address':address,'activation_code':code,'iccid':iccid}


class FixtureEsimProvider:
    """Explicit test-only synthetic outcomes; never represents installable service."""
    name='fixture'
    idempotent_create=True
    def __init__(self):
        self.records={};self.calls=[];self.lock=Lock();self.next_outcome='ready';self.cancel_outcome='cancelled'
    def lookup(self,reference,order_id,snapshot):
        with self.lock:
            self.calls.append(('lookup',reference))
            return self.records.get(reference,Result('not_found',reference))
    def create(self,reference,snapshot):
        with self.lock:
            self.calls.append(('create',reference))
            if reference in self.records:return self.records[reference]
            outcome=self.next_outcome
            result=Result(outcome,reference,'fixture-'+reference,'profile-'+reference,
                {'lpa':'LPA:1$fixture.example.invalid$synthetic-activation','iccid':'89000000000000000001'} if outcome=='ready' else None,
                snapshot['cost_units'],snapshot['cost_currency'],snapshot['cost_exponent'])
            if outcome!='rejected':self.records[reference]=result
            return result
    def cancel(self,reference,order_id,profile_id,snapshot):
        with self.lock:
            self.calls.append(('cancel',reference))
            result=Result(self.cancel_outcome,reference,order_id,profile_id,cost_units=snapshot['cost_units'])
            if result.outcome=='cancelled':self.records[reference]=result
            return result


class EsimAccessAdapter:
    """Conservative HTTP contract target, requiring an explicitly supplied transport.

    No production/sandbox credentials are wired by the factory. Contract doubles
    exercise this class; actual account/environment acceptance is still required.
    """
    name='esimaccess'
    idempotent_create=True
    def __init__(self,access_code,transport):self.access_code=access_code;self.transport=transport
    def _post(self,path,body):
        try:
            response=self.transport.post('https://api.esimaccess.com/api/v1/open/'+path,
                headers={'RT-AccessCode':self.access_code,'Content-Type':'application/json'},json=body,timeout=10,allow_redirects=False)
            response.raise_for_status()
            value=response.json()
            if isinstance(value,dict) and type(value.get('success')) is bool:return value
        except (requests.RequestException,ValueError):pass
        return None
    def catalog(self,country):
        if not isinstance(country,str) or not re.fullmatch(r'[A-Z]{2}',country):raise ValueError('Invalid catalog country')
        value=self._post('package/list',{'locationCode':country,'type':'BASE','dataType':'1'})
        obj=value.get('obj') if value and value['success'] else None
        rows=obj.get('packageList') if isinstance(obj,dict) else None
        if not isinstance(rows,list):raise ValueError('Provider catalog is unavailable')
        normalized=[]
        for row in rows:
            if not isinstance(row,dict) or row.get('currencyCode')!='USD' or type(row.get('price')) is not int or not 0<=row['price']<=9_000_000_000_000_000 or type(row.get('volume')) is not int or row['volume']<=0 or type(row.get('duration')) is not int or row['duration']<=0 or row.get('durationUnit')!='DAY' or not isinstance(row.get('packageCode'),str) or not row['packageCode'] or not isinstance(row.get('name'),str):raise ValueError('Provider catalog requires review')
            normalized.append({'package_code':row['packageCode'],'title':row['name'],'country':country,'data_mb':row['volume']//1_000_000,'duration_days':row['duration'],'cost_units':row['price'],'cost_currency':'USD','cost_exponent':4})
        return normalized
    def create(self,reference,snapshot):
        value=self._post('esim/order',{'transactionId':reference,'amount':snapshot['cost_units'],'packageInfoList':[{'packageCode':snapshot['package_code'],'count':1,'price':snapshot['cost_units']}]})
        if not value:return Result('unknown',reference,code='provider_unavailable')
        if value['success'] is False:
            code=str(value.get('errorCode'))
            return Result('rejected' if code in {'200005','200006','200007','200011'} else 'unknown',reference,code='provider_rejected' if code in {'200005','200006','200007','200011'} else 'provider_uncertain')
        obj=value.get('obj')
        if not isinstance(obj,dict) or obj.get('transactionId',reference)!=reference or not isinstance(obj.get('orderNo'),str) or not obj['orderNo'] or len(obj['orderNo'])>120:return Result('unknown',reference,code='provider_response_invalid')
        return Result('pending',reference,obj['orderNo'])
    def lookup(self,reference,order_id,snapshot):
        if not order_id:return Result('unknown',reference,code='provider_identifier_missing')
        value=self._post('esim/query',{'orderNo':order_id,'pager':{'pageSize':5,'pageNum':1}})
        if not value:return Result('unknown',reference,order_id,code='provider_unavailable')
        if value['success'] is False:return Result('pending' if str(value.get('errorCode'))=='200010' else 'unknown',reference,order_id,code='provider_query_pending')
        obj=value.get('obj');rows=obj.get('esimList') if isinstance(obj,dict) else None
        if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict):return Result('unknown',reference,order_id,code='provider_profile_count')
        row=rows[0]
        if row.get('orderNo')!=order_id or row.get('transactionId',reference)!=reference:return Result('unknown',reference,order_id,code='provider_identity_mismatch')
        profile=row.get('esimTranNo')
        if not isinstance(profile,str) or not profile or len(profile)>120:return Result('unknown',reference,order_id,code='provider_profile_invalid')
        if row.get('esimStatus')=='CANCEL':return Result('cancelled',reference,order_id,profile)
        if row.get('esimStatus') not in ('GOT_RESOURCE','IN_USE'):return Result('pending',reference,order_id,profile)
        packages=row.get('packageList')
        if not isinstance(packages,list) or len(packages)!=1 or not isinstance(packages[0],dict) or packages[0].get('packageCode')!=snapshot['package_code']:return Result('unknown',reference,order_id,profile,code='provider_package_mismatch')
        cost=packages[0].get('price')
        if cost is not None and type(cost) is not int:return Result('unknown',reference,order_id,profile,code='provider_cost_invalid')
        try:activation=activation_payload({'lpa':row.get('ac'),'iccid':row.get('iccid')})
        except ValueError:return Result('unknown',reference,order_id,profile,code='provider_activation_invalid')
        return Result('ready',reference,order_id,profile,activation,cost)
    def cancel(self,reference,order_id,profile_id,snapshot):
        # A successful request is not proof of refunded/cancelled delivery. Query
        # authoritative profile state before crediting the customer wallet.
        if not profile_id:return Result('unknown',reference,order_id,code='provider_profile_missing')
        value=self._post('esim/cancel',{'esimTranNo':profile_id})
        if value and value['success'] is False and str(value.get('errorCode'))=='200002':
            checked=self.lookup(reference,order_id,snapshot)
            return checked if checked.outcome=='cancelled' else Result('unknown',reference,order_id,profile_id,code='cancellation_requires_review')
        return self.lookup(reference,order_id,snapshot)


def configure(app):
    mode=app.config['ESIM_PROVIDER_MODE']
    app.extensions['esim_provider']=FixtureEsimProvider() if mode=='fixture' else None
