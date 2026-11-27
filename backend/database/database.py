# import os
# from motor.motor_asyncio import AsyncIOMotorClient
# from dotenv import load_dotenv

# load_dotenv()

# MONGO_URI = os.getenv("MONGO_URI")

# # Initialize Motor client
# client = AsyncIOMotorClient(MONGO_URI)

# # Database and Collection names
# db = client.bidguard_ai
# audits_collection = db.get_collection("audit_logs")


"""MongoDB (Atlas) connection + shared helpers."""
import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")

client = AsyncIOMotorClient(MONGO_URI)
db = client.bidguard_ai

audits_collection = db.get_collection("audit_logs")          # one row per bidder per analysis
analyses_collection = db.get_collection("tender_analyses")   # full tender comparison results
registry_collection = db.get_collection("company_registry")  # master verification registry


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def serialize(value):
    """Make Mongo documents JSON-safe (ObjectId -> str, datetimes -> ISO-8601 UTC)."""
    if isinstance(value, dict):
        return {k: serialize(v) for k, v in value.items()}
    if isinstance(value, list):
        return [serialize(v) for v in value]
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    if type(value).__name__ == "ObjectId":
        return str(value)
    return value
