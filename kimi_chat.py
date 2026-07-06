import requests

headers = {
    "Authorization": "Bearer sk-kimi-GXu45fuL74GnVmWdOuwDjxzXYFt9kp04dEcLhPIEUoLRVza3Pq7Rxgzv7fnaNtkF"
}

response = requests.get("https://api.moonshot.cn/v1/models", headers=headers)
print(response.status_code)
print(response.json())