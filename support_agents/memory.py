from collections import OrderedDict
import time

from redis.asyncio import Redis


class Memory:
    def __init__(self, redis_url=None, ttl=1800):
        self.ttl = ttl
        self.entries = OrderedDict()
        self.redis = Redis.from_url(
            redis_url, decode_responses=True, socket_connect_timeout=2,
            socket_timeout=2, retry_on_timeout=False,
        ) if redis_url else None

    async def close(self):
        if self.redis is not None:
            await self.redis.aclose()

    async def get(self, account, session_id):
        key = f"harbour:order:{account}:{session_id}"
        if self.redis is not None:
            return await self.redis.get(key)
        item = self.entries.get(key)
        if item and item[1] > time.monotonic():
            return item[0]
        self.entries.pop(key, None)
        return None

    async def remember(self, account, session_id, order_id):
        key = f"harbour:order:{account}:{session_id}"
        if self.redis is not None:
            await self.redis.set(key, order_id, ex=self.ttl)
            return
        self.entries[key] = (order_id, time.monotonic() + self.ttl)
        self.entries.move_to_end(key)
        if len(self.entries) > 256:
            self.entries.popitem(last=False)
