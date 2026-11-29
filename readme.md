# PhotoShare — Full-Stack Photo Sharing & QR Studio

**PhotoShare** — це вебзастосунок для завантаження, трансформації, оцінювання та обговорення світлин із підтримкою генерації QR-кодів, рольової моделі доступу (RBAC) та сучасного SPA-інтерфейсу.

---

## Встановлення та запуск

### 1. Налаштування змінних оточення
Створіть файл `.env` у корені проєкту та заповніть параметри підключення до бази даних, JWT та Cloudinary:

```env
DATABASE_URL=postgresql+psycopg2://postgres:password@localhost:5432/photoshare
SECRET_KEY=your_super_secret_jwt_key
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60

CLOUDINARY_CLOUD_NAME=your_cloud_name
CLOUDINARY_API_KEY=your_api_key
CLOUDINARY_API_SECRET=your_api_secret
```

### 2. Запуск Backend (FastAPI)

```bash
# Створення та активація віртуального середовища
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows

# Встановлення залежностей
pip install -r requirements.txt

# Запуск сервера розробки
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Інтерактивна документація API (Swagger UI) буде доступна за адресою: `http://localhost:8000/docs`.

### 3. Запуск Frontend (Vue 3 + Vite)

```bash
cd frontend

# Встановлення пакетів
npm install

# Запуск dev-сервера
npm run dev
```

Фронтенд відкриється за адресою `http://localhost:5173` (усі запити до `/api` автоматично проксіюються на `http://localhost:8000`).

---
### 4.Запуск з Docker Compose

docker compose up


## Основні API-ендпоінти

| Метод | Шлях | Опис | Доступ |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/register` | Реєстрація нового користувача | Публічний |
| `POST` | `/api/auth/login` | Отримання JWT-токена | Публічний |
| `GET` | `/api/users/me` | Перегляд власних даних | Авторизований |
| `PUT` | `/api/users/me` | Редагування `full_name` та `bio` | Авторизований |
| `GET` | `/api/users/{username}` | Публічний профіль користувача | Публічний |
| `PATCH` | `/api/users/{username}/ban` | Блокування/розблокування користувача | `admin` |
| `POST` | `/api/photos/` | Завантаження нової світлини з тегами | Авторизований |
| `GET` | `/api/photos/search` | Пошук, фільтрація та сортування світлин | Авторизований |
| `POST` | `/api/photos/{id}/transform` | Створення трансформації та QR-посилання | Власник / `admin` |
| `POST` | `/api/ratings/photo/{id}` | Оцінювання чужої світлини (`1–5`) | Авторизований |
| `POST` | `/api/comments/photo/{id}` | Додавання коментаря | Авторизований |