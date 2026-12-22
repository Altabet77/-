import urllib.request, urllib.parse, json

# 1. Test Airforce Imagine
try:
    prompt = 'futuristic car in desert 8k'
    url = f'https://api.airforce/v1/imagine?prompt={urllib.parse.quote(prompt)}'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=15) as r:
        print('Airforce status:', r.status, 'Content-Type:', r.headers.get('content-type'))
except Exception as e:
    print('Airforce error:', e)

# 2. Test Hercai
try:
    url = f'https://hercai.onrender.com/v3/text2image?prompt={urllib.parse.quote(prompt)}'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = json.loads(r.read().decode())
        print('Hercai image URL:', data.get('url'))
except Exception as e:
    print('Hercai error:', e)
