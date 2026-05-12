# Quiz editor

Minimal full-stack quiz editor (FastAPI + React + SQLAlchemy). **PostgreSQL** (or SQLite for quick dev) holds **users and quiz rows**; **MongoDB** holds each quiz’s **questions JSON** (`quiz_contents` collection, `quiz_id`). Both SQL DB and Mongo must be reachable for the API to work.

## Project layout

- `backend/` — REST API (auth, quizzes, CRUD); calls AI service over HTTP for generation
- `ai-service/` — separate FastAPI app; **OpenAI** Responses API (`/v1/responses`) → quiz JSON
- `frontend/` — Vite, React, React Router, Axios (редактор; панель ведущего для живой игры)
- `play-ui/` — отдельный Vite React UI только для игроков (код комнаты + ник)
- `docker-compose.yml` — optional PostgreSQL 16, MongoDB 7, optional `ai-service` image

## AI microservice (OpenAI)

Generation is **not** implemented inside `backend/`. The main API forwards prompts to **`ai-service`**, which uses the official OpenAI API (`openai` Python SDK).

| Item | Value |
|------|--------|
| Service URL (local default) | `http://127.0.0.1:8100` |
| Endpoint | `POST /v1/generate-quiz-questions` |
| Body | `{"prompt": "...", "context_text": "...", "quiz_mode": "standard" \| "jeopardy"}` (`quiz_mode` опционален, по умолчанию `standard`). Контекст обычно собирается в backend из загруженных **.txt / .pdf / .doc / .docx / .pptx** (текст извлекается до вызова AI). |
| Response | `{"questions": [ ... ]}` — для `standard` это MCQ; для `jeopardy` у каждого вопроса есть `round_title`, `category_title`, `points`, один верный ответ |

**Run locally:**

```bash
cd ai-service
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # set OPENAI_API_KEY
uvicorn app.main:app --reload --host 0.0.0.0 --port 8100
```

In **`backend/.env`** set `AI_SERVICE_URL=http://127.0.0.1:8100`. Optionally set the same secret in **`AI_SERVICE_API_KEY`** (backend) and **`SERVICE_API_KEY`** (ai-service) so only your backend can call the AI service.

**Docker:** `docker compose up -d ai-service` builds `ai-service/` and publishes port **8100**. Pass `OPENAI_API_KEY` (and optionally `AI_SERVICE_INTERNAL_KEY` for `SERVICE_API_KEY`) via environment or a root `.env` file used by Compose.

## Backend

### Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # set MONGODB_URL; SQL defaults work for SQLite
```

By default the API uses `sqlite:///./quiz.db` in the `backend` working directory. For PostgreSQL, set `DATABASE_URL` in `.env` (see `.env.example`). SQL tables are created automatically on backend startup.

**Контекстные файлы для AI-генерации:** поддерживаются `.txt`, `.pdf`, `.docx`, `.pptx` и устаревший **`.doc`**. Для `.doc` в образе Docker установлен `antiword`. Локально без Docker для `.doc` нужна утилита `antiword` в `PATH` (например `brew install antiword` на macOS).

**RAG + Wikipedia:** при **загруженных файлах** в модель уходит **только** пользовательский текст (RAG или полный текст). **Без файлов** — **только** блок из Wikidata/Википедии по промпту (нужен `WIKI_CONTEXT_ENABLED=true`). Один из источников обязан дать непустой контекст, иначе API вернёт 400. Число вопросов: по умолчанию **10**, либо из промпта («создай **15** вопросов» и т.п.); модель должна вернуть ровно это число, иначе 400. Для Wikimedia задайте `HTTP_USER_AGENT`.

**MongoDB** (`MONGODB_URL`, `MONGODB_DB_NAME` in `.env`) is required: start local Mongo (`docker compose up -d mongo`) or point `MONGODB_URL` at your cluster. Migration **004** removes the old JSON column from SQL; existing question data in SQLite/Postgres is **not** copied automatically—export/import separately if you need it.

### Run

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- API: `http://localhost:8000`
- OpenAPI docs: `http://localhost:8000/docs`
- Health: `GET /health`

### PostgreSQL and MongoDB with Docker

```bash
# from repo root
docker compose up -d db mongo
```

Then in `backend/.env`:

```env
DATABASE_URL=postgresql://quiz:quiz@localhost:5432/quiz_db
MONGODB_URL=mongodb://127.0.0.1:27017
MONGODB_DB_NAME=quiz_editor
```

Then start backend; tables will be created automatically.

## Frontend

### Setup

```bash
cd frontend
npm install
```

### Run

```bash
npm run dev
```

