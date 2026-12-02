"""The workbench HTTP API, and the built frontend served from the same origin.

It listens on 127.0.0.1 only. Requests must name this computer in the Host header (blocks
DNS-rebinding pages), and anything that changes data must carry `X-Workbench: 1` with a JSON
body: a page on another site cannot add that header without a CORS preflight, and this server
never answers preflights, so only the workbench itself can change data.
"""
from __future__ import annotations

from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar
from urllib.parse import urlsplit

from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__, docs, quotes, rules
from .config import Settings, get_settings
from .db import make_engine, make_sessionmaker, session_scope
from .errors import NotFound, OutreachError
from .migrate import ensure_db
from .models import Campaign, Draft, Lead
from .schemas import (
    CampaignInfo, CampaignList, Counts, DocOut, DocSave, DraftChange, DraftOut, DueItem, Empty, ErrorOut,
    LeadDetail, LeadOut, LeadPatch, Limits, LogOut, Meta, Overview, QuoteBuild, QuoteDetail, QuoteItemPatch,
    QuoteList, QuoteOpen, QuoteOpened, SkipBody, StatusOption, Summary, TodoItem,
)
from .services import Clock, Outreach, open_campaign

LOCAL_HOSTS = {"localhost", "127.0.0.1"}
MAX_BODY = 1 << 20
SAFE_METHODS = {"GET", "HEAD"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "font-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
T = TypeVar("T")


@dataclass
class Runtime:
    settings: Settings
    engine: Engine
    sessions: sessionmaker[Session]
    clock: Clock

    def run(self, campaign: str, fn: Callable[[Outreach], T]) -> T:
        with session_scope(self.sessions) as s:
            svc = Outreach(s, open_campaign(s, self.settings, campaign, self.clock), self.settings, self.clock)
            return fn(svc)


def _hostname(value: str) -> str:
    try:
        return (urlsplit("//" + value).hostname or "").lower()
    except ValueError:
        return ""


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def create_app(settings: Settings | None = None, clock: Clock | None = None, engine: Engine | None = None,
               migrate: bool = True) -> FastAPI:
    settings = settings or get_settings()
    engine = engine or make_engine(settings.db_url)
    if migrate:
        ensure_db(engine)
    rt = Runtime(settings, engine, make_sessionmaker(engine), clock or Clock())

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        engine.dispose()

    app = FastAPI(title="Outreach workbench", version=__version__, docs_url=None, redoc_url=None,
                  openapi_url="/api/openapi.json", lifespan=lifespan,
                  responses={400: {"model": ErrorOut}, 404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
    app.state.runtime = rt

    # ---- guard and headers --------------------------------------------------------------------

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if _hostname(request.headers.get("host", "")) not in LOCAL_HOSTS:
            return _error(403, "forbidden host")
        if request.method not in SAFE_METHODS:
            if request.headers.get("x-workbench") != "1" or \
                    not request.headers.get("content-type", "").startswith("application/json"):
                return _error(403, "forbidden")
            origin = request.headers.get("origin")
            if origin and _hostname(urlsplit(origin).netloc) not in LOCAL_HOSTS:
                return _error(403, "forbidden origin")
            length = request.headers.get("content-length") or "0"
            if not length.isdigit() or int(length) > MAX_BODY:
                return _error(413, "too large")
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = CSP
        if request.url.path.startswith("/api/") or \
                response.headers.get("content-type", "").startswith("text/html"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(OutreachError)
    async def _outreach_error(_r: Request, e: OutreachError):
        return _error(e.status_code, str(e))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_r: Request, e: RequestValidationError):
        first = e.errors()[0] if e.errors() else {}
        where = ".".join(str(x) for x in first.get("loc", ()) if x != "body")
        return _error(422, f"请求格式不对：{where} {first.get('msg', '')}".strip())

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_r: Request, e: StarletteHTTPException):
        return _error(e.status_code, str(e.detail))

    # ---- API ----------------------------------------------------------------------------------

    api = APIRouter(prefix="/api")

    @api.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @api.get("/meta")
    def meta() -> Meta:
        return Meta(version=__version__, closed=list(rules.CLOSED), channels=list(rules.CHANNELS), limits=Limits(),
                    statuses=[StatusOption(value=s, label=rules.STATUS_LABELS[s]) for s in rules.STATUSES])

    @api.get("/campaigns")
    def campaigns() -> CampaignList:
        names = docs.list_campaigns(settings.campaigns_dir)
        with session_scope(rt.sessions) as s:
            ids = dict(s.execute(select(Campaign.name, Campaign.id)).all())
            pending = dict(s.execute(select(Draft.campaign_id, func.count()).where(Draft.status == "pending")
                                     .group_by(Draft.campaign_id)).all())
            leads = dict(s.execute(select(Lead.campaign_id, func.count()).group_by(Lead.campaign_id)).all())
        return CampaignList(root=str(settings.campaigns_dir), campaigns=[
            CampaignInfo(name=n, pending=pending.get(ids.get(n), 0), leads=leads.get(ids.get(n), 0)) for n in names])

    c = APIRouter(prefix="/api/campaigns/{campaign}")

    @c.get("/overview")
    def overview(campaign: str) -> Overview:
        def go(svc: Outreach) -> Overview:
            drafts = svc.drafts()
            states = [svc.state_of(d) for d in drafts if d.status in rules.OPEN_DRAFT]
            pending = [d for d in drafts if d.status == "pending"]
            open_by_lead = {d.lead_id for d in drafts if d.status in rules.OPEN_DRAFT}
            codes = {d.id: d.code for d in drafts}
            summary = svc.today_summary()
            return Overview(
                campaign=svc.campaign.name, path=str(svc.dir), today=svc.today().isoformat(),
                summary=Summary(**summary),
                counts=Counts(pending=len(pending), blocked=sum(1 for d in pending if svc.blockers_of(d)),
                              ready=states.count("ok"),
                              stale=sum(1 for s in states if s in ("expired", "changed", "blocked")),
                              sent_today=summary["total"], leads=len(svc.leads())),
                due=[DueItem(id=lead.code, business=lead.business, city=lead.city, channel=lead.channel,
                             last_contact=lead.last_contact.isoformat() if lead.last_contact else "",
                             touches=lead.touches, next=kind, has_draft=lead.id in open_by_lead)
                     for lead, kind in svc.due()],
                todos=[TodoItem(**t) for t in docs.check_items(svc.dir)],
                playbook_status=docs.playbook_status(svc.dir),
                recent=[LogOut.of(e, codes.get(e.draft_id)) for e in svc.log_entries(limit=20)],
            )
        return rt.run(campaign, go)

    @c.get("/drafts")
    def list_drafts(campaign: str, status: list[str] = Query(default=[])) -> list[DraftOut]:
        return rt.run(campaign, lambda svc: [DraftOut.of(svc, d) for d in svc.drafts(status or None)])

    def draft_action(campaign: str, fn: Callable[[Outreach], Draft]) -> DraftOut:
        return rt.run(campaign, lambda svc: DraftOut.of(svc, fn(svc)))

    @c.post("/drafts/{code}/approve")
    def approve(campaign: str, code: str, body: DraftChange) -> DraftOut:
        return draft_action(campaign, lambda svc: svc.approve_draft(code, body.base_hash, body.text, body.subject))

    @c.post("/drafts/{code}/save")
    def save(campaign: str, code: str, body: DraftChange) -> DraftOut:
        return draft_action(campaign, lambda svc: svc.save_draft(code, body.base_hash, body.text, body.subject))

    @c.post("/drafts/{code}/unapprove")
    def unapprove(campaign: str, code: str, body: Empty) -> DraftOut:
        return draft_action(campaign, lambda svc: svc.unapprove_draft(code))

    @c.post("/drafts/{code}/skip")
    def skip(campaign: str, code: str, body: SkipBody) -> DraftOut:
        return draft_action(campaign, lambda svc: svc.skip_draft(code, body.reason))

    @c.post("/drafts/{code}/restore")
    def restore(campaign: str, code: str, body: Empty) -> DraftOut:
        return draft_action(campaign, lambda svc: svc.restore_draft(code))

    @c.get("/leads")
    def list_leads(campaign: str, status: list[str] = Query(default=[])) -> list[LeadOut]:
        return rt.run(campaign, lambda svc: [LeadOut.of(x) for x in svc.leads(status or None)])

    def detail(svc: Outreach, lead: Lead) -> LeadDetail:
        codes = {d.id: d.code for d in lead.drafts}
        return LeadDetail(lead=LeadOut.of(lead), drafts=[DraftOut.of(svc, d) for d in lead.drafts],
                          log=[LogOut.of(e, codes.get(e.draft_id)) for e in svc.log_entries(lead)])

    @c.get("/leads/{code}")
    def get_lead(campaign: str, code: str) -> LeadDetail:
        return rt.run(campaign, lambda svc: detail(svc, svc.lead(code)))

    @c.patch("/leads/{code}")
    def patch_lead(campaign: str, code: str, body: LeadPatch) -> LeadDetail:
        def go(svc: Outreach) -> LeadDetail:
            lead = svc.lead(code)
            if body.status is not None:
                svc.set_status(lead, body.status)
            if body.notes is not None:
                svc.set_notes(lead, body.notes)
            svc.s.flush()
            return detail(svc, lead)
        return rt.run(campaign, go)

    @c.get("/docs/{doc}")
    def get_doc(campaign: str, doc: str) -> DocOut:
        return rt.run(campaign, lambda svc: DocOut(**vars(docs.read_doc(svc.dir, doc))))

    @c.put("/docs/{doc}")
    def put_doc(campaign: str, doc: str, body: DocSave) -> DocOut:
        return rt.run(campaign, lambda svc: DocOut(**vars(docs.write_doc(svc.dir, doc, body.text, body.version))))

    # 报价单: files under OUTREACH_HOME/quotes, not campaign data (see quotes.py).
    q = APIRouter(prefix="/api/quotes")

    @q.get("")
    def list_quotes() -> QuoteList:
        return quotes.list_runs(settings)

    @q.get("/{name}")
    def get_quote(name: str) -> QuoteDetail:
        return quotes.detail(settings, name)

    @q.patch("/{name}/items/{offer_id}")
    def patch_quote_item(name: str, offer_id: str, body: QuoteItemPatch) -> QuoteDetail:
        return quotes.set_excluded(settings, name, offer_id, body.excluded)

    @q.post("/{name}/build")
    def build_quote(name: str, body: QuoteBuild) -> QuoteDetail:
        return quotes.rebuild(settings, name, body)

    @q.post("/{name}/open")
    def open_quote(name: str, body: QuoteOpen) -> QuoteOpened:
        return QuoteOpened(path=str(quotes.open_target(settings, name, body.target)))

    @q.get("/{name}/photos/{offer_id}", include_in_schema=False)
    def quote_photo(name: str, offer_id: str) -> FileResponse:
        return FileResponse(quotes.photo_path(settings, name, offer_id), media_type="image/jpeg")

    app.include_router(api)
    app.include_router(c)
    app.include_router(q)

    # ---- frontend -----------------------------------------------------------------------------

    dist = settings.frontend_dist

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def frontend(path: str):
        if path.startswith("api/"):
            raise NotFound("not found")
        index = dist / "index.html"
        if not index.is_file():
            return PlainTextResponse(f"工作台页面不在 {dist}。请重新安装 b2b-outreach skill（setup 会检查这一项）。", status_code=503)
        target = (dist / path).resolve()
        if path and target.is_file() and target.is_relative_to(dist.resolve()):
            return FileResponse(target, headers=_cache_headers(target))
        return FileResponse(index, media_type="text/html")

    return app


def _cache_headers(p: Path) -> dict[str, str]:
    # Vite puts a content hash in every file name under assets/, so those can be cached for good.
    return {"Cache-Control": "public, max-age=31536000, immutable"} if p.parent.name == "assets" else {}
