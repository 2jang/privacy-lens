"""API 문서 화면(Scalar).

FastAPI 기본 문서(Swagger UI /docs, ReDoc /redoc)는 끄고, /docs 에서 Scalar 로 같은 OpenAPI 문서(/openapi.json)를 보여 준다.
Scalar 스크립트는 jsDelivr 에서 버전을 고정해 받고, 무결성 해시(SRI)로 받은 파일이 그 버전 그대로인지 브라우저가 확인한다.
"""
import html
import json

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

SCALAR_VERSION = "1.87.0"
SCALAR_SCRIPT = f"https://cdn.jsdelivr.net/npm/@scalar/api-reference@{SCALAR_VERSION}/dist/browser/standalone.js"
SCALAR_INTEGRITY = "sha384-+sgZYb2eSTs2GLw3iFI0qYbCoogQntMNTpDj7r+JdL53zyrzVGjlh2zhF9SPmc7M"


def scalar_html(title: str, openapi_url: str) -> str:
    config = {
        "url": openapi_url,
        "agent": {"disabled": True},  # AI 질문 기능은 문서를 Scalar 서버로 올리므로 끈다
        "telemetry": False,
        "showDeveloperTools": "never",
    }
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
</head>
<body>
<div id="app"></div>
<script src="{SCALAR_SCRIPT}" integrity="{SCALAR_INTEGRITY}" crossorigin="anonymous"></script>
<script>Scalar.createApiReference("#app", {json.dumps(config)});</script>
</body>
</html>
"""


def add_scalar_docs(app: FastAPI, path: str = "/docs") -> None:
    """앱에 Scalar 문서 화면을 붙인다. 앱은 docs_url=None, redoc_url=None 으로 만든다."""

    @app.get(path, include_in_schema=False)
    def scalar_docs() -> HTMLResponse:
        return HTMLResponse(
            scalar_html(f"{app.title} 문서", app.openapi_url or "/openapi.json"),
            headers={"Cache-Control": "no-cache"},
        )


_ERROR_SCHEMA = {
    "type": "object",
    "properties": {"detail": {"type": "string", "description": "오류 안내 문구"}},
    "required": ["detail"],
}

_ADMIN_HEADER_PARAM = {
    "name": "X-PL-Admin",
    "in": "header",
    "required": True,
    "description": "게이트웨이 관리 키 (PL_ADMIN_KEY)",
    "schema": {"type": "string"},
}

_ENGINE_LIST_SCHEMA = {
    "type": "object",
    "properties": {
        "engines": {
            "type": "array",
            "description": "등록된 분석 엔진 목록",
            "items": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "healthy": {"type": "boolean"},
                    "busy": {"type": "boolean"},
                    "engine_ready": {"type": "boolean"},
                },
            },
        },
        "total": {"type": "integer"},
        "alive": {"type": "integer"},
        "busy": {"type": "integer"},
    },
}


def _json_resp(desc: str, schema: dict) -> dict:
    return {"description": desc, "content": {"application/json": {"schema": schema}}}


def _multipart_body(props: dict, required: list[str]) -> dict:
    return {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {"type": "object", "properties": props, "required": required},
            }
        },
    }


def _json_body(props: dict, required: list[str], example: dict) -> dict:
    return {
        "required": True,
        "content": {
            "application/json": {
                "schema": {"type": "object", "properties": props, "required": required, "example": example},
            }
        },
    }


GATEWAY_OPENAPI_OPS: dict[tuple[str, str], dict] = {
    ("/analyze", "post"): {
        "tags": ["분석 · 가림"],
        "summary": "사진 속 개인정보 탐지·판정",
        "description": "올린 사진을 대기열 순서대로 분석 엔진에 배정해 OCR·객체 검출·개인정보 판정을 수행합니다. 사진과 원문은 저장하지 않습니다.",
        "requestBody": _multipart_body(
            {
                "image": {"type": "string", "format": "binary", "description": "검사할 사진 파일 (최대 25MB)"},
                "ticket": {
                    "type": "string",
                    "pattern": "^[A-Za-z0-9-]{8,64}$",
                    "description": "진행 상황 조회·중복 요청 식별용 번호표 (생략 시 서버가 발급)",
                },
                "judge": {
                    "type": "string",
                    "description": "판단 모델 설정 JSON 문자열 (비우면 기본 규칙 판정 사용)",
                },
            },
            ["image"],
        ),
        "responses": {
            "200": _json_resp(
                "탐지된 개인정보 영역·심각도·근거 리포트와 화면 표시용 미리 보기",
                {
                    "type": "object",
                    "properties": {
                        "report": {"type": "object", "description": "탐지 항목, 심각도, 근거 문구, 문서 묶음 정보"},
                        "preview": {"type": "string", "description": "미리 보기 이미지 (Base64)"},
                        "preview_scale": {"type": "number", "description": "원본 대비 미리 보기 축소 비율"},
                    },
                    "required": ["report", "preview", "preview_scale"],
                },
            ),
            "400": _json_resp("빈 파일 또는 잘못된 요청 형식", _ERROR_SCHEMA),
            "413": _json_resp("파일 크기 한도(25MB) 초과", _ERROR_SCHEMA),
            "422": _json_resp("사진(image) 누락", _ERROR_SCHEMA),
            "503": _json_resp("대기열 포화 또는 사용 가능한 분석 엔진 없음", _ERROR_SCHEMA),
        },
    },
    ("/redact", "post"): {
        "tags": ["분석 · 가림"],
        "summary": "선택 영역 가림 및 메타데이터 제거",
        "description": "선택하거나 직접 그린 영역을 배경색 덮기 후 흐림(blur) 또는 단색(solid)으로 가리고, EXIF 등 메타데이터를 제거한 JPEG를 반환합니다.",
        "requestBody": _multipart_body(
            {
                "image": {"type": "string", "format": "binary", "description": "원본 사진 파일 (최대 25MB)"},
                "boxes": {"type": "string", "default": "[]", "description": "가릴 영역 좌표 목록(JSON 배열)"},
                "style": {
                    "type": "string",
                    "enum": ["blur", "solid"],
                    "default": "blur",
                    "description": "가림 방식 (blur: 주변색 덮기 후 흐림, solid: 어두운 단색)",
                },
                "ticket": {
                    "type": "string",
                    "pattern": "^[A-Za-z0-9-]{8,64}$",
                    "description": "요청 번호표 (생략 시 서버가 발급)",
                },
            },
            ["image"],
        ),
        "responses": {
            "200": _json_resp(
                "메타데이터가 제거된 가림 완료 JPEG 데이터",
                {
                    "type": "object",
                    "properties": {
                        "file": {"type": "string", "description": "가림 처리된 JPEG 파일 (Base64)"},
                        "bytes": {"type": "integer", "description": "결과 파일 바이트 크기"},
                        "selected_count": {"type": "integer", "description": "가림 처리한 영역 수"},
                    },
                    "required": ["file", "bytes", "selected_count"],
                },
            ),
            "400": _json_resp("잘못된 영역 좌표 또는 가림 방식", _ERROR_SCHEMA),
            "413": _json_resp("파일 크기 한도(25MB) 초과", _ERROR_SCHEMA),
            "422": _json_resp("사진(image) 누락", _ERROR_SCHEMA),
            "503": _json_resp("대기열 포화 또는 분석 엔진 연결 실패", _ERROR_SCHEMA),
        },
    },
    ("/redact/preview", "post"): {
        "tags": ["분석 · 가림"],
        "summary": "가림 결과 축소 미리 보기",
        "description": "대기열을 거치지 않고 선택 영역을 가린 화면용 축소 미리 보기를 바로 생성합니다.",
        "requestBody": _multipart_body(
            {
                "image": {"type": "string", "format": "binary", "description": "원본 사진 파일"},
                "boxes": {"type": "string", "default": "[]", "description": "가릴 영역 좌표 목록(JSON 배열)"},
                "style": {"type": "string", "enum": ["blur", "solid"], "default": "blur", "description": "가림 방식"},
            },
            ["image"],
        ),
        "responses": {
            "200": _json_resp(
                "가림 미리 보기 이미지",
                {
                    "type": "object",
                    "properties": {
                        "preview": {"type": "string", "description": "가려진 축소 미리 보기 (Base64)"},
                        "preview_scale": {"type": "number"},
                        "style": {"type": "string", "enum": ["blur", "solid"]},
                    },
                    "required": ["preview", "preview_scale", "style"],
                },
            ),
            "400": _json_resp("잘못된 요청 값", _ERROR_SCHEMA),
            "503": _json_resp("사용 가능한 분석 엔진 없음", _ERROR_SCHEMA),
        },
    },
    ("/queue", "get"): {
        "tags": ["대기열 · 진행 상황"],
        "summary": "대기열 상태 및 내 순서 조회",
        "description": "현재 실행·대기 중인 건수와, 번호표(ticket)를 전달한 경우 내 앞 대기 건수 및 예상 남은 시간을 반환합니다.",
    },
    ("/queue/cancel", "post"): {
        "tags": ["대기열 · 진행 상황"],
        "summary": "대기 또는 실행 중인 요청 취소",
        "description": "번호표(ticket)에 해당하는 요청을 대기열에서 빼거나 배정된 엔진에 취소를 전달합니다.",
    },
    ("/progress", "get"): {
        "tags": ["대기열 · 진행 상황"],
        "summary": "단계별 진행 상황 실시간 스트림 (SSE)",
        "description": "엔진 배정 전에는 대기 순서와 예상 대기 시간을, 배정 후에는 담당 엔진의 단계별 진행 상황과 남은 시간을 SSE로 전달합니다.",
        "responses": {
            "200": {
                "description": "SSE 이벤트 스트림 (event: progress / gone)",
                "content": {"text/event-stream": {"schema": {"type": "string"}}},
            },
            "400": _json_resp("잘못된 번호표 형식", _ERROR_SCHEMA),
        },
    },
    ("/judge/default", "get"): {
        "tags": ["판단 모델"],
        "summary": "서버 기본 판단 모델 조회",
        "description": "서버에 설정된 기본 판단 공급자·모델 종류를 조회합니다. API 키나 내부 주소 값은 노출하지 않습니다.",
    },
    ("/llm/models", "post"): {
        "tags": ["판단 모델"],
        "summary": "판단 공급자의 사용 가능 모델 목록 조회",
        "description": "고른 외부 LLM 공급자에서 호출할 수 있는 모델 ID 목록을 조회합니다. 전달된 API 키는 해당 요청에서만 쓰고 저장하지 않습니다.",
        "requestBody": _multipart_body(
            {
                "judge": {
                    "type": "string",
                    "description": "공급자·API 키 설정 JSON 문자열 (예: {\"provider\":\"gemini\",\"api_key\":\"...\"})",
                },
            },
            ["judge"],
        ),
        "responses": {
            "200": _json_resp(
                "사용 가능한 모델 이름 목록",
                {
                    "type": "object",
                    "properties": {"models": {"type": "array", "items": {"type": "string"}}},
                    "required": ["models"],
                },
            ),
            "400": _json_resp("잘못된 공급자 설정 또는 API 키 오류", _ERROR_SCHEMA),
            "503": _json_resp("사용 가능한 엔진 없음", _ERROR_SCHEMA),
        },
    },
    ("/health", "get"): {
        "tags": ["상태 · 엔진 관리"],
        "summary": "게이트웨이 및 연결 엔진 헬스체크",
        "description": "게이트웨이 동작 여부와 정상 응답 중인 분석 엔진 수, 모델 준비 여부를 반환합니다.",
    },
    ("/admin/engines", "get"): {
        "tags": ["상태 · 엔진 관리"],
        "summary": "분석 엔진 목록 조회",
        "description": "게이트웨이에 등록된 분석 엔진 목록과 상태, 배정 순서를 조회합니다.",
        "parameters": [_ADMIN_HEADER_PARAM],
        "responses": {
            "200": _json_resp("분석 엔진 목록", _ENGINE_LIST_SCHEMA),
            "403": _json_resp("관리 기능 비활성화 또는 관리 키 불일치", _ERROR_SCHEMA),
        },
    },
    ("/admin/engines", "post"): {
        "tags": ["상태 · 엔진 관리"],
        "summary": "분석 엔진 추가",
        "description": "새 분석 엔진 서버 주소를 검증하고 상태 확인 후 배정 목록에 추가합니다.",
        "parameters": [_ADMIN_HEADER_PARAM],
        "requestBody": _json_body(
            {"url": {"type": "string", "description": "추가할 분석 엔진 서버 주소"}},
            ["url"],
            {"url": "http://127.0.0.1:8001"},
        ),
        "responses": {
            "200": _json_resp("추가된 엔진 정보와 전체 목록", _ENGINE_LIST_SCHEMA),
            "400": _json_resp("잘못된 엔진 주소", _ERROR_SCHEMA),
            "403": _json_resp("관리 키 불일치", _ERROR_SCHEMA),
        },
    },
    ("/admin/engines/order", "post"): {
        "tags": ["상태 · 엔진 관리"],
        "summary": "분석 엔진 배정 우선순위 변경",
        "description": "등록된 분석 엔진들의 요청 배정 우선순위를 주어진 주소 배열 순서로 바꿉니다.",
        "parameters": [_ADMIN_HEADER_PARAM],
        "requestBody": _json_body(
            {"urls": {"type": "array", "items": {"type": "string"}, "description": "새 순서대로 정렬한 전체 엔진 주소 목록"}},
            ["urls"],
            {"urls": ["http://127.0.0.1:8001", "http://127.0.0.1:8002"]},
        ),
        "responses": {
            "200": _json_resp("순서가 반영된 엔진 목록", _ENGINE_LIST_SCHEMA),
            "400": _json_resp("잘못된 주소 목록", _ERROR_SCHEMA),
            "403": _json_resp("관리 키 불일치", _ERROR_SCHEMA),
            "409": _json_resp("현재 등록된 엔진 집합과 불일치", _ERROR_SCHEMA),
        },
    },
    ("/admin/engines/remove", "post"): {
        "tags": ["상태 · 엔진 관리"],
        "summary": "분석 엔진 제외",
        "description": "지정한 엔진을 새 요청 배정 목록에서 뺍니다. 이미 처리 중인 요청은 끝까지 받습니다.",
        "parameters": [_ADMIN_HEADER_PARAM],
        "requestBody": _json_body(
            {"url": {"type": "string", "description": "제외할 분석 엔진 서버 주소"}},
            ["url"],
            {"url": "http://127.0.0.1:8001"},
        ),
        "responses": {
            "200": _json_resp("제외된 엔진 주소와 남은 목록", _ENGINE_LIST_SCHEMA),
            "400": _json_resp("잘못된 엔진 주소", _ERROR_SCHEMA),
            "403": _json_resp("관리 키 불일치", _ERROR_SCHEMA),
            "404": _json_resp("등록되지 않은 엔진 주소", _ERROR_SCHEMA),
        },
    },
}


def enrich_gateway_openapi(app: FastAPI) -> None:
    """raw Request 로 프록시하는 게이트웨이 라우트들에 요청·응답 OpenAPI 스키마를 채운다."""
    default_openapi = app.openapi

    def custom_openapi() -> dict:
        if app.openapi_schema:
            return app.openapi_schema
        schema = default_openapi()
        schema["info"]["description"] = (
            "사진 속 개인정보를 탐지하고 가려 주는 Privacy Lens 게이트웨이 API입니다. "
            "단일 대기열에서 여러 분석 엔진으로 요청을 나눠 보내며, 업로드한 사진과 OCR 원문은 저장하지 않습니다."
        )
        paths = schema.get("paths", {})
        for (path, method), extra in GATEWAY_OPENAPI_OPS.items():
            op = paths.get(path, {}).get(method)
            if not op:
                continue
            for key in ("tags", "summary", "description", "requestBody"):
                if key in extra:
                    op[key] = extra[key]
            if "parameters" in extra:
                existing = op.get("parameters", [])
                op["parameters"] = existing + extra["parameters"]
            if "responses" in extra:
                merged = dict(op.get("responses", {}))
                merged.update(extra["responses"])
                op["responses"] = merged
        app.openapi_schema = schema
        return schema

    app.openapi = custom_openapi
