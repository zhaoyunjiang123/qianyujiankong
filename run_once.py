# -*- coding: utf-8 -*-
import asyncio
from trendradar.api.scheduler import fetch_and_broadcast

asyncio.run(fetch_and_broadcast())
print("ONE_CYCLE_DONE")
