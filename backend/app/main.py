from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import init_sql_schema
from app.play import router as play_router
from app.play.ws import register_play_websocket
from app.question_media import ensure_media_root, media_root
from app.routers import answers, auth, meta, questions, quizzes

settings = get_settings()
origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]

app = FastAPI(title="Quiz Editor API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(meta.router)
app.include_router(quizzes.router)
app.include_router(questions.router)
app.include_router(answers.router)
app.include_router(play_router.router)

register_play_websocket(app)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    """Корень API: в браузере по умолчанию пусто — даём ссылки вместо «голого» 404."""
    return {
        "service": "Quiz Editor API",
        "docs": "/docs",
        "openapi": "/openapi.json",
        "health": "/health",
        "auth_register": "POST /auth/register",
        "auth_login": "POST /auth/login",
        "hint": "Фронтенд редактора: `cd frontend && npm run dev` → http://localhost:5173",
    }


@app.get("/register", include_in_schema=False)
@app.get("/register/", include_in_schema=False)
def register_browser_hint() -> dict[str, str]:
    """Частая ошибка: открывают /register в браузере; API только POST."""
    return {
        "message": "Регистрация — POST JSON на /auth/register; в браузере откройте приложение или /docs.",
        "use": "POST /auth/register",
        "docs": "/docs",
    }


@app.on_event("startup")
def startup() -> None:
    init_sql_schema()
    ensure_media_root()


app.mount(
    "/media/questions",
    StaticFiles(directory=str(media_root())),
    name="question_media",
)
