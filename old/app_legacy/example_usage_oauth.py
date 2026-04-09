from app.db.db import async_session_maker
from app.functions.amocrm_oauth import get_valid_access_token
import httpx
from app.config import AMOCRM_BASE_URL


async def make_api_call():
    async with async_session_maker() as session:
        # Get a valid access token (automatically refreshes if needed)
        access_token = await get_valid_access_token(session)
        
        # Use the token in headers
        headers = {"Authorization": f"Bearer {access_token}"}
        
        # Example API call
        url = f"{AMOCRM_BASE_URL.rstrip('/')}/api/v4/leads"
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=headers)
            print(f"Status Code: {response.status_code}")
            # print(response.json())

# How to run
# asyncio.run(make_api_call())

