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
from app.core.region_catalog import region_catalog
from app.features.consultations.locations import fallback_mentions
from app.features.consultations.schemas import RegionMentions
from app.features.consultations.dialogue import (
    ANYTHING, GOALS, GREETING, BUSINESS_GOALS, ROLE_TOPICS, REQUIREMENT_QUESTIONS,
    chosen_topic, introduction_only, requirement_answer,
)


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
    "employment_status": (("seeking", r"구직(?:자|중)?|취준생|취업준비중|백수|무직"), ("working", r"재직(?:자|중)?|직장인|근무중"),
                          ("student", r"(?:대|고등|중|초등)?학생|재학중")),
    "industry": (("food", r"음식점(?:업)?|식당|카페|요식업"), ("retail", r"소매업|판매업|상점"), ("other", r"기타(?:업종)?")),
}
PendingField = Literal["age_years", "employment_status", "industry"]


def wants_results(message: str) -> bool:
    compact = "".join(message.split())
    return bool(SKIP_ALL.search(compact) or ANYTHING.fullmatch(compact))


def field_reply(field: str, message: str):
    """Read the user's answer to a follow-up question, or None when it is not an answer."""
    text = "".join(message.split())
    if field == "age_years":
        match = re.fullmatch(r"(?:만)?(\d{1,3})(?:살|세)?(?:이에요|예요|입니다|이요|요)?[.!?]*", text)
        return int(match[1]) if match and int(match[1]) <= 120 else None
    for value, expression in FIELD_ANSWERS[field]:
        if re.fullmatch(rf"(?:{expression})(?:이에요|예요|입니다|이야|이요|요)?[.!?]*", text):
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
    pending_requirement: str | None = None
    requirements_asked: list[str] = Field(default_factory=list)
    broad_search: bool = False
    region_query: str | None = None
    region_candidates: list[str] = Field(default_factory=list)
    search_queries: dict[str, str | None] = Field(default_factory=dict)
    reuse_search_plan: bool = False
    # 이번 답에서 새로 알게 된 사실과, 도움 분야를 묻는 말의 첫머리. 다음 메시지에서 지운다.
    noted: list[str] = Field(default_factory=list)
    opening: Literal["greeting", "unclear"] | None = None


class TurnState(TypedDict, total=False):
    user_id: UUID
    payload: ChatTurnRequest
    context: TurnContext
    response: ChatTurnResponse


STATUS_LABELS = {"seeking": "구직 중", "working": "재직 중", "student": "학생"}


