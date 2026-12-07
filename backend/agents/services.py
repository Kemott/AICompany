import hashlib
import json
import re
from dataclasses import dataclass
from threading import Lock, RLock
from typing import Literal

from bielik.message import Message
from bielik.model import BielikModel

from .models import AIAgent, ChatMessage, SharedInfoChange, SharedInformation


_SHORTCODE_PATTERN = re.compile(r'\{\{shared:([a-z0-9_-]{1,80})\}\}')
_CHANGE_PATTERN = re.compile(
    r'\[\[shared\.set key=([a-z0-9_-]{1,80})\]\](.*?)\[\[/shared\.set\]\]',
    re.DOTALL,
)
_MAX_CHANGES_PER_RESPONSE = 5
_MAX_SHARED_CONTENT_LENGTH = 20000


@dataclass
class _ModelEntry:
    signature: str
    model: BielikModel
    generate_lock: Lock


_model_entries: dict[int, _ModelEntry] = {}
_model_entries_lock = RLock()


def render_agent_prompt(
    instructions: str,
    information: list[SharedInformation],
) -> str:
    values = {item.key: item.content for item in information}
    available_keys = ', '.join(f'{{{{shared:{key}}}}}' for key in values) or 'brak'

    def replace_shortcode(match: re.Match[str]) -> str:
        key = match.group(1)
        return values.get(key, f'[Brak wspólnej informacji: {key}]')

    rendered = _SHORTCODE_PATTERN.sub(replace_shortcode, instructions)
    return (
        f'{rendered}\n\n'
        'Wspólne informacje należą do właściciela tego agenta i są współdzielone '
        f'z pozostałymi agentami. Dostępne shortcode’y: {available_keys}.\n'
        'Możesz zaproponować zmianę wspólnej informacji, emitując dokładnie blok: '
        '[[shared.set key=nazwa_klucza]]nowa treść[[/shared.set]]. '
        'Właściciel musi zatwierdzić propozycję; nie twierdź, że zmiana została zapisana, '
        'dopóki nie otrzymasz takiego potwierdzenia.'
    )


def build_model_messages(
    agent: AIAgent,
    history: list[ChatMessage],
    information: list[SharedInformation],
) -> list[Message]:
    messages = [
        Message(
            role='system',
            content=render_agent_prompt(agent.instructions, information),
        )
    ]
    for item in history:
        role: Literal['user', 'assistant']
        if item.role == ChatMessage.Role.USER:
            role = 'user'
        else:
            role = 'assistant'
        messages.append(Message(role=role, content=item.content))
    return messages


def get_runtime_model(agent: AIAgent) -> _ModelEntry:
    signature = hashlib.sha256(
        json.dumps(
            {
                'model_path': agent.model_path,
                'gpu': agent.gpu,
                'context_size': agent.context_size,
                'updated_at': agent.updated_at.isoformat(),
            },
            sort_keys=True,
        ).encode('utf-8')
    ).hexdigest()

    with _model_entries_lock:
        cached = _model_entries.get(agent.id)
        if cached and cached.signature == signature:
            return cached

        gpu: bool | Literal['auto']
        if agent.gpu == 'auto':
            gpu = 'auto'
        else:
            gpu = agent.gpu == 'true'

        model = BielikModel(
            model_path=agent.model_path or None,
            gpu=gpu,
            context_size=agent.context_size,
        )
        entry = _ModelEntry(signature, model, Lock())
        _model_entries[agent.id] = entry
        return entry


def propose_shared_information_changes(
    agent: AIAgent,
    response: str,
) -> tuple[str, list[SharedInfoChange]]:
    proposals: list[SharedInfoChange] = []

    def replace_change(match: re.Match[str]) -> str:
        if len(proposals) >= _MAX_CHANGES_PER_RESPONSE:
            return match.group(0)

        key = match.group(1)
        content = match.group(2).strip()
        if not content or len(content) > _MAX_SHARED_CONTENT_LENGTH:
            return match.group(0)

        current = SharedInformation.objects.filter(
            owner=agent.owner,
            key=key,
        ).first()
        proposal = SharedInfoChange.objects.create(
            owner=agent.owner,
            agent=agent,
            key=key,
            proposed_content=content,
            base_exists=current is not None,
            base_content=current.content if current else '',
        )
        proposals.append(proposal)
        return ''

    clean_response = _CHANGE_PATTERN.sub(replace_change, response).strip()
    return clean_response, proposals
