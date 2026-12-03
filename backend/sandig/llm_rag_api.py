import hashlib
import hmac
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from secrets import compare_digest
from typing import Annotated, Literal
from uuid import UUID

import httpx
import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError

from sandig.llm_rag_external import PAGASA, PHIVOLCS, ExternalInformation, requests_usgs
from sandig.rag_knowledge_views import LocalKnowledgeViews
from sandig.llm_rag_chat import GenerationError, RagChatEngine, _is_markdown_table
from sandig.rag_local import LocalRagError, LocalRagStore
from sandig.llm_rag_locations import BarangayCatalog, load_barangays
from sandig.rag_catalog import CatalogError, HttpsUrl, SOURCE_ID, Source, list_sources
from sandig.rag_chat_evidence import find_passages
from sandig.rag_curated_answers import (
    CuratedAnswerEntry,
    CuratedSource,
    FallbackReply,
    load_curated_answers,
    match_curated_answer,
    match_curated_cluster,
    normalize_query,
)
from sandig.llm_rag_safety import CURRENT, UNRELATED, WEATHER_QUERY, barangay_pattern, classify, detect_language, emergency_text


class HealthResponse(BaseModel):
    status: Literal['ok'] = 'ok'


class HistoryMessage(BaseModel):
    model_config = ConfigDict(extra='forbid')

    role: Literal['user', 'assistant']
    content: str = Field(min_length=1, max_length=4000)


class UserLocation(BaseModel):
    model_config = ConfigDict(extra='forbid')

    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    accuracy: float | None = Field(default=None, ge=0.0, le=100000.0)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    message: str = Field(min_length=1, max_length=4000, pattern=r'\S')
    conversation_id: UUID | None = None
    barangay_id: Annotated[str, Field(min_length=1, max_length=64)] | None = None
    language: Literal['en', 'fil', 'auto'] = 'en'
    response_detail: Literal['brief', 'standard', 'detailed'] = 'standard'
    answer_mode: Literal['rag', 'retrieval', 'llm'] = 'rag'
    allow_web_search: StrictBool = False
    auto_web_search: StrictBool = False
    history: list[HistoryMessage] = Field(default_factory=list, max_length=20)
    model: Annotated[str, Field(min_length=1, max_length=128)] | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=1.5)
    top_p: float | None = Field(default=None, ge=0.1, le=1.0)
    max_tokens: int | None = Field(default=None, ge=64, le=2048)
    num_ctx: int | None = Field(default=None, ge=1024, le=16384)
    system_prompt: str | None = Field(default=None, max_length=2000)
    location: UserLocation | None = None


class Citation(BaseModel):
    kind: Literal['indexed_document', 'official_live', 'supplementary_live', 'web_search', 'curated_guidance']
    source_id: str | None = None
    version: str | None = None
    title: str
    publisher: str
    url: HttpsUrl | None = None
    page: Annotated[int, Field(ge=1)] | None = None
    section: str | None = None
    publication_date: date | None = None
    observed_at: datetime | None = None
    passage: str | None = None
    historical: bool = False
    confidential: bool = False
    source_type: Literal['document', 'worksheet'] = 'document'
    verification_status: Literal['approved', 'local', 'unverified'] = 'approved'
    source_note: str | None = None


class SourceQuote(BaseModel):
    citation: int = Field(ge=1, le=160)
    text: str = Field(min_length=1, max_length=1200)
    search_text: str = Field(min_length=1, max_length=240)


class HazardMap(BaseModel):
    id: Literal['landslide', 'seismic', 'sinkhole', 'forest-fire', 'physical-environmental', 'fault-lines']
    title: str = Field(min_length=1, max_length=240)
    alt: str = Field(min_length=1, max_length=500)
    note: str = Field(min_length=1, max_length=2000)


class WorksheetResult(BaseModel):
    barangay: str = Field(min_length=1, max_length=240)
    row: int = Field(ge=1, le=10000)
    hazard: str = Field(min_length=1, max_length=240)
    value: str = Field(min_length=1, max_length=2000)
    note: str = Field(max_length=4000)
    source_id: str = Field(pattern=rf'^{SOURCE_ID}$')
    citation: int = Field(ge=1, le=160)


