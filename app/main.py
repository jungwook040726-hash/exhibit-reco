from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from .reco import RecoIndex, build_index, default_data_dir, recommend


app = FastAPI(title="exhibit-reco")
templates = Jinja2Templates(directory=str((default_data_dir().parent / "templates").resolve()))

_index: RecoIndex | None = None
_index_error: str | None = None


def _get_index() -> RecoIndex:
    global _index, _index_error
    if _index is not None:
        return _index
    try:
        _index = build_index(default_data_dir())
        _index_error = None
        return _index
    except Exception as e:
        _index_error = str(e)
        raise


@app.get("/", response_class=HTMLResponse)
def home(request: Request, past_id: str | None = None, k: int = 10) -> Any:
    past_list = []
    reco_list = []
    error = None
    meta: dict[str, Any] = {}

    try:
        index = _get_index()
        meta = {
            "past_file": str(index.past_file.name),
            "current_file": str(index.current_file.name),
            "past_count": len(index.past),
            "current_count": len(index.current),
        }
        past_list = [{"id": e.id, "title": e.title} for e in index.past]
        if past_id:
            reco_list = recommend(index, past_id=past_id, k=k)
    except Exception as e:
        error = str(e)

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "request": request,
            "past_id": past_id,
            "k": k,
            "past_list": past_list,
            "reco_list": reco_list,
            "error": error,
            "meta": meta,
        },
    )


@app.get("/api/past")
def api_past() -> Any:
    try:
        index = _get_index()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return [
        {
            "id": e.id,
            "title": e.title,
            "keywords": list(e.keywords),
            "group": e.group,
            "genres": list(e.genres),
        }
        for e in index.past
    ]


@app.get("/api/recommend")
def api_recommend(past_id: str = Query(...), k: int = Query(10, ge=1, le=100)) -> Any:
    try:
        index = _get_index()
        return recommend(index, past_id=past_id, k=k)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
def health() -> Any:
    ok = True
    detail = None
    try:
        _get_index()
    except Exception as e:
        ok = False
        detail = str(e)
    return {"ok": ok, "detail": detail}

