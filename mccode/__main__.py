from mccode.elevation import require_admin
require_admin()
from .process_guard import arm
arm()
import uvicorn
# Uvicorn's default single-worker asyncio loop uses the Windows Proactor loop,
# which supports subprocess tools. No deprecated event-loop policy is needed.
uvicorn.run('mccode.server:app',host='127.0.0.1',port=5123,loop='asyncio')
