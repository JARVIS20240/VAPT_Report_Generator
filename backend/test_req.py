import urllib.request
import urllib.error

url = 'http://127.0.0.1:8000/api/reports/12/export'
req = urllib.request.Request(url, method='POST')

try:
    response = urllib.request.urlopen(req)
    print("STATUS:", response.status)
    print("BODY:", response.read().decode())
except urllib.error.HTTPError as e:
    print("HTTP ERROR:", e.code)
    print("BODY:", e.read().decode())
except Exception as e:
    print("ERROR:", str(e))
