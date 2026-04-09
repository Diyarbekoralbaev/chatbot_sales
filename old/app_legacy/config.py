import os
from dotenv import load_dotenv
import pytz
import datetime

TASHKENT_TZ = pytz.timezone("Asia/Tashkent")

load_dotenv()

DB_USER = os.getenv("DB_USER")
DB_PASS = os.getenv("DB_PASS")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")

AMOCRM_CLIENT_SECRET = os.getenv("AMOCRM_CLIENT_SECRET")
AMOCRM_CLIENT_ID = os.getenv("AMOCRM_CLIENT_ID")
AMOCRM_AUTH = os.getenv("AMOCRM_AUTH")
AMOCRM_BASE_URL = os.getenv("AMOCRM_BASE_URL")
AMOCRM_REDIRECT_URI = os.getenv("AMOCRM_REDIRECT_URI")
AMOCRM_SUBDOMAIN = os.getenv("AMOCRM_SUBDOMAIN")
AMOCRM_BOT_USER_IDS = os.getenv("AMOCRM_BOT_USER_IDS")

AMOJO_V2_SCOPE_ID = os.getenv("AMOJO_V2_SCOPE_ID")
AMOJO_V2_SECRET = os.getenv("AMOJO_V2_SECRET")
AMOJO_V2_BOT_REF_ID = os.getenv("AMOJO_V2_BOT_REF_ID")
AMOJO_V2_CHANNEL_ID = os.getenv("AMOJO_V2_CHANNEL_ID")
AMOJO_V2_ACCOUNT_ID = os.getenv("AMOJO_V2_ACCOUNT_ID")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL")



def now_tashkent():
    return datetime.datetime.now(TASHKENT_TZ)
