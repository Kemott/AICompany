import json
import re

from django.contrib.auth import authenticate, login, logout
from django.db import IntegrityError, transaction
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from bielik.exceptions import BielikError

from .models import (
    AIAgent,
    ChatConversation,
    ChatMessage,
    SharedInfoChange,
    SharedInformation,
)
from .services import (
    build_model_messages,
    get_runtime_model,
    propose_shared_information_changes,
)


def _read_json_body(request: HttpRequest) -> dict | None:
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _get_string(
    payload: dict,
    field: str,
    max_length: int,
    required: bool = False,
    strip_whitespace: bool = True,
) -> tuple[str | None, str | None]:
    value = payload.get(field, '')
    if not isinstance(value, str):
        return None, f'Pole „{field}” musi być tekstem.'

    if strip_whitespace:
        value = value.strip()
    if required and not value:
        return None, f'Pole „{field}” jest wymagane.'
    if len(value) > max_length:
        return None, f'Pole „{field}” może mieć maksymalnie {max_length} znaków.'
    return value, None


def _serialize_agent(agent: AIAgent) -> dict:
    return {
        'id': agent.id,
        'name': agent.name,
        'role': agent.role,
        'description': agent.description,
        'instructions': agent.instructions,
        'model_path': agent.model_path,
        'gpu': agent.gpu,
        'context_size': agent.context_size,
        'is_active': agent.is_active,
        'created_at': agent.created_at.isoformat(),
    }


def _serialize_shared_information(item: SharedInformation) -> dict:
    return {
        'id': item.id,
        'key': item.key,
        'shortcode': f'{{{{shared:{item.key}}}}}',
        'content': item.content,
        'created_at': item.created_at.isoformat(),
        'updated_at': item.updated_at.isoformat(),
    }


def _serialize_shared_change(change: SharedInfoChange) -> dict:
    return {
        'id': change.id,
        'key': change.key,
        'agent_id': change.agent_id,
        'agent_name': change.agent.name,
        'proposed_content': change.proposed_content,
        'base_exists': change.base_exists,
        'base_content': change.base_content,
        'status': change.status,
        'created_at': change.created_at.isoformat(),
    }


def _serialize_conversation(conversation: ChatConversation) -> dict:
    last_message = conversation.messages.last()
    return {
        'id': conversation.id,
        'agent_id': conversation.agent_id,
        'agent_name': conversation.agent.name,
        'title': conversation.title,
        'created_at': conversation.created_at.isoformat(),
        'last_activity': conversation.last_activity.isoformat(),
        'last_message_preview': last_message.content[:160] if last_message else '',
    }


def _serialize_message(message: ChatMessage) -> dict:
    return {
        'id': message.id,
        'role': message.role,
        'content': message.content,
        'created_at': message.created_at.isoformat(),
    }


@ensure_csrf_cookie
@require_GET
def api_auth_session(request: HttpRequest) -> JsonResponse:
    user = request.user
    is_authenticated = user.is_authenticated
    return JsonResponse(
        {
            'authenticated': is_authenticated,
            'username': user.get_username() if is_authenticated else None,
        }
    )


@require_POST
def api_auth_login(request: HttpRequest) -> JsonResponse:
    payload = _read_json_body(request)
    if payload is None:
        return JsonResponse({'detail': 'Nieprawidłowy format JSON.'}, status=400)

    username, username_error = _get_string(payload, 'username', 150, required=True)
    password, password_error = _get_string(
        payload,
        'password',
        1024,
        required=True,
        strip_whitespace=False,
    )
    if username_error or password_error or username is None or password is None:
        return JsonResponse(
            {'detail': username_error or password_error},
            status=400,
        )

    user = authenticate(request, username=username, password=password)
    if user is None:
        return JsonResponse(
            {'detail': 'Nieprawidłowa nazwa użytkownika lub hasło.'},
            status=401,
        )

    login(request, user)
    return JsonResponse(
        {'authenticated': True, 'username': user.get_username()}
    )


@require_POST
def api_auth_logout(request: HttpRequest) -> JsonResponse:
    logout(request)
    return JsonResponse({'authenticated': False, 'username': None})


@require_http_methods(['GET', 'POST'])
def api_agents(request: HttpRequest) -> JsonResponse:
    if not request.user.is_authenticated:
        return JsonResponse({'detail': 'Zaloguj się, aby zarządzać agentami.'}, status=401)

    if request.method == 'GET':
        agents = request.user.ai_agents.all()
        return JsonResponse({'agents': [_serialize_agent(agent) for agent in agents]})

    payload = _read_json_body(request)
    if payload is None:
        return JsonResponse({'detail': 'Nieprawidłowy format JSON.'}, status=400)

    fields = {
        'name': (100, True),
        'role': (120, True),
        'description': (2000, False),
        'instructions': (20000, True),
        'model_path': (1024, False),
    }
    values: dict[str, str] = {}
    for field, (max_length, required) in fields.items():
        value, error = _get_string(payload, field, max_length, required)
        if error or value is None:
            return JsonResponse({'detail': error}, status=400)
        values[field] = value

    gpu = payload.get('gpu', 'auto')
    if (
        not isinstance(gpu, str)
        or gpu not in {choice[0] for choice in AIAgent.GPU_CHOICES}
    ):
        return JsonResponse({'detail': 'Nieprawidłowa wartość ustawienia GPU.'}, status=400)

    context_size = payload.get('context_size', 8192)
    if (
        isinstance(context_size, bool)
        or not isinstance(context_size, int)
        or not 512 <= context_size <= 131072
    ):
        return JsonResponse(
            {'detail': 'Rozmiar kontekstu musi wynosić od 512 do 131072.'},
            status=400,
        )

    agent = AIAgent.objects.create(
        owner=request.user,
        provider='bielik',
        gpu=gpu,
        context_size=context_size,
        **values,
    )
    return JsonResponse(_serialize_agent(agent), status=201)


