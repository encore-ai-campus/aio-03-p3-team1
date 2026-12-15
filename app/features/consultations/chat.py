import re
from collections.abc import Callable
from typing import Literal, TypedDict
from uuid import UUID, uuid4

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.core.database import DatabaseUnavailable
from app.core.errors import ApiError
from app.core.regions import MUNICIPALITY_NAMES, SHARED_LOCALITY_NAMES, spaced_location
from app.features.consultations.conditions import REGION
from app.features.consultations.follow_up import (
    Detail, answer_reference, asks_result_count, detail_requested, is_follow_up, search_count_answer,
)
from app.features.consultations.repository import ConsultationRepository
from app.features.consultations.schemas import (
    BusinessConditions, Candidate, ChatChoice, ChatTurnRequest, ChatTurnResponse, ConditionDraft, ConfirmedConditions,
    ConsultationRequest, ConsultationScope, PersonalConditions, SourceResult,
)
from app.features.consultations.service import ConsultationService


LOCAL_REQUEST = re.compile(r"(?:우리|내|사는|거주|사업장)\s*(?:동네|지역|주변|근처)|지역\s*맞춤|내\s*주변")
UNSPECIFIED = re.compile(r"(?:안녕(?:하세요)?|저기요|질문(?:이)?있어요|궁금한게있어요|도와줘|도와주세요)[.!?~]*")
SKIP_REGION = re.compile(r"전국|모르겠|몰라|모름|건너뛰|상관없|아무데나")
PLACE_ENDING = re.compile(
    r"(?:(?:에서|으로|로|기준으로)\s*(?:찾아줘|찾아주세요|검색해줘)|(?:에\s*)?살(?:아요|고\s*있어요)"
    r"|이에요|예요|입니다|이요|요)[.!?\s]*$"
)
PERSONAL_TOPIC = r"(?:개인(?!\s*사업자)|가구|구직|주거|장학|육아)"
BUSINESS_TOPIC = r"(?:사업|창업|가게|소상공인|키오스크)"
MIXED_REQUEST = re.compile(rf"{PERSONAL_TOPIC}.{{0,30}}{BUSINESS_TOPIC}|{BUSINESS_TOPIC}.{{0,30}}{PERSONAL_TOPIC}")
DraftExtractor = Callable[[str, ConfirmedConditions | None], ConditionDraft]

# Conditions that change the results the most. Missing ones are asked one at a time, at most
# MAX_QUESTIONS per request; sensitive ones such as income are never asked and stay "확인 필요".
CORE_FIELDS: dict[ConsultationScope, tuple[tuple[str, str], ...]] = {
    "personal": (("personal", "residence"), ("personal", "age_years"), ("personal", "employment_status")),
    "business": (("business", "location"), ("business", "industry")),
    "both": (("business", "location"), ("business", "industry")),
}
MAX_QUESTIONS = 2
SKIP_ALL = re.compile(r"그냥|바로(?:보여|검색|찾아)|건너뛰|넘어가|상관없|됐어|괜찮아")
NEW_REQUEST = re.compile(r"찾아|추천|검색|알려줘|있어\?|있나요|있을까")
SHOW_NOW = ChatChoice(label="그냥 보여줘", message="그냥 보여줘")
REGION_CHOICES = [
    ChatChoice(label=name, message=name)
    for name in ("서울", "경기", "인천", "부산", "대구", "대전", "광주")
]
FIELD_QUESTIONS: dict[str, tuple[str, list[ChatChoice]]] = {
    "age_years": ("만 나이가 어떻게 되세요? 숫자로 알려주세요.", []),
    "employment_status": ("지금 어떤 상황이세요?", [
        ChatChoice(label="구직 중", message="구직 중이에요"),
        ChatChoice(label="재직 중", message="재직 중이에요"),
        ChatChoice(label="학생", message="학생이에요"),
    ]),
    "industry": ("어떤 업종의 사업장인가요?", [
        ChatChoice(label="음식점업", message="음식점업이에요"),
        ChatChoice(label="소매업", message="소매업이에요"),
        ChatChoice(label="기타 업종", message="기타 업종이에요"),
    ]),
}
FIELD_ANSWERS = {
    "employment_status": (("seeking", r"구직|취준|취업\s*준비|백수|무직"), ("working", r"재직|직장|회사|근무"),
                          ("student", r"학생|재학")),
    "industry": (("food", r"음식|식당|카페|요식"), ("retail", r"소매|판매|가게|상점"), ("other", r"기타|그\s*외|다른")),
}
PendingField = Literal["age_years", "employment_status", "industry"]