The Vite dev server proxies `/auth`, `/quizzes`, `/questions`, `/answers`, `/play`, `/health`, and **`/ws` (WebSocket)** to `http://127.0.0.1:8000`. Start the backend on port **8000** (or change `vite.config.js`).

### Auth (browser UI)

- Open the app → **Register** or **Sign in**.
- JWT is stored in `localStorage`; **Sign out** clears it.
- Each user only sees and edits **their own** quizzes (`owner_id` on the backend).

Public API routes (no token): `POST /auth/register`, `POST /auth/login`.  
All `/quizzes` routes require header `Authorization: Bearer <token>`.

Optional: set `VITE_API_BASE_URL=http://localhost:8000` in `frontend/.env` to call the API directly instead of using the proxy.

Optional: `VITE_PLAY_UI_ORIGIN` — базовый URL приложения для игроков (в панели «Живая игра»). Локально по умолчанию `http://localhost:5174`; в Docker Compose для образа `frontend` задаётся `http://localhost:8081`.

### Живая игра (Jackbox / Kahoot-стиль)

1. Запустите backend (`:8000`), откройте редактор (`frontend`, `:5173`), войдите в аккаунт.
2. В карточке квиза нажмите **Создать комнату** — появится код и ссылка для игроков.
3. Запустите **`play-ui`** (`cd play-ui && npm run dev` → `http://localhost:5174`). Игроки вводят код и имя; ведущий в редакторе нажимает **Начать игру**, затем **Следующий вопрос** после показа результатов. На каждый вопрос **10 секунд**; счёт игроков обновляется после раунда.

**Docker:** сервис `play-ui` публикует **8081**; в `backend` в `CORS_ORIGINS` уже добавлены `5174` и `8081`. Nginx у `frontend` и `play-ui` проксирует `/ws/` на backend с заголовками WebSocket.

**Если при регистрации видите «Not Found»:**

1. Откройте `http://localhost:8000/docs` — должны быть `POST /auth/register` и `POST /auth/login`. Если их нет, backend запущен со **старого кода**: остановите uvicorn, в каталоге `backend` выполните `pip install -r requirements.txt`, снова запустите `uvicorn`.
2. Запускайте UI через **`npm run dev`** (прокси на API). Для **`npm run preview`** без прокси задайте в `.env`: `VITE_API_BASE_URL=http://127.0.0.1:8000` и пересоберите, либо используйте значение по умолчанию в `client.js` для preview (уже указывает на `:8000`).

## API summary

| Method | Path | Description |
|--------|------|-------------|
| POST | `/auth/register` | Register → JWT |
| POST | `/auth/login` | Login → JWT |
| GET | `/auth/me` | Current user (Bearer) |
| POST | `/quizzes` | Create quiz |
| GET | `/quizzes` | List quizzes |
| GET | `/quizzes/{id}` | Full quiz JSON structure |
| PATCH | `/quizzes/{id}` | Update title |
| DELETE | `/quizzes/{id}` | Delete quiz |
| POST | `/quizzes/{quiz_id}/questions` | Add question |
| PATCH | `/quizzes/{quiz_id}/questions/{question_id}` | Update question |
| DELETE | `/quizzes/{quiz_id}/questions/{question_id}` | Delete question |
| POST | `/quizzes/{quiz_id}/questions/{question_id}/answers` | Add answer |
| PATCH | `/quizzes/{quiz_id}/questions/{question_id}/answers/{answer_id}` | Update answer |
| DELETE | `/quizzes/{quiz_id}/questions/{question_id}/answers/{answer_id}` | Delete answer |
| POST | `/quizzes/{quiz_id}/ai-generate` | AI: промпт + файлы; backend собирает контекст через **локальный RAG** (top-k чанки, fastembed) и **Wikidata + ru.wikipedia** (API), затем вызывает ai-service |
| POST | `/play/rooms` | Создать комнату для выбранного квиза (Bearer); ответ: `code`, `question_count`, … |
| WS | `/ws/play/{code}` | Игрок: `hello` + `role: player`, `nickname`; ведущий: `hello` + `role: host`, JWT. Сообщения: `start_game`, `next_question`, `end_question_now`, `answer` |

Quiz structure is persisted as JSON in `quizzes.structure`, for example:

```json
{
  "questions": [
    {
      "text": "What is ...?",
      "type": "mcq",
      "difficulty": "medium",
      "answers": [
        { "text": "A", "is_correct": false },
        { "text": "B", "is_correct": true }
      ]
    }
  ]
}
```

## CORS

Backend reads `CORS_ORIGINS` (comma-separated). По умолчанию в коде указаны `http://localhost:5173` и `http://localhost:5174` (редактор и play-ui).
