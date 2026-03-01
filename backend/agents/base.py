import json
import logging
from typing import Any

import google.generativeai as genai
from backend.config import settings

logger = logging.getLogger(__name__)


class BaseAgent:
    """Base class for all SENTINEL AI agents."""

    def __init__(self, agent_name: str, system_prompt: str):
        self.agent_name = agent_name
        self.system_prompt = system_prompt

        if settings.GEMINI_API_KEY:
            genai.configure(api_key=settings.GEMINI_API_KEY)
            self.model = genai.GenerativeModel(
                model_name=settings.GEMINI_MODEL,
                system_instruction=system_prompt,
            )
        else:
            self.model = None
            logger.warning(f"{agent_name}: No GEMINI_API_KEY set, using mock mode")

    async def query_llm(self, prompt: str) -> str:
        """Query the LLM and return the response text."""
        if not self.model:
            return self._mock_response(prompt)

        try:
            response = await self.model.generate_content_async(prompt)
            return response.text
        except Exception as e:
            logger.error(f"{self.agent_name} LLM error: {e}")
            return self._mock_response(prompt)

    async def query_llm_json(self, prompt: str) -> dict[str, Any]:
        """Query the LLM and parse the response as JSON."""
        raw = await self.query_llm(prompt + "\n\nRespond ONLY with valid JSON.")
        try:
            # Try to extract JSON from the response
            if "```json" in raw:
                raw = raw.split("```json")[1].split("```")[0]
            elif "```" in raw:
                raw = raw.split("```")[1].split("```")[0]
            return json.loads(raw.strip())
        except (json.JSONDecodeError, IndexError):
            logger.warning(f"{self.agent_name}: Failed to parse LLM response as JSON")
            return {"raw_response": raw, "parse_error": True}

    def _mock_response(self, prompt: str) -> str:
        """Return a mock response when no API key is configured."""
        return json.dumps({
            "agent": self.agent_name,
            "mode": "mock",
            "message": f"Mock response from {self.agent_name}. Configure GEMINI_API_KEY for real analysis.",
        })