def field_reply(field: str, message: str):
    """Read the user's answer to a follow-up question, or None when it is not an answer."""
    text = "".join(message.split())
    if field == "age_years":
        match = re.fullmatch(r"(?:만)?(\d{1,3})(?:살|세)?(?:이에요|예요|입니다|이요|요)?[.!?]*", text)
        return int(match[1]) if match and int(match[1]) <= 120 else None
    for value, expression in FIELD_ANSWERS[field]:
        if re.search(expression, text):
            return value
    return None


def condition_value(context: "TurnContext", group: str, field: str):
    return getattr(getattr(context.conditions, group), field, None)


def set_condition(context: "TurnContext", group: str, field: str, value) -> None:
    current = getattr(context.conditions, group) or (PersonalConditions() if group == "personal" else BusinessConditions())
    setattr(context.conditions, group, current.model_copy(update={field: value}))


class TurnContext(BaseModel):
    conditions: ConfirmedConditions = Field(default_factory=ConfirmedConditions)
    topic: str | None = None
    scope: ConsultationScope = "personal"
    pending_region: Literal["residence", "location"] | None = None
    pending_field: PendingField | None = None
    asked: list[str] = Field(default_factory=list)
    skip_questions: bool = False
    needs_topic: bool = False
    candidates: list[Candidate] = Field(default_factory=list)
    sources: list[SourceResult] | None = None
    selected: int | None = None
    pending_detail: Detail | None = None
    last_detail: Detail | None = None


class TurnState(TypedDict, total=False):
    user_id: UUID
    payload: ChatTurnRequest
    context: TurnContext
    response: ChatTurnResponse


def region_question(context: TurnContext) -> str:
    value = region_value(context)
    if value in SHARED_LOCALITY_NAMES:
        return f"{value}는 여러 지역에 있어요. 시·도를 포함해서 알려주시겠어요?"
    if context.pending_region == "location":
        return "사업장이 어느 지역에 있나요? 시·도를 고르거나 시·군·구를 적어 주세요."
    return "어느 지역에 사세요? 시·도를 고르거나 시·군·구를 적어 주세요."


def region_value(context: TurnContext) -> str | None:
    if context.pending_region == "location":
        return getattr(context.conditions.business, "location", None)
    return getattr(context.conditions.personal, "residence", None)


def set_region(context: TurnContext, value: str | None) -> None:
    if context.pending_region == "location":
        business = context.conditions.business or BusinessConditions()
        context.conditions.business = business.model_copy(update={"location": value})
    else:
        personal = context.conditions.personal or PersonalConditions()
        context.conditions.personal = personal.model_copy(update={"residence": value})


def region_reply(message: str) -> str | None:
    reply = PLACE_ENDING.sub("", message).strip(" .!?")
    reply = re.sub(r"^(?:저는|나는|거주지는|사업장은)\s*", "", reply)
    return spaced_location(reply) if REGION.fullmatch(reply) else None


