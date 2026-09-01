"""Provider-agnostic interface and data structures for AI language model services."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Union


@dataclass
class ChatMessage:
    role: str  # "system", "user", "assistant"
    content: Union[str, List[Dict[str, Any]]]

    def to_dict(self) -> Dict[str, Any]:
        return {"role": self.role, "content": self.content}


@dataclass
class ChatResponse:
    content: str
    model: str
    tokens_in: Optional[int] = None
    tokens_out: Optional[int] = None
    latency_ms: Optional[int] = None
    raw_response: Dict[str, Any] = field(default_factory=dict)
    provider: str = ""


MessageInput = Union[ChatMessage, Dict[str, Any]]


class AIService(ABC):
    """Abstract base class for all AI provider implementations."""

    @abstractmethod
    def chat(
        self,
        messages: List[MessageInput],
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs: Any,
    ) -> ChatResponse:
        """Sends chat messages to the model and returns a ChatResponse."""
        ...

    @abstractmethod
    def stream(
        self,
        messages: List[MessageInput],
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs: Any,
    ) -> Iterator[str]:
        """Streams generated tokens from the model as strings."""
        ...

    @abstractmethod
    def embed(
        self,
        texts: List[str],
        *,
        model: Optional[str] = None,
        **kwargs: Any,
    ) -> List[List[float]]:
        """Generates embeddings for the provided texts."""
        ...
