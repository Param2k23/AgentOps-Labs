import asyncio
import hashlib
import json
import math

from redis.asyncio import Redis
from redis.exceptions import RedisError

from config.settings import get_settings


def valid(vector, dimension):
    return (
        isinstance(vector, list)
        and len(vector) == dimension
        and all(type(x) in (float, int) and math.isfinite(x) for x in vector)
        and any(vector)
    )


async def query_vector(encoder, document, text):
    settings = get_settings()

    async def encode():
        return await asyncio.to_thread(encoder.generate_embedding, text)

    if not settings.redis_url or encoder.model_name != "all-MiniLM-L6-v2":
        return await encode()
    identity = [
        str(document.world_id),
        str(document.id),
        document.checksum,
        str(document.updated_at),
        encoder.model_name,
        text,
    ]
    key = (
        "agentlab:query:v1:" + hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    )
    try:
        async with Redis.from_url(
            settings.redis_url, socket_timeout=0.3, socket_connect_timeout=0.3
        ) as client:
            cached = await client.get(key)
            if cached and valid(vector := json.loads(cached), 384):
                return vector
            vector = await encode()
            try:
                if valid(vector, 384):
                    await client.set(key, json.dumps(vector), ex=settings.cache_ttl)
            except RedisError:
                pass
            return vector
    except (RedisError, ValueError, OSError):
        return await encode()
