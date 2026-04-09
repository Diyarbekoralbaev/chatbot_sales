import asyncio
import httpx
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
# Импортируй свои настройки БД и модель
from app.db.db import async_session_maker, engine
from app.models.amocrm_token import AmoCRMToken
import os
from app.config import AMOCRM_CLIENT_SECRET, AMOCRM_CLIENT_ID, AMOCRM_SUBDOMAIN, AMOCRM_REDIRECT_URI


# Настройки из .env
CLIENT_ID = AMOCRM_CLIENT_ID
CLIENT_SECRET = AMOCRM_CLIENT_SECRET
SUBDOMAIN = AMOCRM_SUBDOMAIN
REDIRECT_URI = AMOCRM_REDIRECT_URI


async def initialize_tokens(auth_code: str):
    url = f"https://{SUBDOMAIN}.amocrm.ru/oauth2/access_token"

    data = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "grant_type": "authorization_code",
        "code": auth_code,
        "redirect_uri": REDIRECT_URI,
    }

    async with httpx.AsyncClient() as client:
        print(f"Отправка запроса в amoCRM для поддомена {SUBDOMAIN}...")
        response = await client.post(url, json=data)

        if response.status_code != 200:
            print(f"Ошибка! Статус: {response.status_code}")
            print(f"Ответ: {response.text}")
            return

        res_data = response.json()

        # Считаем время истечения (запас 5 минут для надежности)
        expires_at = datetime.now() + timedelta(seconds=res_data["expires_in"])

        # Сохраняем в базу через твою SQLAlchemy сессию
        async with async_session_maker() as session:
            async with session.begin():
                new_token = AmoCRMToken(
                    access_token=res_data["access_token"],
                    refresh_token=res_data["refresh_token"],
                    expires_at=expires_at
                )
                session.add(new_token)
            await session.commit()
            print("✨ Успех! Токены сохранены в базу данных.")


if __name__ == "__main__":
    code = input("Введите ваш Auth Code из amoCRM: ").strip()
    if code:
        asyncio.run(initialize_tokens(code))
    else:
        print("Код не введен!")