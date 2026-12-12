import json
from urllib.request import urlopen, Request

class Tuner:
    def __init__(self, base='http://127.0.0.1:9090'):
        self.base=base
    def request(self,path,params=None):
        request=self.base+path if params is None else Request(self.base+path,data=json.dumps(params).encode(),headers={"Content-Type":"application/json"},method="POST")
        with urlopen(request,timeout=3) as response:
            data=json.load(response)
        if not isinstance(data,dict) or data.get('error') or data.get('ok') is False:
            raise RuntimeError(str(data))
        return data
    def status(self):
        return self.request('/api/status')
    def control(self,**params):
        return self.request('/api/control',params)
