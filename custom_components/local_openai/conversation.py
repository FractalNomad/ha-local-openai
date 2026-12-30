"""Chat completions backed by HA's conversation-scoped history."""

from typing import Literal

from homeassistant.components import conversation
from homeassistant.const import MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import intent
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LocalEntry
from .const import CHAT, NAME

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LocalEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([LocalConversation(entry)])


class LocalConversation(conversation.ConversationEntity):
    _attr_name = f"{NAME} Chat"

    def __init__(self, entry: LocalEntry) -> None:
        self._attr_unique_id = f"{entry.entry_id}-chat"
        self._api = entry.runtime_data[CHAT]

    @property
    def supported_languages(self) -> Literal["*"]:
        return MATCH_ALL

    async def _async_handle_message(
        self, user_input: conversation.ConversationInput, chat_log: conversation.ChatLog
    ) -> conversation.ConversationResult:
        messages = [
            {"role": item.role, "content": item.content}
            for item in chat_log.content
            if item.role in ("system", "user", "assistant") and item.content
        ]
        if user_input.extra_system_prompt:
            messages.insert(
                0, {"role": "system", "content": user_input.extra_system_prompt}
            )
        try:
            async with self._api.post(
                "/chat/completions",
                json={"model": self._api.model, "messages": messages},
            ) as res:
                data = await res.json()
                try:
                    reply = data["choices"][0]["message"]["content"]
                except (KeyError, IndexError, TypeError):
                    reply = None
                if not isinstance(reply, str) or not reply.strip():
                    raise HomeAssistantError("Chat completion contained no reply text")
        except HomeAssistantError as err:
            response = intent.IntentResponse(language=user_input.language)
            response.async_set_error(intent.IntentResponseErrorCode.UNKNOWN, str(err))
            return conversation.ConversationResult(
                response=response, conversation_id=chat_log.conversation_id
            )

        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(agent_id=self.entity_id, content=reply)
        )
        return conversation.async_get_result_from_chat_log(user_input, chat_log)
