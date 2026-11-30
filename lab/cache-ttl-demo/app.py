import json
import sqlite3
from http.server import BaseHTTPRequestHandler, HTTPServer

from redis import Redis
from redis.exceptions import RedisError


CACHE_KEY = "demo:sample-count"
CACHE_TTL_SECONDS = 3


class DemoHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/status":
            self.send_error(404)
            return

        count, source = self.server.read_status()
        body = json.dumps({"count": count, "source": source}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class DemoServer(HTTPServer):
    def __init__(self, database, cache):
        self.database = database
        self.cache = cache
        super().__init__(("0.0.0.0", 8080), DemoHandler)

    def read_status(self):
        try:
            cached_count = self.cache.get(CACHE_KEY)
        except RedisError:
            cached_count = None
        if cached_count is not None:
            return int(cached_count), "cache"

        (count,) = self.database.execute(
            "SELECT play_count FROM sample_status WHERE id = 1"
        ).fetchone()
        try:
            self.cache.set(CACHE_KEY, count, ex=CACHE_TTL_SECONDS)
        except RedisError:
            # A temporary cache outage does not change the database value.
            pass
        return count, "database"


def main():
    database = sqlite3.connect(":memory:")
    database.execute("CREATE TABLE sample_status (id INTEGER PRIMARY KEY, play_count INTEGER)")
    database.execute("INSERT INTO sample_status VALUES (1, 3)")
    with database, Redis(host="cache", socket_timeout=1, socket_connect_timeout=1) as cache:
        with DemoServer(database, cache) as server:
            server.serve_forever()


if __name__ == "__main__":
    main()