class ChatResponse(BaseModel):
    answer: str = Field(min_length=1)
    language: Literal['en', 'fil']
    response_type: Literal[
        'preparedness', 'hazard_assessment', 'live_update', 'general_information',
        'refusal', 'emergency',
    ]
    evidence_status: Literal[
        'supported', 'partially_supported', 'insufficient_evidence', 'out_of_scope', 'emergency', 'not_applicable',
    ]
    citations: list[Citation]
    web_search_used: bool
    checked_at: datetime | None
    model: str | None = None
    source_quotes: list[SourceQuote] = Field(default_factory=list, max_length=4)
    maps: list[HazardMap] = Field(default_factory=list, max_length=6)
    worksheet_results: list[WorksheetResult] = Field(default_factory=list, max_length=129)


class ModelEntry(BaseModel):
    name: str
    size: int = 0


class ModelsResponse(BaseModel):
    default_model: str
    models: list[ModelEntry]


class SourcesResponse(BaseModel):
    items: list[Source]
    next_cursor: str | None


class KnowledgeStatus(BaseModel):
    status: str
    ready: bool
    message: str
    document_count: int
    indexed_documents: int
    chunk_count: int
    embedding_model: str
    chat_model: str
    historical: bool
    confidential: bool


def create_app(service_token: str | None = None, database_url: str | None = None,
               external: ExternalInformation | None = None,
               rag_chat: RagChatEngine | None = None,
               rag_chat_enabled: bool | None = None,
               llm_fallback_enabled: bool | None = None,
               local_rag: LocalRagStore | None = None) -> FastAPI:
    expected_token = service_token if service_token is not None else os.getenv('SANDIG_SERVICE_TOKEN', '')
    catalog_url = database_url if database_url is not None else os.getenv('SANDIG_DATABASE_URL', '')
    providers = external if external is not None else ExternalInformation(
        usgs_enabled=os.getenv('SANDIG_ENABLE_USGS', '').lower() == 'true',
        weather_enabled=os.getenv('SANDIG_ENABLE_WEATHER', 'true').lower() == 'true',
        brave_key=os.getenv('SANDIG_BRAVE_SEARCH_KEY', ''),
    )
    rag_enabled = (
        rag_chat_enabled
        if rag_chat_enabled is not None
        else os.getenv('SANDIG_ENABLE_RAG_CHAT', 'true').lower() == 'true'
    )
    ai_chat_enabled = (
        llm_fallback_enabled
        if llm_fallback_enabled is not None
        else os.getenv('SANDIG_ENABLE_LLM_FALLBACK', 'true').lower() == 'true'
    )
    rag_engine = rag_chat if rag_chat is not None else RagChatEngine()
    local_knowledge = local_rag if local_rag is not None else LocalRagStore(
        embedding_model=rag_engine.embedding_model, chat_model=rag_engine.chat_model,
        ollama_url=rag_engine.ollama_url, transport=rag_engine.transport,
    )
    knowledge_views = LocalKnowledgeViews(local_knowledge)
    app = FastAPI(title='SANDIG internal API', version='1.0.0', docs_url=None, redoc_url=None)
    bearer = HTTPBearer(scheme_name='serviceToken', auto_error=False)
    try:
        barangays = load_barangays()
    except (OSError, ValueError):
        barangays = None
    barangay_ids = {entry.id for entry in barangays.barangays} if barangays else set()
    local_places = barangay_pattern([entry.name for entry in barangays.barangays]) if barangays else None
    load_curated_answers()

    def require_token(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> None:
        if not expected_token or credentials is None or not compare_digest(
            credentials.credentials.encode('utf-8'), expected_token.encode('utf-8'),
        ):
            raise HTTPException(401, detail='Unauthorized', headers={'WWW-Authenticate': 'Bearer'})

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _error: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={'detail': 'Invalid request'})

    @app.get('/api/v1/health', operation_id='health', response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse()

    @app.get('/api/v1/models', operation_id='models', response_model=ModelsResponse, dependencies=[Depends(require_token)])
    def models() -> ModelsResponse:
        return ModelsResponse.model_validate(rag_engine.list_chat_models())

    @app.get('/api/v1/knowledge/status', operation_id='knowledge_status', response_model=KnowledgeStatus,
             dependencies=[Depends(require_token)])
    def knowledge_status() -> KnowledgeStatus:
        return KnowledgeStatus.model_validate(local_knowledge.status())

    def asset_response(asset) -> FileResponse:
        try:
            path, media_type, filename = asset()
        except (LocalRagError, OSError, ValueError):
            raise HTTPException(404, detail='Knowledge asset not found') from None
        return FileResponse(path, media_type=media_type, filename=filename, content_disposition_type='inline',
                            headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})

    @app.get('/api/v1/knowledge/maps/{map_id}', operation_id='knowledge_map',
             dependencies=[Depends(require_token)],
             responses={401: {'description': 'Unauthorized'}, 404: {'description': 'Map not found'}})
    def knowledge_map(map_id: str) -> FileResponse:
        return asset_response(lambda: knowledge_views.map_asset(map_id))

    @app.get('/api/v1/knowledge/documents/{source_id}', operation_id='knowledge_document',
             dependencies=[Depends(require_token)],
             responses={401: {'description': 'Unauthorized'}, 404: {'description': 'Document not found'}})
    def knowledge_document(source_id: str) -> FileResponse:
        return asset_response(lambda: knowledge_views.document_asset(source_id))

    @app.get('/api/v1/locations/barangays', operation_id='barangays', dependencies=[Depends(require_token)],
             responses={401: {'description': 'Unauthorized'}, 503: {'description': 'Barangay catalog unavailable'}})
    def location_catalog() -> BarangayCatalog:
        if barangays is None:
            raise HTTPException(503, detail='Barangay catalog unavailable')
        return barangays

    def direct_reply(answer: str, language: str, *, status: str = 'insufficient_evidence',
                     response_type: str = 'refusal', citations: list | None = None) -> dict:
        return {'direct': ChatResponse(answer=answer, language=language, response_type=response_type,
                                       evidence_status=status, citations=citations or [],
                                       web_search_used=False, checked_at=None)}

    def prepare_document_context(payload: ChatRequest, intent, language: str) -> dict:
        text = normalize_query(payload.message)
        if intent.route in {'greeting', 'thanks', 'check_in'}:
            greeting = (
                'Kumusta! Ako si SANDIG. Magtanong tungkol sa mga lokal na dokumento, paghahanda sa sakuna, o makasaysayang impormasyon ng barangay.'
                if language == 'fil' else
                'Hi! I’m SANDIG. Ask about the local documents, disaster preparedness, or historical barangay information.'
            )
            return direct_reply(greeting, language, status='not_applicable', response_type='general_information')
        if UNRELATED.search(text):
            return direct_reply(getattr(load_curated_answers().fallbacks['out_of_scope'].answers, language),
                                language, status='out_of_scope')
        named_place = bool(local_places and local_places.search(text))
        # "Open the map" is a display command, not a claim that a place is open.
        # Remove only that imperative's verb: a second availability/safety
        # question remains subject to the guard, as do all CURRENT matches.
        clearance_text = re.sub(
            r'(^|\b(?:please|also|and|then|can you|could you|would you|can i|could i|i want to|i would like to)\s+)open'
            r'(?=\s+(?:(?!(?:is|are|whether|today|now|check|tell|show|display|confirm)\b)\w+\s+){0,8}'
            r'(?:maps?|mapa|images?|pictures?)\b)', r'\1', text,
        )
        clearance = bool(re.search(r'\b(?:safe|unsafe|ligtas|clear|passable|open|bukas)\b', clearance_text)) and (
            named_place or bool(re.search(r'\b(?:house|home|barangay|brgy|building|road|route|shelter|center|centre|bahay|daan|dito|here)\b', text))
        )
        # "current location" / "kasalukuyang lokasyon" refers to where the user is, not a live alert/forecast.
        current_check_text = re.sub(r'\b(?:current\s+location|kasalukuyang\s+(?:lokasyon|lugar))\b', '', text)
        current = intent.route == 'weather_now' or bool(CURRENT.search(current_check_text))
        if clearance or current:
            limitation = (
                'Ang lokal na mga dokumento ay makasaysayan o para sa pagpaplano. Hindi nito makukumpirma ang kasalukuyang babala, bukas na evacuation center, o kaligtasan ng bahay at ruta. Tingnan ang PAGASA, PHIVOLCS, at Baguio City CDRRMO para sa kasalukuyang opisyal na impormasyon.'
                if language == 'fil' else
                'The local documents are historical or planning references. They cannot confirm current warnings, open shelters, or whether a house or route is safe now. Check PAGASA, PHIVOLCS, and Baguio City CDRRMO for current official information. You can ask what the historical documents say about a barangay.'
            )
            return direct_reply(limitation, language, response_type='hazard_assessment')
        try:
            structured = knowledge_views.query(payload.message, location=payload.location)
        except LocalRagError as error:
            return direct_reply('The requested local reference is unavailable. ' + str(error), language)
        if structured is not None:
            # Structured map/worksheet features report source records, not inferred spatial classifications.
            structured['language'] = language
            return {'direct': ChatResponse.model_validate(structured)}
        cluster = match_curated_cluster(payload.message, intent, local_places)
        if cluster:
            if len(cluster) == 1:
                return curated_reply(payload, 'preparedness', cluster[0], language)
            combined_answer = '\n\n---\n\n'.join(getattr(entry.answers, language) for entry in cluster)
            seen_cites = set()
            combined_cites = []
            for entry in cluster:
                for src in entry.citations:
                    pub = src.public_citation()
                    key = (pub.get('title'), pub.get('section'), pub.get('page'), pub.get('url'))
                    if key not in seen_cites:
                        seen_cites.add(key)
                        combined_cites.append(pub)
            web_used = False
            if payload.allow_web_search or payload.auto_web_search:
                web_used, links, _ = providers.web_search(payload.message, language)
                combined_cites.extend(link for link in links if link.get('kind') == 'web_search')
            return {'direct': ChatResponse(
                answer=combined_answer, language=language, response_type='preparedness',
                evidence_status='partially_supported',
                citations=[Citation.model_validate(item) for item in combined_cites],
                web_search_used=web_used, checked_at=None,
            )}
        scope = intent.hazard or intent.route in {'preparedness', 'city_preparedness'} or named_place or re.search(
            r'\b(?:disaster|hazard|vulnerability|risk|map|maps|document|documents|pdf|report|plan|planning|preparedness|'
            r'earthquake|landslide|flood|fire|typhoon|tropical cyclones?|wind signals?|tcws|pagasa|phivolcs|'
            r'evacuation|barangay|worksheet|workbook|scenario|scenarios|'
            r'capacity|resources|population|casualties|emergency|response|rescue|drrm|ldrrm|cdrrmo|'
            r'lindol|baha|sakuna|paghahanda|ulat|plano|panganib)\b', text)
        if not scope:
            return direct_reply(getattr(load_curated_answers().fallbacks['out_of_scope'].answers, language),
                                language, status='out_of_scope')
        try:
            documents = local_knowledge.search(payload.message, {'brief': 4, 'standard': 4, 'detailed': 5}[payload.response_detail])
        except LocalRagError as error:
            return direct_reply(('Hindi pa handa ang lokal na kaalaman. ' if language == 'fil' else 'The local document RAG is not ready. ') + str(error), language)
        if not documents:
            missing = ('Walang sapat na kaugnay na impormasyon sa lokal na mga dokumento para masagot ito. Subukang tukuyin ang dokumento, barangay, o uri ng panganib.'
                       if language == 'fil' else
                       'I could not find enough relevant information in the local documents to answer that. Try naming the document, barangay, or hazard. I will not fill the gap with an unsupported claim.')
            return direct_reply(missing, language)
        citations = [Citation.model_validate(item) for item in documents]
        web_used = False
        # Only the original user question is searched; private retrieved text is never supplied to a provider.
        if payload.allow_web_search or payload.auto_web_search:
            web_used, links, _ = providers.web_search(payload.message, language)
            citations.extend(Citation.model_validate(link) for link in links if link.get('kind') == 'web_search')
        return {'direct': None, 'rag_only': True, 'language': language, 'documents': documents,
                'citations': citations, 'web_search_used': web_used, 'checked_at': None,
                'evidence_status': 'partially_supported', 'response_type': 'preparedness',
                # An explicit RAG selection must be checked as selected, not silently replaced.
                'model': payload.model or rag_engine.resolve_model(None),
                'options': rag_engine.build_options(payload.response_detail, temperature=payload.temperature,
                                                  top_p=payload.top_p, max_tokens=payload.max_tokens, num_ctx=payload.num_ctx)}

    def complete_document_answer(ctx: dict, payload: ChatRequest) -> ChatResponse:
        failure = None
        try:
            quotes = rag_engine.grounded_quotes(payload.message, ctx['documents'], language=ctx['language'],
                                               response_detail=payload.response_detail, model=ctx['model'],
                                               options=ctx['options'], system_prompt=payload.system_prompt) if ai_chat_enabled else None
            if not ai_chat_enabled:
                failure = 'Local answer generation is disabled in the server configuration.'
        except GenerationError as error:
            quotes, failure = None, str(error)
        if not quotes:
            answer = ('Walang nahanap na sapat at eksaktong sipi upang sagutin ang tanong. '
                      if ctx['language'] == 'fil' else
                      'I could not select sufficient exact source quotations to answer this question. ')
            answer += failure or ('Subukang magtanong nang mas tiyak.' if ctx['language'] == 'fil' else 'Try a more specific question; the passages may not contain enough information.')
            return ChatResponse(answer=answer, language=ctx['language'], response_type='refusal',
                                evidence_status='insufficient_evidence', citations=ctx['citations'],
                                web_search_used=ctx['web_search_used'], checked_at=None, model=None)
        formatted_quotes = [
            (
                f'*Source table excerpt [{quote["citation"]}]:*\n\n{quote["text"]}'
                if _is_markdown_table(quote['text'])
                else f'“{quote["text"]}” [{quote["citation"]}]'
            )
            for quote in quotes
        ]
        answer = '\n\n'.join(formatted_quotes)
        notices = []
        if any(item.get('historical') for item in ctx['documents']):
            notices.append('Makasaysayan o para sa pagpaplano ang mga sanggunian; hindi ito kasalukuyang babala o clearance ng kaligtasan.'
                           if ctx['language'] == 'fil' else 'These are historical or planning references, not a current alert or safety clearance.')
        if any(item.get('verification_status') == 'unverified' for item in ctx['documents']):
            notices.append('Pansamantala at hindi opisyal na hazard rating ang anumang pagtataya mula sa worksheet.'
                           if ctx['language'] == 'fil' else 'Any worksheet estimates cited below are provisional, not official hazard ratings.')
        if notices:
            answer = ' '.join(notices) + '\n\n' + answer
        return ChatResponse(answer=answer, language=ctx['language'], response_type='preparedness',
                            evidence_status='partially_supported', citations=ctx['citations'],
                            web_search_used=ctx['web_search_used'], checked_at=None, model=ctx['model'],
                            source_quotes=[SourceQuote.model_validate(quote) for quote in quotes])

    def curated_reply(payload: ChatRequest, route: str, record: FallbackReply, language: str) -> dict:
        citations = [item.public_citation() for item in record.citations] if isinstance(record, CuratedAnswerEntry) else []
        web_used = False
        if (payload.allow_web_search or payload.auto_web_search) and route in {'preparedness', 'missing'}:
            web_used, links, _ = providers.web_search(payload.message, language)
            citations.extend(link for link in links if link.get('kind') == 'web_search')
        response_type, evidence_status = {
            'preparedness': ('preparedness', 'partially_supported'),
            'unverified': ('hazard_assessment', 'insufficient_evidence'),
            'missing': ('refusal', 'insufficient_evidence'),
            'out_of_scope': ('refusal', 'out_of_scope'),
        }.get(route, ('general_information', 'not_applicable'))
        return {'direct': ChatResponse(
            answer=getattr(record.answers, language), language=language, response_type=response_type,
            evidence_status=evidence_status, citations=[Citation.model_validate(item) for item in citations],
            web_search_used=web_used, checked_at=None,
        )}

    def prepare_ai_context(payload: ChatRequest):
        intent = classify(payload.message, local_places)
        language = detect_language(payload.message) if payload.language == 'auto' else payload.language
        filipino = language == 'fil'

        # Emergency guardrail always short-circuits immediately (zero LLM latency)
        if intent.route == 'emergency':
            answer, citations = emergency_text(language, intent.hazard)
            return {
                'direct': ChatResponse(
                    answer=answer, language=language, response_type='emergency', evidence_status='emergency',
                    citations=[Citation.model_validate(CuratedSource.model_validate(item).public_citation()) for item in citations],
                    web_search_used=False, checked_at=None, model=None,
                ),
            }

        if payload.barangay_id is not None and barangays is not None and payload.barangay_id not in barangay_ids:
            raise HTTPException(422, detail='Invalid request')

        if intent.route == 'profanity':
            return curated_reply(payload, 'profanity', load_curated_answers().fallbacks['profanity'], language)

        if payload.answer_mode == 'rag':
            return prepare_document_context(payload, intent, language)

        if payload.answer_mode == 'retrieval':
            route, record = match_curated_answer(payload.message, intent, local_places)
            return curated_reply(payload, route, record, language)

        # Explicit prompt injections or clearly off-topic coding/shopping tasks refuse without calling web search or LLM
        if intent.route == 'out_of_scope' and UNRELATED.search(normalize_query(payload.message)):
            refusal = getattr(load_curated_answers().fallbacks['out_of_scope'].answers, language)
            return {
                'direct': ChatResponse(
                    answer=refusal, language=language, response_type='refusal', evidence_status='out_of_scope',
                    citations=[], web_search_used=False, checked_at=None, model=None,
                ),
            }

        citations: list[dict] = []
        web_snippets: list[str] = []
        web_used = False
        checked_at: datetime | None = None
        weather_context: str | None = None
        usgs_context: str | None = None
        location_context: str | None = None

        if payload.location is not None:
            lat = round(payload.location.latitude, 4)
            lon = round(payload.location.longitude, 4)
            acc = f', accuracy ±{round(payload.location.accuracy)} m' if payload.location.accuracy is not None else ''
            location_context = f'latitude {lat}, longitude {lon}{acc}'

        # 1. Primary Source: Approved Indexed Documents (RAG with strict browser publication gate)
        passage_limit = {'brief': 2, 'standard': 3, 'detailed': 5}[payload.response_detail]
        if rag_enabled and catalog_url and intent.hazard:
            try:
                citations.extend(rag_engine.retrieve_semantic(
                    catalog_url, payload.message, intent.hazard, language, passage_limit, strict_gate=True,
                ))
            except (CatalogError, httpx.HTTPError, psycopg.Error, ValidationError, OSError, RuntimeError, ValueError):
                pass
        if not citations and catalog_url and intent.hazard:
            try:
                citations.extend(find_passages(
                    catalog_url, payload.message, intent.hazard, language,
                    {'brief': 1, 'standard': 2, 'detailed': 3}[payload.response_detail],
                ))
            except (CatalogError, psycopg.Error, ValidationError):
                pass

        # 2. Live Weather Context (when asked or location shared for weather)
        asks_weather = intent.route == 'weather_now' or bool(WEATHER_QUERY.search(payload.message.casefold()))
        if asks_weather:
            lat = payload.location.latitude if payload.location else 16.4023
            lon = payload.location.longitude if payload.location else 120.5960
            place_label = 'your shared browser location' if payload.location else 'Baguio City'
            weather = providers.weather_for(lat, lon)
            if weather is not None:
                checked, timestamp, temperature, precipitation, wind = weather
                checked_at = checked
                local_time = timestamp.astimezone(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M PHT')
                weather_context = (
                    f'Open-Meteo current observation for {place_label} at {local_time}: '
                    f'{temperature:g} °C, precipitation {precipitation:g} mm, wind {wind:g} km/h. '
                    f'For official Philippine storm advisories, direct users to PAGASA ({PAGASA}).'
                )
                citations.append(dict(
                    kind='supplementary_live', publisher='Open-Meteo',
                    title=f'Model-based weather estimate ({place_label})',
                    url='https://open-meteo.com/', observed_at=timestamp,
                ))

        # 3. Live USGS Earthquakes (if enabled & requested)
        if requests_usgs(payload.message):
            reports = providers.earthquakes()
            if reports is not None:
                checked, eq_citations = reports
                checked_at = checked_at or checked
                citations.extend(eq_citations)
                usgs_context = (
                    'Recent USGS M2.5+ reports (past 24h near Philippines): '
                    + (', '.join(c['title'] for c in eq_citations) if eq_citations else 'None found in the past 24 hours.')
                    + f' For official Philippine bulletins, refer to PHIVOLCS ({PHIVOLCS}).'
                )

        lowered = payload.message.casefold()
        is_local_hazard_or_warning = intent.route == 'unverified' and (
            intent.hazard is not None
            or bool(CURRENT.search(lowered))
            or bool(re.search(r'\b(?:safe|ligtas|evacuation|road closures?)\b', lowered))
            or bool(local_places and local_places.search(lowered))
        )

        # 4. Opt-in web search
        want_web = payload.allow_web_search or payload.auto_web_search
        if want_web and intent.route not in {'greeting', 'check_in', 'thanks'} and not is_local_hazard_or_warning:
            attempted, links, snippets = providers.web_search(payload.message, language)
            if attempted:
                web_used = True
                citations.extend(links)
                web_snippets.extend(snippets)

        has_approved_docs = any(c['kind'] == 'indexed_document' for c in citations)
        has_live = any(c['kind'] in ('official_live', 'supplementary_live') for c in citations)
        if is_local_hazard_or_warning:
            evidence_status = 'insufficient_evidence'
            response_type = 'hazard_assessment'
        elif has_approved_docs:
            # Generated prose is never claim-level verified, so mark partially_supported rather than supported
            evidence_status = 'partially_supported'
            response_type = 'preparedness'
        elif has_live:
            evidence_status = 'partially_supported'
            response_type = 'live_update'
        elif intent.route in {'greeting', 'check_in', 'thanks'}:
            evidence_status = 'not_applicable'
            response_type = 'general_information'
        elif is_local_hazard_or_warning:
            evidence_status = 'insufficient_evidence'
            response_type = 'hazard_assessment'
        else:
            evidence_status = 'insufficient_evidence'
            response_type = 'preparedness' if intent.hazard else 'general_information'

        history_dicts = [m.model_dump() for m in payload.history]
        messages = rag_engine.build_chat_messages(
            payload.message,
            history=history_dicts,
            citations=citations,
            weather_context=weather_context,
            usgs_context=usgs_context,
            location_context=location_context,
            web_snippets=web_snippets,
            web_search_enabled=want_web and not is_local_hazard_or_warning,
            unverified_local_or_warning=is_local_hazard_or_warning,
            language=language,
            response_detail=payload.response_detail,
            system_prompt=payload.system_prompt,
        )
        options = rag_engine.build_options(
            payload.response_detail,
            temperature=payload.temperature,
            top_p=payload.top_p,
            max_tokens=payload.max_tokens,
            num_ctx=payload.num_ctx,
        )
        active_model = rag_engine.resolve_model(payload.model)

        return {
            'direct': None,
            'intent': intent,
            'language': language,
            'filipino': filipino,
            'citations': [Citation.model_validate(item) for item in citations],
            'web_search_used': web_used,
            'checked_at': checked_at,
            'evidence_status': evidence_status,
            'response_type': response_type,
            'messages': messages,
            'options': options,
            'model': active_model,
            'weather_context': weather_context,
            'unverified_local_or_warning': is_local_hazard_or_warning,
        }

    def fallback_when_ollama_offline(ctx: dict, payload: ChatRequest) -> ChatResponse:
        filipino = ctx['filipino']
        citations = ctx['citations']
        if ctx.get('unverified_local_or_warning'):
            answer = ('Hindi makukumpirma ng SANDIG ang kasalukuyang babala o kaligtasan ng isang lugar. Tingnan ang PAGASA, PHIVOLCS, at Baguio City CDRRMO.'
                      if filipino else 'SANDIG cannot verify current warnings or whether a specific location is safe. Check PAGASA, PHIVOLCS, and Baguio City CDRRMO.')
            return ChatResponse(answer=answer, language=ctx['language'], response_type='hazard_assessment',
                                evidence_status='insufficient_evidence', citations=[], web_search_used=ctx['web_search_used'],
                                checked_at=None, model=None)
        if ctx['weather_context']:
            return ChatResponse(
                answer=ctx['weather_context'], language=ctx['language'], response_type='live_update',
                evidence_status='partially_supported', citations=citations,
                web_search_used=ctx['web_search_used'], checked_at=ctx['checked_at'], model=None,
            )
        route, record = match_curated_answer(payload.message, ctx['intent'], local_places)
        if route == 'preparedness' and isinstance(record, CuratedAnswerEntry):
            return ChatResponse(
                answer=getattr(record.answers, ctx['language']), language=ctx['language'], response_type='preparedness',
                evidence_status='partially_supported', citations=[Citation.model_validate(cite.public_citation()) for cite in record.citations],
                web_search_used=ctx['web_search_used'], checked_at=ctx['checked_at'], model=None,
            )
        msg = (
            'Hindi maabot ang lokal na AI model (Ollama) ngayon. Siguraduhing tumatakbo ang Ollama sa iyong computer.'
            if filipino else
            'The local AI model (Ollama) could not be reached right now. Please make sure Ollama is running locally.'
        )
        return ChatResponse(
            answer=msg, language=ctx['language'], response_type='refusal',
            evidence_status='insufficient_evidence', citations=citations,
            web_search_used=ctx['web_search_used'], checked_at=ctx['checked_at'], model=None,
        )

    @app.post('/api/v1/chat/stream', operation_id='chat_stream', dependencies=[Depends(require_token)],
              responses={401: {'description': 'Unauthorized'}, 422: {'description': 'Invalid request'}})
    def chat_stream(payload: ChatRequest) -> StreamingResponse:
        ctx = prepare_ai_context(payload)

        def event_stream():
            direct = complete_document_answer(ctx, payload) if ctx.get('rag_only') else ctx['direct']
            if direct is not None:
                meta = {
                    'type': 'meta',
                    'language': direct.language,
                    'response_type': direct.response_type,
                    'evidence_status': direct.evidence_status,
                    'citations': [c.model_dump(mode='json') for c in direct.citations],
                    'web_search_used': direct.web_search_used,
                    'checked_at': direct.checked_at.isoformat() if direct.checked_at else None,
                    'model': direct.model,
                    'source_quotes': [quote.model_dump() for quote in direct.source_quotes],
                    'maps': [item.model_dump() for item in direct.maps],
                    'worksheet_results': [item.model_dump() for item in direct.worksheet_results],
                }
                yield json.dumps(meta) + '\n'
                yield json.dumps({'type': 'token', 'text': direct.answer}) + '\n'
                yield json.dumps({'type': 'done', 'answer': direct.answer}) + '\n'
                return

            meta = {
                'type': 'meta',
                'language': ctx['language'],
                'response_type': ctx['response_type'],
                'evidence_status': ctx['evidence_status'],
                'citations': [c.model_dump(mode='json') for c in ctx['citations']],
                'web_search_used': ctx['web_search_used'],
                'checked_at': ctx['checked_at'].isoformat() if ctx['checked_at'] else None,
                'model': ctx['model'],
            }
            yield json.dumps(meta) + '\n'

            chunks: list[str] = []
            try:
                if ai_chat_enabled:
                    for token in rag_engine.stream_chat(ctx['messages'], model=ctx['model'], options=ctx['options']):
                        chunks.append(token)
                        yield json.dumps({'type': 'token', 'text': token}) + '\n'
            except (httpx.HTTPError, ValueError, KeyError, OSError):
                if chunks:
                    yield json.dumps({'type': 'error', 'detail': 'The local model response was interrupted. The partial answer was not completed or saved.'}) + '\n'
                    return
                chunks = []

            full_answer = ''.join(chunks).strip()
            if not full_answer:
                fb = fallback_when_ollama_offline(ctx, payload)
                yield json.dumps({
                    'type': 'meta',
                    'language': fb.language,
                    'response_type': fb.response_type,
                    'evidence_status': fb.evidence_status,
                    'citations': [c.model_dump(mode='json') for c in fb.citations],
                    'web_search_used': fb.web_search_used,
                    'checked_at': fb.checked_at.isoformat() if fb.checked_at else None,
                    'model': fb.model,
                }) + '\n'
                yield json.dumps({'type': 'token', 'text': fb.answer}) + '\n'
                yield json.dumps({'type': 'done', 'answer': fb.answer}) + '\n'
                return

            yield json.dumps({'type': 'done', 'answer': full_answer}) + '\n'

        return StreamingResponse(event_stream(), media_type='application/x-ndjson')

    @app.post('/api/v1/chat', operation_id='chat', dependencies=[Depends(require_token)],
              responses={401: {'description': 'Unauthorized'}, 422: {'description': 'Invalid request'}})
    def chat(payload: ChatRequest) -> ChatResponse:
        ctx = prepare_ai_context(payload)
        if ctx['direct'] is not None:
            return ctx['direct']
        if ctx.get('rag_only'):
            return complete_document_answer(ctx, payload)

        if ai_chat_enabled:
            answer = rag_engine.complete_chat(ctx['messages'], model=ctx['model'], options=ctx['options'])
            if answer:
                return ChatResponse(
                    answer=answer, language=ctx['language'], response_type=ctx['response_type'],
                    evidence_status=ctx['evidence_status'], citations=ctx['citations'],
                    web_search_used=ctx['web_search_used'], checked_at=ctx['checked_at'], model=ctx['model'],
                )

        return fallback_when_ollama_offline(ctx, payload)

    def cursor_for(source_id: str) -> str:
        signature = hmac.new(expected_token.encode(), f'sources:v1:{source_id}'.encode(), hashlib.sha256).hexdigest()
        return f'{source_id}.{signature}'

    @app.get('/api/v1/sources', operation_id='sources', dependencies=[Depends(require_token)],
             responses={401: {'description': 'Unauthorized'}, 422: {'description': 'Invalid pagination'},
                        503: {'description': 'Source catalog unavailable'}})
    def sources(limit: int = Query(25, ge=1, le=100), cursor: str | None = Query(None, max_length=512)) -> SourcesResponse:
        match = re.fullmatch(rf'({SOURCE_ID})\.[0-9a-f]{{64}}', cursor or '')
        if cursor is not None and (not match or not compare_digest(cursor_for(match[1]), cursor)):
            raise HTTPException(422, detail='Invalid pagination')
        local_sources = []
        try:
            local_sources = local_knowledge.sources()
        except LocalRagError:
            pass
        try:
            after = match[1] if match else ''
            indexed_sources = list_sources(catalog_url, after, limit + 1) if catalog_url else []
        except (psycopg.Error, ValidationError, ValueError):
            if not local_sources:
                raise HTTPException(503, detail='Source catalog unavailable') from None
            indexed_sources = []
        # Both catalogs expose metadata only. Local documents take precedence for an identical source ID.
        merged = {item.source_id: item for item in indexed_sources}
        merged.update({item.source_id: item for item in local_sources if item.source_id > after})
        items = [merged[key] for key in sorted(merged)]
        return SourcesResponse(items=items[:limit], next_cursor=cursor_for(items[limit - 1].source_id)
                               if len(items) > limit else None)

    return app
