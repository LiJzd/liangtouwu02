import urllib.request
import json

def run_endpoint_test(name, url, payload):
    print(f"--- 测试 {name} ({url}) ---")
    data = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(req) as response:
            result = json.loads(response.read().decode('utf-8'))
            print("Status: 200 OK")
            print(f"Reply: {result.get('reply')}")
            if 'metadata' in result:
                print(f"Trace ID: {result['metadata'].get('trace_id')}")
            elif 'trace_id' in result:
                print(f"Trace ID: {result.get('trace_id')}")
    except urllib.error.HTTPError as e:
        print(f"HTTP Error: {e.code}")
        print(e.read().decode('utf-8'))
    except Exception as e:
        print(f"Error: {str(e)}")
    print()

if __name__ == "__main__":
    run_endpoint_test(
        "Web 前端入口兼容转发",
        "http://localhost:8000/api/v1/agent/chat/v2",
        {
            "user_id": "unbound_user_web",
            "messages": [{"role": "user", "content": "诊断"}],
            "metadata": {"trace_id": "real_test_web"}
        }
    )

    run_endpoint_test(
        "统一 Gateway 新入口",
        "http://localhost:8000/api/v1/gateway/handle",
        {
            "channel": "api",
            "user_id": "unbound_user_api",
            "message": "诊断",
            "image_urls": [],
            "metadata": {"trace_id": "real_test_api"}
        }
    )
