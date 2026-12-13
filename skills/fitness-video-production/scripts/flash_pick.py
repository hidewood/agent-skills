"""Optional, budget-limited selection from an already anonymized text card."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import ssl
import sys

ENDPOINT='api.deepseek.com'
LIMIT=96


def resolve(card,mapping,receipt):
    if receipt['card_sha256']!=hashlib.sha256(card.encode()).hexdigest():
        raise ValueError('Selection receipt is for another card')
    values=receipt['answer']
    if not isinstance(values,list) or len(values)!=4:
        raise ValueError('Expected four option numbers')
    result=[]
    for name,value in zip(('take','quote','visual','word'),values):
        options=mapping[name]
        if type(value)!=int or not 1<=value<=len(options):
            raise ValueError('Only existing integer choices are allowed')
        result.append(options[value-1])
    return result


def request(card,key):
    if not key or not isinstance(card,str) or not 1<=len(card.encode('utf8'))<=1800:
        raise ValueError("Expected an API key and a small authorized UTF-8 card")
    data={'model':'deepseek-flash','thinking':{'type':'disabled'},'max_tokens':LIMIT,
          'stream':False,'messages':[{'role':'user','content':card}]}
    body=json.dumps(data,ensure_ascii=False).encode()
    conn=http.client.HTTPSConnection(ENDPOINT,443,timeout=25,context=ssl.create_default_context())
    try:
        conn.request('POST','/chat/completions',body=body,
                     headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
        res=conn.getresponse()
        if res.status!=200:
            raise RuntimeError('Provider returned HTTP '+str(res.status))
        result=json.loads(res.read(65536))
    finally:
        conn.close()
    choice=result['choices'][0]
    usage=result['usage']
    if choice['finish_reason']!='stop' or usage['completion_tokens']>LIMIT:
        raise ValueError('Incomplete selection or unexpected usage. Use local review.')
    answer=json.loads(choice['message']['content'])
    if not isinstance(answer,list) or len(answer)!=4 or any(type(x) not in (str,int) for x in answer):
        raise ValueError('Invalid choice shape')
    return dict(answer=answer,model=result.get('model'),limit=LIMIT,
                card_sha256=hashlib.sha256(card.encode()).hexdigest(),
                usage={k:v for k,v in usage.items() if type(v)==int})


if __name__=='__main__':
    if len(sys.argv)!=3 or sys.argv[1]!='--send-once':
        sys.exit('Explicit opt-in: flash_pick.py --send-once anonymized-card.txt')
    print(json.dumps(request(Path(sys.argv[2]).read_text('utf-8-sig'),
                             os.environ.get('DEEPSEEK_API_KEY')),ensure_ascii=False))