@require_http_methods(['GET', 'POST'])
def api_shared_information(request: HttpRequest) -> JsonResponse:
    if not request.user.is_authenticated:
        return JsonResponse({'detail': 'Zaloguj się, aby zarządzać wspólnymi informacjami.'}, status=401)

    if request.method == 'GET':
        items = request.user.shared_information.all()
        proposals = request.user.shared_information_changes.filter(
            status__in=[SharedInfoChange.Status.PENDING, SharedInfoChange.Status.CONFLICT]
        ).select_related('agent')[:100]
        return JsonResponse(
            {
                'items': [_serialize_shared_information(item) for item in items],
                'proposals': [_serialize_shared_change(item) for item in proposals],
            }
        )

    payload = _read_json_body(request)
    if payload is None:
        return JsonResponse({'detail': 'Nieprawidłowy format JSON.'}, status=400)

    key, key_error = _get_string(payload, 'key', 80, required=True)
    content, content_error = _get_string(payload, 'content', 20000, required=True)
    if key_error or content_error or key is None or content is None:
        return JsonResponse(
            {'detail': key_error or content_error or 'Nieprawidłowe dane.'},
            status=400,
        )
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,79}', key):
        return JsonResponse(
            {'detail': 'Klucz może zawierać małe litery, cyfry, myślniki i podkreślenia.'},
            status=400,
        )

    try:
        with transaction.atomic():
            item = SharedInformation.objects.create(
                owner=request.user,
                key=key,
                content=content,
            )
    except IntegrityError:
        return JsonResponse(
            {'detail': 'Informacja o takim kluczu już istnieje.'},
            status=409,
        )

    return JsonResponse(_serialize_shared_information(item), status=201)


@require_http_methods(['PATCH'])
def api_shared_information_detail(
    request: HttpRequest,
    information_id: int,
) -> JsonResponse:
    if not request.user.is_authenticated:
        return JsonResponse({'detail': 'Zaloguj się, aby zarządzać wspólnymi informacjami.'}, status=401)

    item = SharedInformation.objects.filter(
        owner=request.user,
        id=information_id,
    ).first()
    if item is None:
        return JsonResponse({'detail': 'Nie znaleziono wspólnej informacji.'}, status=404)

    payload = _read_json_body(request)
    if payload is None:
        return JsonResponse({'detail': 'Nieprawidłowy format JSON.'}, status=400)
    content, error = _get_string(payload, 'content', 20000, required=True)
    if error or content is None:
        return JsonResponse({'detail': error or 'Nieprawidłowa treść.'}, status=400)

    item.content = content
    item.save(update_fields=['content', 'updated_at'])
    return JsonResponse(_serialize_shared_information(item))


@require_POST
def api_shared_information_change(
    request: HttpRequest,
    change_id: int,
) -> JsonResponse:
    if not request.user.is_authenticated:
        return JsonResponse({'detail': 'Zaloguj się, aby zatwierdzać propozycje.'}, status=401)

    payload = _read_json_body(request)
    if payload is None:
        return JsonResponse({'detail': 'Nieprawidłowy format JSON.'}, status=400)
    action = payload.get('action')
    if not isinstance(action, str) or action not in {'approve', 'reject'}:
        return JsonResponse({'detail': 'Wybierz approve albo reject.'}, status=400)

    change = SharedInfoChange.objects.select_related('agent').filter(
        owner=request.user,
        id=change_id,
    ).first()
    if change is None:
        return JsonResponse({'detail': 'Nie znaleziono propozycji.'}, status=404)
    if change.status != SharedInfoChange.Status.PENDING and not (
        action == 'reject' and change.status == SharedInfoChange.Status.CONFLICT
    ):
        return JsonResponse({'detail': 'Ta propozycja została już rozpatrzona.'}, status=409)

    if action == 'reject':
        change.status = SharedInfoChange.Status.REJECTED
        change.resolved_at = timezone.now()
        change.save(update_fields=['status', 'resolved_at'])
        return JsonResponse(_serialize_shared_change(change))

    with transaction.atomic():
        current = SharedInformation.objects.select_for_update().filter(
            owner=request.user,
            key=change.key,
        ).first()
        if (
            (current is not None) != change.base_exists
            or (current is not None and current.content != change.base_content)
        ):
            change.status = SharedInfoChange.Status.CONFLICT
            change.resolved_at = timezone.now()
            change.save(update_fields=['status', 'resolved_at'])
            return JsonResponse(
                {'detail': 'Informacja zmieniła się od utworzenia propozycji.'},
                status=409,
            )

        if current is None:
            SharedInformation.objects.create(
                owner=request.user,
                key=change.key,
                content=change.proposed_content,
            )
        else:
            current.content = change.proposed_content
            current.save(update_fields=['content', 'updated_at'])

        change.status = SharedInfoChange.Status.APPROVED
        change.resolved_at = timezone.now()
        change.save(update_fields=['status', 'resolved_at'])

    return JsonResponse(_serialize_shared_change(change))


