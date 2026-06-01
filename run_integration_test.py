import urllib.request
import urllib.error
import json
import time
import sys
import os

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

FRONTEND_URL = os.environ.get('FRONTEND_URL', 'http://localhost:5173')

def test_frontend():
    print(f'Testing frontend at {FRONTEND_URL}...')
    for _ in range(10):
        try:
            res = urllib.request.urlopen(FRONTEND_URL)
            if res.status == 200:
                print('Frontend is up!')
                return True
        except Exception as e:
            print(f'Frontend wait: {e}')
            time.sleep(1)
    print('Frontend failed to start.')
    return False

def test_backend_via_proxy():
    print('Testing backend via proxy...')
    url = f'{FRONTEND_URL}/api/v1/gateway/handle'
    data = json.dumps({
        "channel": "web",
        "user_id": "integration_tester",
        "message": "PIG-001 最近有什么异常吗？",
        "metadata": {}
    }).encode('utf-8')
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json', 'X-User-ID': 'integration_tester'})
    
    for _ in range(5):
        try:
            with urllib.request.urlopen(req) as response:
                body = response.read().decode('utf-8')
                res_data = json.loads(body)
                if 'success' in res_data:
                    print('Proxy Response:', json.dumps(res_data, ensure_ascii=False))
                    print('Integration test via proxy passed!')
                    return True
        except urllib.error.HTTPError as e:
            print('HTTPError:', e.code, e.read().decode())
        except Exception as e:
            print('Exception:', e)
            time.sleep(1)
    print('Integration test via proxy failed.')
    return False

if __name__ == '__main__':
    if test_frontend() and test_backend_via_proxy():
        print('\n[SUCCESS] End-to-end integration test passed!')
        sys.exit(0)
    else:
        print('\n[FAILED] End-to-end integration test failed.')
        sys.exit(1)