class ConsultationChat:
    def __init__(self, repository: ConsultationRepository, service: ConsultationService, extract: DraftExtractor):
        self.repository = repository
        self.service = service
        self.extract = extract
        graph = StateGraph(TurnState)
        graph.add_node("intake", self._intake)
        graph.add_node("region_reply", self._region_reply)
        graph.add_node("field_reply", self._field_reply)
        graph.add_node("ask", self._ask)
        graph.add_node("clarify", self._clarify)
        graph.add_node("search", self._search)
        graph.add_node("follow_up", self._follow_up)
        graph.add_node("result_count", self._result_count)
        graph.add_conditional_edges(
            START, self._route, ["intake", "region_reply", "field_reply", "follow_up", "result_count"],
        )
        for node in ("intake", "region_reply", "field_reply"):
            graph.add_edge(node, "ask")
        graph.add_conditional_edges("ask", self._after_conditions, ["clarify", "search"])
        for node in ("clarify", "search", "follow_up", "result_count"):
            graph.add_edge(node, END)
        self.graph = graph.compile()

    def send(self, user_id: UUID, payload: ChatTurnRequest) -> ChatTurnResponse:
        try:
            context = TurnContext()
            if payload.previous_turn_id:
                saved = self.repository.turn_context(payload.previous_turn_id, user_id)
                if saved is None:
                    raise ApiError(404, "TURN_NOT_FOUND", "이전 상담 메시지를 찾을 수 없습니다.")
                context = TurnContext.model_validate(saved)
            if payload.confirmed_conditions:
                fields = context.conditions.model_dump(exclude_none=True)
                for group, values in payload.confirmed_conditions.model_dump(exclude_none=True).items():
                    fields.setdefault(group, {}).update(values)
                context.conditions = ConfirmedConditions.model_validate(fields)
            state = self.graph.invoke({"user_id": user_id, "payload": payload, "context": context})
            response = state["response"]
            next_context = state["context"]
            before = context.conditions.model_dump(exclude_none=True)
            updates = {}
            for group, fields in next_context.conditions.model_dump(exclude_none=True).items():
                changed = {
                    key: value for key, value in fields.items()
                    if value not in ("", "unknown") and value != before.get(group, {}).get(key)
                }
                if changed:
                    updates[group] = changed
            if updates:
                response.condition_updates = ConfirmedConditions.model_validate(updates)
            self.repository.save_turn(response.turn_id, user_id, next_context.model_dump(mode="json"))
            return response
        except DatabaseUnavailable:
            raise ApiError(503, "CHAT_UNAVAILABLE", "지금은 상담 대화를 저장하거나 불러올 수 없어요.") from None

    @staticmethod
    def _route(state: TurnState) -> str:
        context = state["context"]
        text = "".join(state["payload"].message.split())
        if context.pending_field:
            message = state["payload"].message
            if SKIP_ALL.search(text) or field_reply(context.pending_field, message) is not None \
                    or not NEW_REQUEST.search(text):
                return "field_reply"
        if context.pending_region:
            if region_reply(state["payload"].message) or not re.search(r"찾아|추천|검색", text) or SKIP_REGION.search(text):
                return "region_reply"
        if state["payload"].previous_turn_id:
            if not context.needs_topic and asks_result_count(text):
                return "result_count"
            if is_follow_up(text, context.candidates, context.pending_detail, context.topic):
                return "follow_up"
        return "intake"

    def _intake(self, state: TurnState) -> dict:
        message = state["payload"].message
        saved = state["context"].conditions
        if UNSPECIFIED.fullmatch("".join(message.split())):
            return {"context": TurnContext(conditions=saved, needs_topic=True)}
        if state["context"].needs_topic:
            message = re.sub(r"(?:이요|요)[.!?]*$", "", message)
        draft = self.extract(message, saved)
        scope = draft.scope
        if scope == "both" and not MIXED_REQUEST.search(message):
            scope = "business"
        context = TurnContext(conditions=draft.suggested_conditions, topic=draft.search_topic, scope=scope)
        if context.topic in ("우리", "동네", "우리동네", "주변", "근처", "전국"):
            context.topic = None
        context.pending_region = "location" if scope == "business" else "residence"
        place = region_value(context)
        if "전국" in message:
            context.asked.append(f"{'business.location' if scope == 'business' else 'personal.residence'}")
            set_region(context, None)
            if scope == "both" and context.conditions.business:
                context.conditions.business.location = None
            context.pending_region = None
        elif place not in SHARED_LOCALITY_NAMES and not (
            LOCAL_REQUEST.search(message) and place in (None, "", "unknown")
        ):
            context.pending_region = None
        return {"context": context}

    @staticmethod
    def _region_reply(state: TurnState) -> dict:
        context = state["context"].model_copy(deep=True)
        message = state["payload"].message
        if SKIP_ALL.search("".join(message.split())):
            context.skip_questions = True
        if SKIP_REGION.search("".join(message.split())) or context.skip_questions:
            set_region(context, None)
            context.pending_region = None
        else:
            value = region_reply(message)
            if value:
                previous = region_value(context)
                if previous in SHARED_LOCALITY_NAMES and value in MUNICIPALITY_NAMES:
                    value = f"{value} {previous}"
                set_region(context, value)
                if value not in SHARED_LOCALITY_NAMES:
                    context.pending_region = None
        return {"context": context}

    @staticmethod
    def _field_reply(state: TurnState) -> dict:
        context = state["context"].model_copy(deep=True)
        message = state["payload"].message
        field = context.pending_field
        context.pending_field = None
        if SKIP_ALL.search("".join(message.split())):
            context.skip_questions = True
            return {"context": context}
        value = field_reply(field, message)
        if value is not None:
            set_condition(context, "business" if field == "industry" else "personal", field, value)
        return {"context": context}

    @staticmethod
    def _ask(state: TurnState) -> dict:
        """Pick the next missing core condition to ask about, one question per turn."""
        context = state["context"].model_copy(deep=True)
        if context.needs_topic:
            return {"context": context}
        if context.pending_region:
            key = "business.location" if context.pending_region == "location" else "personal.residence"
            if key not in context.asked:
                context.asked.append(key)
            return {"context": context}
        if context.skip_questions or len(context.asked) >= MAX_QUESTIONS:
            return {"context": context}
        for group, field in CORE_FIELDS[context.scope]:
            key = f"{group}.{field}"
            if key in context.asked or condition_value(context, group, field) not in (None, "", "unknown"):
                continue
            context.asked.append(key)
            if field in ("residence", "location"):
                context.pending_region = field
            else:
                context.pending_field = field
            break
        return {"context": context}

    @staticmethod
    def _after_conditions(state: TurnState) -> str:
        context = state["context"]
        return "clarify" if context.needs_topic or context.pending_region or context.pending_field else "search"

    @staticmethod
    def _clarify(state: TurnState) -> dict:
        context = state["context"]
        choices: list[ChatChoice] = []
        if context.needs_topic:
            message = "어떤 지원을 찾고 계세요? 구직, 주거, 창업처럼 궁금한 분야를 알려주세요."
        elif context.pending_field:
            message, options = FIELD_QUESTIONS[context.pending_field]
            choices = [*options, SHOW_NOW]
        else:
            message = region_question(context)
            if region_value(context) not in SHARED_LOCALITY_NAMES:
                choices = [*REGION_CHOICES, SHOW_NOW]
            else:
                choices = [SHOW_NOW]
        return {"response": ChatTurnResponse(
            turn_id=uuid4(), kind="clarification", message=message, choices=choices,
        )}

    def _search(self, state: TurnState) -> dict:
        context = state["context"]
        result = self.service.submit(state["user_id"], ConsultationRequest(
            question=state["payload"].message, confirmed_conditions=context.conditions,
            search_topic=context.topic, scope=context.scope,
        ))
        result.candidates = result.candidates[:6]
        total = sum(source.candidate_count for source in result.sources)
        count_message = f"검색 조건에 맞는 공고 총 {total}건 중 {len(result.candidates)}건을 먼저 보여드려요."
        if any(source.search_status == "unavailable" for source in result.sources):
            count_message = "조회 가능한 출처 기준으로 " + count_message
        return {"context": context.model_copy(update={"candidates": result.candidates, "sources": result.sources}), "response": ChatTurnResponse(
            turn_id=uuid4(), kind="results", message=count_message + "\n" + result.answer, result=result,
            total_count=total, result_scope=context.scope, search_topic=context.topic,
        )}

    @staticmethod
    def _result_count(state: TurnState) -> dict:
        context = state["context"]
        message = search_count_answer(context.sources, len(context.candidates))
        return {"response": ChatTurnResponse(turn_id=uuid4(), kind="follow_up", message=message)}

    @staticmethod
    def _follow_up(state: TurnState) -> dict:
        context = state["context"]
        text = "".join(state["payload"].message.split())
        answer, selected, pending = answer_reference(
            text, context.candidates, context.selected, context.pending_detail, context.last_detail,
        )
        return {
            "context": context.model_copy(update={
                "selected": selected, "pending_detail": pending,
                "last_detail": detail_requested(text) or context.pending_detail or context.last_detail,
            }),
            "response": ChatTurnResponse(turn_id=uuid4(), kind="clarification" if pending else "follow_up", message=answer),
        }