@require_http_methods(['GET', 'POST'])
def api_conversations(request: HttpRequest) -> JsonResponse:
    if not request.user.is_authenticated:
        return JsonResponse({'detail': 'Zaloguj się, aby zarządzać rozmowami.'}, status=401)

    if request.method == 'GET':
        conversations = request.user.chat_conversations.select_related('agent').all()
        return JsonResponse(
            {
                'conversations': [
                    _serialize_conversation(conversation)
                    for conversation in conversations
                ]
            }
        )

    payload = _read_json_body(request)
    if payload is None:
        return JsonResponse({'detail': 'Nieprawidłowy format JSON.'}, status=400)

    agent_id = payload.get('agent_id')
    if isinstance(agent_id, bool) or not isinstance(agent_id, int) or agent_id < 1:
        return JsonResponse({'detail': 'Wybierz prawidłowego agenta.'}, status=400)

    agent = AIAgent.objects.filter(
        owner=request.user,
        id=agent_id,
        is_active=True,
    ).first()
    if agent is None:
        return JsonResponse({'detail': 'Nie znaleziono aktywnego agenta.'}, status=404)

    conversation = ChatConversation.objects.create(
        owner=request.user,
        agent=agent,
    )
    return JsonResponse(
        {'conversation': _serialize_conversation(conversation)},
        status=201,
    )


@require_GET
def api_conversation_detail(
    request: HttpRequest,
    conversation_id: int,
) -> JsonResponse:
    if not request.user.is_authenticated:
        return JsonResponse({'detail': 'Zaloguj się, aby wyświetlić rozmowę.'}, status=401)

    conversation = ChatConversation.objects.filter(
        owner=request.user,
        id=conversation_id,
    ).select_related('agent').first()
    if conversation is None:
        return JsonResponse({'detail': 'Nie znaleziono rozmowy.'}, status=404)

    messages = conversation.messages.all()
    return JsonResponse(
        {
            'conversation': _serialize_conversation(conversation),
            'messages': [_serialize_message(message) for message in messages],
        }
    )


@require_POST
def api_conversation_messages(
    request: HttpRequest,
    conversation_id: int,
) -> JsonResponse:
    if not request.user.is_authenticated:
        return JsonResponse({'detail': 'Zaloguj się, aby rozmawiać z agentami.'}, status=401)

    conversation = ChatConversation.objects.filter(
        owner=request.user,
        id=conversation_id,
    ).select_related('agent').first()
    if conversation is None:
        return JsonResponse({'detail': 'Nie znaleziono rozmowy.'}, status=404)

    payload = _read_json_body(request)
    if payload is None:
        return JsonResponse({'detail': 'Nieprawidłowy format JSON.'}, status=400)
    message, error = _get_string(payload, 'message', 4000, required=True)
    if error or message is None:
        return JsonResponse({'detail': error or 'Wiadomość jest wymagana.'}, status=400)

    user_message = ChatMessage.objects.create(
        conversation=conversation,
        role=ChatMessage.Role.USER,
        content=message,
    )
    if not conversation.title:
        conversation.title = message[:200]
    conversation.last_activity = timezone.now()
    conversation.save(update_fields=['title', 'last_activity'])

    information = list(request.user.shared_information.all())
    history = list(conversation.messages.all())
    try:
        runtime = get_runtime_model(conversation.agent)
        with runtime.generate_lock:
            response = runtime.model.generate(
                build_model_messages(conversation.agent, history, information)
            )
    except BielikError as error:
        return JsonResponse(
            {'detail': f'Nie udało się uruchomić agenta Bielik: {error}'},
            status=503,
        )

    with transaction.atomic():
        clean_response, proposals = propose_shared_information_changes(
            conversation.agent,
            response,
        )
        assistant_message = ChatMessage.objects.create(
            conversation=conversation,
            role=ChatMessage.Role.ASSISTANT,
            content=clean_response,
        )
        conversation.last_activity = timezone.now()
        conversation.save(update_fields=['last_activity'])

    return JsonResponse(
        {
            'conversation': _serialize_conversation(conversation),
            'user_message': _serialize_message(user_message),
            'assistant_message': _serialize_message(assistant_message),
            'proposals': [_serialize_shared_change(item) for item in proposals],
        }
    )