def note_other_facts(context: TurnContext, message: str, skip: str | None = None) -> bool:
    """묻지 않은 조건을 답해도 잃어버리지 않는다. 짧은 답만 읽고, 새로 안 것이 있으면 True."""
    text = "".join(message.split())
    found = False
    for field in ("age_years", "employment_status"):
        value = field_reply(field, message) if field != skip else None
        # 단위 없는 숫자는 나이를 물었을 때만 나이로 읽는다.
        if value is None or (field == "age_years" and not re.search(r"살|세", text)):
            continue
        set_condition(context, "personal", field, value)
        context.noted.append(f"만 {value}세" if field == "age_years" else STATUS_LABELS[value])
        found = True
    for field in ("income_code", "household_type", "housing_status"):
        value = requirement_answer(field, message) if field != skip else None
        if value is not None:
            set_condition(context, "personal", field, value)
            context.noted.append(next(
                choice.label for choice in REQUIREMENT_QUESTIONS[field][1]
                if requirement_answer(field, choice.message) == value
            ))
            found = True
    return found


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
    def __init__(self, repository: ConsultationRepository, service: ConsultationService, extract: DraftExtractor,
                 extract_region: Callable[[str, str], RegionMentions] | None = None):
        self.repository = repository
        self.service = service
        self.extract = extract
        self.extract_region = extract_region or fallback_mentions
        self.regions = region_catalog()
        graph = StateGraph(TurnState)
        graph.add_node("intake", self._intake)
        graph.add_node("region_reply", self._region_reply)
        graph.add_node("field_reply", self._field_reply)
        graph.add_node("ask", self._ask)
        graph.add_node("clarify", self._clarify)
        graph.add_node("search", self._search)
        graph.add_node("follow_up", self._follow_up)
        graph.add_node("result_count", self._result_count)
        graph.add_node("requirement_reply", self._requirement_reply)
        graph.add_conditional_edges(
            START, self._route, ["intake", "region_reply", "field_reply", "follow_up", "result_count", "requirement_reply"],
        )
        for node in ("intake", "region_reply", "field_reply"):
            graph.add_edge(node, "ask")
        graph.add_conditional_edges("ask", self._after_conditions, ["clarify", "search"])
        graph.add_conditional_edges("requirement_reply", lambda state: "clarify" if state["context"].pending_requirement else "search",
                                    ["clarify", "search"])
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
                context.noted, context.opening = [], None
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
        if context.needs_topic:
            return "intake"
        if context.pending_requirement:
            return "intake" if NEW_REQUEST.search(text) and not wants_results(text) else "requirement_reply"
        if context.pending_field:
            message = state["payload"].message
            if NEW_REQUEST.search(text) and not wants_results(text):
                return "intake"
            if wants_results(text) or field_reply(context.pending_field, message) is not None \
                    or not NEW_REQUEST.search(text):
                return "field_reply"
        if context.pending_region:
            if wants_results(text):
                return "region_reply"
            if NEW_REQUEST.search(text) and not region_reply(state["payload"].message) and not SKIP_REGION.search(text):
                return "intake"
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
        previous = state["context"]
        compact = "".join(message.split())
        if GREETING.fullmatch(compact) or UNSPECIFIED.fullmatch(compact):
            opening = "greeting" if GREETING.match(compact) else "unclear"
            return {"context": TurnContext(conditions=saved, needs_topic=True, opening=opening)}
        if ANYTHING.fullmatch(compact) and (previous.needs_topic or previous.sources is not None):
            return {"context": TurnContext(
                conditions=saved, scope=previous.scope, topic=previous.topic,
                broad_search=previous.topic is None, skip_questions=True,
            )}
        if state["context"].needs_topic:
            message = re.sub(r"(?:이요|요)[.!?]*$", "", message)
        draft = self.extract(message, saved)
        scope = draft.scope
        if scope == "both" and not MIXED_REQUEST.search(message):
            scope = "business"
        context = TurnContext(conditions=draft.suggested_conditions, topic=draft.search_topic, scope=scope)
        if state["context"].needs_topic and state["context"].pending_region:
            context.pending_region = state["context"].pending_region
            context.region_query = state["context"].region_query
            context.region_candidates = state["context"].region_candidates
        mentions = draft.location_mentions
        if not mentions.residence and not mentions.business:
            mentions = fallback_mentions(message)
        for field, query in (("residence", mentions.residence), ("location", mentions.business)):
            if query and "".join(query.split()) in "".join(message.split()):
                self._resolve_region(context, query, field)
        if not context.pending_region:
            field = "location" if scope == "business" else "residence"
            value = getattr(context.conditions.business if field == "location" else context.conditions.personal, field, None)
            if value and value != "unknown":
                self._resolve_region(context, value, field)
        context.broad_search = "전체적으로" in message
        if state["context"].needs_topic and context.broad_search:
            context.scope = state["context"].scope
        topic = chosen_topic(message)
        if topic:
            context.topic = topic
        if context.topic in ("우리", "동네", "우리동네", "주변", "근처", "전국", *ROLE_TOPICS):
            context.topic = None
        topic_reply = state["context"].needs_topic and re.fullmatch(
            r"(?:구직|취업|장학|주거|창업|생활비|의료)", message.strip()
        )
        if introduction_only(message) and not topic_reply:
            context.needs_topic = True
            context.topic = None
            if context.conditions.model_dump(exclude_none=True) == saved.model_dump(exclude_none=True) \
                    and not context.pending_region:
                context.opening = "unclear"
            return {"context": context}
        if context.broad_search:
            context.topic = None
        if not context.broad_search and context.topic is None and scope == "personal" and context.conditions.personal:
            status = context.conditions.personal.employment_status
            context.topic = "구직" if status == "seeking" else None
        if context.pending_region:
            return {"context": context}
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

    def _resolve_region(self, context: TurnContext, query: str, field: str) -> None:
        candidates = self.regions.candidates(query)
        context.pending_region = field
        context.region_query = query
        context.region_candidates = candidates
        explicit_area = query.endswith(("시", "군", "구", "읍", "면", "동")) or any(
            query.startswith(name) for name in MUNICIPALITY_NAMES
        )
        if len(candidates) == 1 and explicit_area:
            set_region(context, self.regions.confirmed_value(query, candidates[0]))
            context.pending_region = None
            context.region_candidates = []
            context.region_query = None
        else:
            set_region(context, None)

    def _within_known_province(self, context: TurnContext, place: str, group: str, field: str) -> str:
        """시·도만 알던 사람이 시·군·구를 이어 말하면 합친다. (경기 → 수원시 = 경기 수원시)"""
        known = condition_value(context, group, field)
        combined = f"{known} {place}"
        return combined if known in MUNICIPALITY_NAMES and self.regions.candidates(combined) else place

    def _region_reply(self, state: TurnState) -> dict:
        context = state["context"].model_copy(deep=True)
        message = state["payload"].message
        if wants_results(message):
            context.skip_questions = True
        if SKIP_REGION.search("".join(message.split())) or context.skip_questions:
            set_region(context, None)
            context.pending_region = None
        elif not note_other_facts(context, message):
            if message in context.region_candidates:
                value = message
            else:
                mentions = self.extract_region(message, context.pending_region)
                value = mentions.business if context.pending_region == "location" else mentions.residence
            if value and "".join(value.split()) not in "".join(message.split()):
                value = None
            if value:
                if context.region_query and value in MUNICIPALITY_NAMES:
                    combined = f"{value} {context.region_query}"
                    reverse = f"{value} {context.region_query}" if context.region_query not in MUNICIPALITY_NAMES else f"{context.region_query} {value}"
                    value = combined if self.regions.candidates(combined) else reverse
                self._resolve_region(context, value, context.pending_region)
        return {"context": context}

    def _field_reply(self, state: TurnState) -> dict:
        context = state["context"].model_copy(deep=True)
        message = state["payload"].message
        field = context.pending_field
        context.pending_field = None
        if wants_results(message):
            context.skip_questions = True
            return {"context": context}
        value = field_reply(field, message)
        if value is not None:
            set_condition(context, "business" if field == "industry" else "personal", field, value)
        elif place := region_reply(message):
            group, name = ("business", "location") if context.scope == "business" else ("personal", "residence")
            self._resolve_region(context, self._within_known_province(context, place, group, name), name)
            if not context.pending_region:
                context.noted.append(condition_value(context, group, name))
                context.pending_field = field
        elif note_other_facts(context, message, skip=field):
            context.pending_field = field
        return {"context": context}

    @staticmethod
    def _ask(state: TurnState) -> dict:
        """Pick the next missing core condition to ask about, one question per turn."""
        context = state["context"].model_copy(deep=True)
        if context.needs_topic or context.pending_field:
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
            message = {
                "greeting": "안녕하세요! 정부24와 기업마당 공고에서 받을 수 있는 지원을 찾아 드려요. 어떤 도움이 필요하세요?",
                "unclear": "저는 정부 지원금과 혜택을 찾아 드리는 상담이에요. 어떤 도움이 필요하세요?",
            }.get(context.opening, "말씀해 주신 상황을 기억했어요. 어떤 도움이 가장 필요하세요?")
            choices = BUSINESS_GOALS if context.scope == "business" else GOALS
        elif context.pending_requirement:
            message, options = REQUIREMENT_QUESTIONS[context.pending_requirement]
            choices = [*options, ChatChoice(label="잘 모르겠어요", message="잘 모르겠어요"), SHOW_NOW]
        elif context.pending_field:
            message, options = FIELD_QUESTIONS[context.pending_field]
            choices = [*options, SHOW_NOW]
        else:
            message = region_question(context)
            if context.region_query:
                if context.region_candidates:
                    message = (
                        f"‘{context.region_query}’에 해당하는 지역이 여러 곳이에요. 어느 시·도의 지역인지 확인해 주세요."
                        if len(context.region_candidates) > 1 else
                        f"‘{context.region_query}’는 아래 지역을 말씀하시나요? 맞는 지역을 선택하거나 시·군·구를 알려주세요."
                    )
                    choices = [ChatChoice(label=place, message=place) for place in context.region_candidates[:6]]
                else:
                    message = f"‘{context.region_query}’의 지역을 데이터에서 확인하지 못했어요. 시·도와 시·군·구를 함께 알려주세요."
                    choices = []
                choices = [*choices, SHOW_NOW]
            elif region_value(context) not in SHARED_LOCALITY_NAMES:
                choices = [*REGION_CHOICES, SHOW_NOW]
            else:
                choices = [SHOW_NOW]
        if context.noted:
            message = f"기억했어요: {', '.join(context.noted)}. {message}"
        return {"response": ChatTurnResponse(
            turn_id=uuid4(), kind="clarification", message=message, choices=choices,
        )}

    def _search(self, state: TurnState) -> dict:
        context = state["context"]
        if not context.broad_search and context.topic is None and context.scope == "personal" and context.conditions.personal:
            if context.conditions.personal.employment_status == "seeking":
                context.topic = "구직"
        result = self.service.submit(state["user_id"], ConsultationRequest(
            question=state["payload"].message, confirmed_conditions=context.conditions,
            search_topic=context.topic, scope=context.scope,
        ), reuse_queries=context.search_queries if context.reuse_search_plan else None,
            answer_needed=lambda candidates: self._next_requirement(context, candidates) is None)
        result.candidates = result.candidates[:6]
        context = context.model_copy(update={"candidates": result.candidates, "sources": result.sources,
                                             "search_queries": result.search_queries, "reuse_search_plan": False})
        field = self._next_requirement(context, result.candidates)
        if field:
            context.pending_requirement = field
            context.requirements_asked = [*context.requirements_asked, field]
            return {"context": context, **self._clarify({**state, "context": context})}
        total = sum(source.candidate_count for source in result.sources)
        recommended = sum(source.recommended_count for source in result.sources)
        review = max(0, total - recommended)
        count_message = f"기본 조건이 맞는 추천 {recommended}건 · 추가 확인이 필요한 후보 {review}건이에요. 이 중 {len(result.candidates)}건을 먼저 보여드려요."
        if any(source.search_status == "unavailable" for source in result.sources):
            count_message = "조회 가능한 출처 기준으로 " + count_message
        return {"context": context, "response": ChatTurnResponse(
            turn_id=uuid4(), kind="results", message=count_message + "\n" + result.answer, result=result,
            total_count=total, result_scope=context.scope, search_topic=context.topic,
            recommended_count=recommended, review_count=review,
        )}

    @staticmethod
    def _next_requirement(context: TurnContext, candidates: list[Candidate]) -> str | None:
        if context.skip_questions or len(context.requirements_asked) >= 2:
            return None
        return next((
            check.field for item in candidates for check in item.checks
            if check.status == "needs_review" and check.field in REQUIREMENT_QUESTIONS
            and check.reason != "공고 원문의 세부 조건을 확인해 주세요."
            and check.field not in context.requirements_asked
            and condition_value(context, "personal", check.field) in (None, "", "unknown")
        ), None)

    def _requirement_reply(self, state: TurnState) -> dict:
        context = state["context"].model_copy(deep=True)
        message = state["payload"].message
        field = context.pending_requirement
        if wants_results(message):
            context.skip_questions = True
        elif not re.search(r"모르|몰라", message):
            value = requirement_answer(field, message)
            if value is None:
                # 다른 조건을 답했으면 기억하고, 묻던 것은 한 번 더 묻는다.
                if not note_other_facts(context, message, skip=field) and (place := region_reply(message)):
                    known = condition_value(context, "personal", "residence")
                    self._resolve_region(
                        context, self._within_known_province(context, place, "personal", "residence"), "residence",
                    )
                    if context.pending_region:  # 여러 곳에 있는 지명이면 알던 지역을 그대로 둔다.
                        set_region(context, known)
                        context.pending_region, context.region_query, context.region_candidates = None, None, []
                    else:
                        context.noted.append(condition_value(context, "personal", "residence"))
                return {"context": context}
            set_condition(context, "personal", field, value)
        context.pending_requirement = None
        context.reuse_search_plan = True
        return {"context": context}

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
