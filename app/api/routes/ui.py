from typing import Literal
import httpx
from fastapi import APIRouter, Depends, Form, Request, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.models import User, Photo
from app.core.security import decode_access_token
from app.models.models import BlacklistedToken

router = APIRouter(prefix="/ui", tags=["HTMX UI"])
templates = Jinja2Templates(directory="app/templates")

COOKIE_NAME = "ps_access_token"


def _base_url(request: Request) -> str:
    return str(request.base_url).rstrip("/")


def _get_optional_ui_user(request: Request, db: Session) -> tuple[User | None, str | None]:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None, None
    if db.query(BlacklistedToken).filter(BlacklistedToken.token == token).first():
        return None, None
    try:
        payload = decode_access_token(token)
        username = payload.get("sub")
    except ValueError:
        return None, None
    if not username:
        return None, None
    user = db.query(User).filter(User.username == username).first()
    if not user or not user.is_active:
        return None, None
    return user, token


def _require_ui_token(request: Request, db: Session) -> tuple[User, str]:
    user, token = _get_optional_ui_user(request, db)
    if not user or not token:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user, token


def _api_request(
    request: Request,
    method: str,
    path: str,
    token: str | None = None,
    **kwargs,
) -> httpx.Response:
    headers = dict(kwargs.pop("headers", {}) or {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = f"{_base_url(request)}{path}"
    with httpx.Client(timeout=20.0) as client:
        resp = client.request(method, url, headers=headers, **kwargs)
    if resp.status_code >= 400:
        detail = f"API error ({resp.status_code})"
        try:
            data = resp.json()
            if isinstance(data, dict) and data.get("detail"):
                detail = str(data["detail"])
        except Exception:
            pass
        raise HTTPException(status_code=resp.status_code, detail=detail)
    return resp


def _fetch_photos_via_api(
    request: Request,
    token: str,
    keyword: str | None = None,
    tag: str | None = None,
    sort_by: str = "date",
    order: str = "desc",
) -> list[dict]:
    params: dict[str, str] = {"sort_by": sort_by, "order": order}
    if keyword:
        params["keyword"] = keyword
    if tag:
        params["tag"] = tag
    resp = _api_request(request, "GET", "/api/photos/search", token=token, params=params)
    return resp.json()


@router.post("/register", response_class=HTMLResponse)
def ui_register(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    full_name: str | None = Form(default=None),
):
    payload = {
        "username": username,
        "email": email,
        "password": password,
        "full_name": full_name or None,
    }
    resp = _api_request(request, "POST", "/api/auth/register", json=payload)
    created = resp.json()
    return HTMLResponse(
        f'<div class="alert alert-success">Користувача <b>{created["username"]}</b> створено з роллю <b>{created["role"]}</b>. Тепер увійдіть.</div>'
    )


@router.post("/login", response_class=HTMLResponse)
def ui_login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    resp = _api_request(
        request,
        "POST",
        "/api/auth/login",
        data={"username": username, "password": password},
    )
    token = resp.json()["access_token"]
    html_resp = HTMLResponse(
        content=(
            '<div class="alert alert-success">Вхід виконано. Перенаправлення...</div>'
            '<script>window.location.href = "/";</script>'
        )
    )
    html_resp.set_cookie(key=COOKIE_NAME, value=token, httponly=True, samesite="lax", path="/")
    html_resp.headers["HX-Redirect"] = "/"
    return html_resp


@router.post("/logout", response_class=HTMLResponse)
def ui_logout(request: Request, db: Session = Depends(get_db)):
    _, token = _get_optional_ui_user(request, db)
    if token:
        _api_request(request, "POST", "/api/auth/logout", token=token)
    html_resp = HTMLResponse(
        content=(
            '<div class="alert alert-secondary">Ви вийшли із системи...</div>'
            '<script>window.location.href = "/";</script>'
        )
    )
    html_resp.delete_cookie(key=COOKIE_NAME, path="/")
    html_resp.headers["HX-Redirect"] = "/"
    return html_resp


@router.post("/photos/upload", response_class=HTMLResponse)
def ui_upload_photo(
    request: Request,
    file: UploadFile = File(...),
    description: str | None = Form(default=None),
    tags: str | None = Form(default=None),
    db: Session = Depends(get_db),
):
    user, token = _require_ui_token(request, db)
    files_payload = {"file": (file.filename or "upload.png", file.file, file.content_type or "application/octet-stream")}
    data_payload: dict[str, str] = {}
    if description is not None:
        data_payload["description"] = description
    if tags is not None:
        data_payload["tags"] = tags

    _api_request(request, "POST", "/api/photos/", token=token, files=files_payload, data=data_payload)
    photos = _fetch_photos_via_api(request, token=token)
    return templates.TemplateResponse(
        "partials/photos_grid.html",
        {"request": request, "user": user, "photos": photos},
    )


@router.get("/photos/search", response_class=HTMLResponse)
def ui_search_photos(
    request: Request,
    keyword: str | None = None,
    tag: str | None = None,
    sort_by: Literal["date", "rating"] = "date",
    order: Literal["asc", "desc"] = "desc",
    db: Session = Depends(get_db),
):
    user, token = _require_ui_token(request, db)
    photos = _fetch_photos_via_api(
        request,
        token=token,
        keyword=keyword,
        tag=tag,
        sort_by=sort_by,
        order=order,
    )
    return templates.TemplateResponse(
        "partials/photos_grid.html",
        {"request": request, "user": user, "photos": photos},
    )


@router.delete("/photos/{photo_id}", response_class=HTMLResponse)
def ui_delete_photo(photo_id: int, request: Request, db: Session = Depends(get_db)):
    user, token = _require_ui_token(request, db)
    _api_request(request, "DELETE", f"/api/photos/{photo_id}", token=token)
    photos = _fetch_photos_via_api(request, token=token)
    return templates.TemplateResponse(
        "partials/photos_grid.html",
        {"request": request, "user": user, "photos": photos},
    )


@router.post("/photos/{photo_id}/rate", response_class=HTMLResponse)
def ui_rate_photo(photo_id: int, request: Request, score: int = Form(...), db: Session = Depends(get_db)):
    user, token = _require_ui_token(request, db)
    _api_request(request, "POST", f"/api/ratings/photo/{photo_id}", token=token, json={"score": score})
    photos = _fetch_photos_via_api(request, token=token)
    return templates.TemplateResponse(
        "partials/photos_grid.html",
        {"request": request, "user": user, "photos": photos},
    )


@router.get("/photos/{photo_id}/details", response_class=HTMLResponse)
def ui_photo_details(photo_id: int, request: Request, db: Session = Depends(get_db)):
    user, token = _require_ui_token(request, db)
    db_photo = db.query(Photo).filter(Photo.id == photo_id).first()
    if not db_photo:
        raise HTTPException(status_code=404, detail="Photo not found")
    photo = _api_request(request, "GET", f"/api/photos/{db_photo.unique_slug}", token=token).json()
    comments = _api_request(request, "GET", f"/api/comments/photo/{photo_id}", token=token).json()
    return templates.TemplateResponse(
        "partials/photo_details.html",
        {"request": request, "user": user, "photo": photo, "comments": comments},
    )


@router.post("/photos/{photo_id}/transform", response_class=HTMLResponse)
def ui_transform_photo(
    photo_id: int,
    request: Request,
    preset: str = Form(...),
    db: Session = Depends(get_db),
):
    _, token = _require_ui_token(request, db)
    resp = _api_request(request, "POST", f"/api/photos/{photo_id}/transform", token=token, json={"preset": preset})
    link_data = resp.json()
    return templates.TemplateResponse(
        "partials/qr_box.html",
        {
            "request": request,
            "link": link_data,
            "qr_endpoint": link_data["qr_code_endpoint"],
        },
    )


@router.post("/photos/{photo_id}/comments", response_class=HTMLResponse)
def ui_add_comment(photo_id: int, request: Request, text: str = Form(...), db: Session = Depends(get_db)):
    user, token = _require_ui_token(request, db)
    _api_request(request, "POST", f"/api/comments/photo/{photo_id}", token=token, json={"text": text})
    db_photo = db.query(Photo).filter(Photo.id == photo_id).first()
    photo = _api_request(request, "GET", f"/api/photos/{db_photo.unique_slug}", token=token).json()
    comments = _api_request(request, "GET", f"/api/comments/photo/{photo_id}", token=token).json()
    return templates.TemplateResponse(
        "partials/photo_details.html",
        {"request": request, "user": user, "photo": photo, "comments": comments},
    )


@router.delete("/comments/{comment_id}", response_class=HTMLResponse)
def ui_delete_comment(comment_id: int, request: Request, db: Session = Depends(get_db)):
    user, token = _require_ui_token(request, db)
    # Find photo_id via existing comment record before deleting through API
    from app.models.models import Comment
    c_obj = db.query(Comment).filter(Comment.id == comment_id).first()
    if not c_obj:
        raise HTTPException(status_code=404, detail="Comment not found")
    photo_id = c_obj.photo_id
    _api_request(request, "DELETE", f"/api/comments/{comment_id}", token=token)
    db_photo = db.query(Photo).filter(Photo.id == photo_id).first()
    photo = _api_request(request, "GET", f"/api/photos/{db_photo.unique_slug}", token=token).json()
    comments = _api_request(request, "GET", f"/api/comments/photo/{photo_id}", token=token).json()
    return templates.TemplateResponse(
        "partials/photo_details.html",
        {"request": request, "user": user, "photo": photo, "comments": comments},
    )
