import requests

BASE_URL = "http://127.0.0.1:5000"

response = requests.get(BASE_URL, timeout=10)

print("Status:", response.status_code)
print("Content-Type:", response.headers.get("Content-Type"))
