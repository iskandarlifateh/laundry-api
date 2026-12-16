from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import init_db
from app.middleware import log_requests
from app.routers import auth, bookings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(title="Dorm Laundry Booking API", lifespan=lifespan)
app.middleware("http")(log_requests)
app.include_router(auth.router)
app.include_router(bookings.router)
