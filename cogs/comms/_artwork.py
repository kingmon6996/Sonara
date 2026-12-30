import asyncio
import io
import logging

import requests


async def download_track_artwork(track) -> io.BytesIO | None:
    artwork_url = getattr(track, "artwork_url", None)
    if not artwork_url:
        return None

    try:
        response = await asyncio.to_thread(requests.get, artwork_url, timeout=5)
        response.raise_for_status()
        if not response.content:
            return None
        return io.BytesIO(response.content)
    except requests.RequestException as error:
        logging.warning("Failed to download artwork for %s: %s", track.title, error)
        return None
